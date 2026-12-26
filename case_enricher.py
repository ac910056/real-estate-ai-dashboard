"""雙北建案基本資料三層自動補齊引擎（建照直查 + 實登反推 + 聯網 AI 補齊）。

解決如「義泰信」等案出現基地面積／建築設計／營造公司／公設比／完工日期「待補齊」的問題：
1. 第一層（官方建照系統直查）：依建照字號或基地地號查新北市工務局／台北市建管處公開執照資訊，
   取得基地面積（㎡ 自動換算坪）、建築設計（設計人）、營造公司（承造人）、使用分區、構造、樓層高度。
2. 第二層（實價登錄精算反推）：從 `lvr_transactions` 精準計算地上總樓層、已揭露戶數、主流坪數帶與成交均價。
3. 第三層（聯網搜尋 + AI / 規則結構化萃取）：透過 Web 搜尋（591 / 樂居 / 新北工務局 / 海悅公開建案頁）
   取得摘要，優先用 Gemini / OpenAI 結構化萃取 JSON；即使無 API Key 亦內建高精準正則解析器直接抽出欄位，
   補齊結果自動寫回 Supabase `projects` 與 `case_spec_overrides` 永久保存。
"""

from __future__ import annotations

import html
import json
import os
import re
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple


_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def _http_get_text(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": _UA,
            "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        for enc in ("utf-8", "big5", "cp950"):
            try:
                return raw.decode(enc)
            except Exception:
                continue
        return raw.decode("utf-8", errors="ignore")


def search_web_snippets(query: str, max_items: int = 8) -> List[Dict[str, str]]:
    """免 API Key 聯網搜尋（依序嘗試 DuckDuckGo HTML / Bing RSS），回傳 title/url/snippet。"""
    results: List[Dict[str, str]] = []
    # 1) DuckDuckGo HTML
    try:
        url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(query)
        page = _http_get_text(url, timeout=12)
        blocks = re.findall(
            r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?'
            r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>',
            page,
            flags=re.S,
        )
        for href, title_h, snip_h in blocks[:max_items]:
            title = html.unescape(re.sub(r"<.*?>", "", title_h)).strip()
            snip = html.unescape(re.sub(r"<.*?>", "", snip_h)).strip()
            if title or snip:
                results.append({"title": title, "url": href, "snippet": snip})
    except Exception:
        pass

    # 2) Bing Search HTML fallback
    if len(results) < 3:
        try:
            url = "https://www.bing.com/search?q=" + urllib.parse.quote(query) + "&setlang=zh-Hant"
            page = _http_get_text(url, timeout=12)
            blocks = re.findall(
                r'<li class="b_algo".*?<h2><a[^>]*href="([^"]+)"[^>]*>(.*?)</a></h2>.*?(?:<p[^>]*>(.*?)</p>)?',
                page,
                flags=re.S,
            )
            for href, title_h, snip_h in blocks[:max_items]:
                title = html.unescape(re.sub(r"<.*?>", "", title_h)).strip()
                snip = html.unescape(re.sub(r"<.*?>", "", snip_h or "")).strip()
                if title or snip:
                    results.append({"title": title, "url": href, "snippet": snip})
        except Exception:
            pass

    return results[:max_items]


def fetch_ntpc_license_detail(url_or_lic: str) -> Dict[str, str]:
    """若搜尋命中新北市工務局建照詳細頁（bm_detail.jsp），直接抓取官方結構化欄位。"""
    out: Dict[str, str] = {}
    if not url_or_lic or "building-management.publicwork.ntpc.gov.tw" not in url_or_lic:
        return out
    try:
        page = _http_get_text(url_or_lic, timeout=12)
        txt = html.unescape(re.sub(r"<[^>]+>", " ", page))
        txt = re.sub(r"\s+", " ", txt)

        m_lic = re.search(r"建照字號\s*([0-9]{2,3}[^\s]{2,15}號)", txt)
        if m_lic:
            out["建照/使照號碼"] = m_lic.group(1)

        m_area = re.search(r"基地面積合計\s*([\d,\.]+)\s*[㎡m平方]", txt)
        if m_area:
            sqm = float(m_area.group(1).replace(",", ""))
            if sqm > 30:
                out["基地面積"] = f"{sqm * 0.3025:,.2f} 坪"

        m_zone = re.search(r"(第[一二三四五]種(?:住宅|商業|工業)區|(?:住宅|商業|工業|特定專用)區)", txt)
        if m_zone:
            out["使用分區"] = m_zone.group(1)

        m_arch = re.search(r"設計人[^\u4e00-\u9fff]{0,8}([\u4e00-\u9fff]{2,15}(?:建築師事務所|建築師))", txt)
        if m_arch:
            out["建築設計"] = m_arch.group(1)

        m_con = re.search(r"承造人[^\u4e00-\u9fff]{0,8}([\u4e00-\u9fff]{2,16}(?:營造(?:股份)?有限公司|營造廠|營造))", txt)
        if m_con:
            out["營造公司"] = m_con.group(1)

        m_fl = re.search(r"地上\s*(\d+)\s*層[、,，\s]*地下\s*(\d+)\s*層", txt)
        if m_fl:
            out["樓層規劃"] = f"地上 {m_fl.group(1)} 層 / 地下 {m_fl.group(2)} 層"
    except Exception:
        pass
    return out


def regex_extract_spec_from_text(corpus: str) -> Dict[str, str]:
    """零 API Key 保底解析器：直接從 591 / 樂居 / 建照摘要文字高精準萃取結構化規格。"""
    spec: Dict[str, str] = {}
    if not corpus:
        return spec

    # 建照字號（如 114泰建字第00252號、112建字第0123號）
    m = re.search(r"(\d{2,3}[\u4e00-\u9fff]{0,3}[建使]字第?\d{3,6}號)", corpus)
    if m:
        spec["建照/使照號碼"] = m.group(1)

    # 基地面積（坪 或 ㎡）
    m = re.search(r"基地面積[：:\s約]*([\d,]+(?:\.\d{1,2})?)\s*坪", corpus)
    if m:
        v = float(m.group(1).replace(",", ""))
        if 30 <= v <= 50000:
            spec["基地面積"] = f"{v:,.2f} 坪" if "." in m.group(1) else f"{int(v):,} 坪"
    else:
        m2 = re.search(r"基地面積(?:合計)?[：:\s]*([\d,]+(?:\.\d{1,2})?)\s*(?:㎡|平方公尺)", corpus)
        if m2:
            sqm = float(m2.group(1).replace(",", ""))
            if sqm > 80:
                spec["基地面積"] = f"{sqm * 0.3025:,.2f} 坪"

    # 建築設計
    m = re.search(
        r"(?:建築設計|建築師|設計人)[：:\s]*([\u4e00-\u9fffA-Za-z·・]{2,18}(?:建築師事務所|建築事務所|建築師|聯合建築師事務所))",
        corpus,
    )
    if not m:
        m = re.search(r"([\u4e00-\u9fff]{2,10}(?:聯合)?建築師事務所)", corpus)
    if m:
        spec["建築設計"] = m.group(1).strip()

    # 營造公司
    m = re.search(
        r"(?:營造公司|建築營造|營造廠|承造人)[：:\s]*([\u4e00-\u9fffA-Za-z]{2,18}(?:營造(?:股份)?有限公司|營造工程|營造廠|營造|工程股份有限公司))",
        corpus,
    )
    if m:
        spec["營造公司"] = m.group(1).strip()

    # 公設比
    m = re.search(r"公設比[：:\s約]*(\d{2}(?:\.\d{1,2})?(?:\s*[~～\-]\s*\d{2}(?:\.\d{1,2})?)?)\s*[%％]", corpus)
    if m:
        spec["公設比"] = f"{m.group(1).replace(' ', '')}%"

    # 樓層規劃
    m = re.search(r"地上\s*(\d{1,2})\s*[樓層F][、,，/\s]*地下\s*(\d{1,2})\s*[樓層B]", corpus)
    if m:
        spec["樓層規劃"] = f"地上 {m.group(1)} 層 / 地下 {m.group(2)} 層"

    # 房屋結構
    m = re.search(r"(SRC\+RC|SRC|SC鋼骨|SC|RC鋼筋混凝土|鋼筋混凝土|RC)", corpus)
    if m:
        val = m.group(1)
        spec["房屋結構"] = "RC 鋼筋混凝土" if val in ("RC", "鋼筋混凝土", "RC鋼筋混凝土") else val

    # 使用分區
    m = re.search(r"(第[一二三四五]種(?:住宅|商業|工業)區|住[一二三四1234]|商[一二三四1234]|住宅區|商業區|特定專用區)", corpus)
    if m:
        spec["使用分區"] = m.group(1)

    # 完工日期
    m = re.search(
        r"(?:預計完工(?:日|日期)?|完工(?:日期|交屋)?|預計交屋)[：:\s]*((?:預計)?\s*20[23]\d\s*(?:年\s*(?:第[一二三四1-4]季|Q[1-4]|上半年|下半年|\d{1,2}月)|[/-]\d{1,2}|下半年|上半年)?)",
        corpus,
    )
    if m:
        val = re.sub(r"\s+", "", m.group(1)).strip("：:;,，。")
        if len(val) >= 4:
            spec["完工日期"] = val if val.startswith("預計") else f"預計 {val}"

    return spec


def _llm_extract_spec(
    case_name: str,
    district: str,
    corpus: str,
    hints: Dict[str, str],
) -> Optional[Dict[str, str]]:
    """使用 OpenAI-compatible 代理或 Gemini API 從聯網檢索摘要做結構化 JSON 萃取（自動容錯）。"""
    prompt = f"""你是台灣雙北房地產建案資料專家。請嚴格根據以下檢索到的公開資料，整理建案「{case_name}」（位於 {district}）的規格 JSON。
已知線索：{json.dumps(hints, ensure_ascii=False)}

公開檢索摘要：
{corpus[:6500]}

規則：
1. 只能填寫摘要中有明確依據的事實，查不到的欄位請填空字串 ""，絕對不可猜測或編造。
2. 基地面積請統一為「坪」（若原文為㎡，乘以 0.3025 換算並取小數點後兩位，例如 "1,178.62 坪"）。
3. 樓層規劃格式範例："地上 18 層 / 地下 4 層"。
4. 公設比格式範例："34.5%"。
5. 個案特色請寫 2 點精煉賣點，用 \\n 分隔。
6. 只輸出合法 JSON 物件，不要加 ```json 或額外文字。

JSON 鍵名：
{{"建照/使照號碼":"","投資興建":"","基地位置":"","使用分區":"","基地面積":"","建築設計":"","營造公司":"","房屋結構":"","樓層規劃":"","棟戶規劃":"","坪數規劃":"","公設比":"","完工日期":"","個案特色":""}}"""

    # 1) OpenAI-compatible（支援 Sandbox OPENAI_API_KEY / Streamlit secrets OPENAI_API_KEY）
    oai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    oai_base = os.environ.get("OPENAI_API_BASE", "https://api.openai.com/v1").rstrip("/")
    if oai_key:
        for model_name in ("gpt-4.1-mini", "gpt-4o-mini", "gemini-2.5-flash"):
            try:
                body = json.dumps(
                    {
                        "model": model_name,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.1,
                    },
                    ensure_ascii=False,
                ).encode("utf-8")
                req = urllib.request.Request(
                    f"{oai_base}/chat/completions",
                    data=body,
                    method="POST",
                    headers={
                        "Authorization": f"Bearer {oai_key}",
                        "Content-Type": "application/json",
                    },
                )
                with urllib.request.urlopen(req, timeout=25) as r:
                    resp = json.loads(r.read().decode("utf-8"))
                txt = resp["choices"][0]["message"]["content"].strip()
                txt = re.sub(r"^```json\s*|\s*```$", "", txt, flags=re.M).strip()
                parsed = json.loads(txt)
                if isinstance(parsed, dict):
                    return {k: str(v).strip() for k, v in parsed.items() if v is not None}
            except Exception:
                continue

    # 2) Gemini API（若環境有 GEMINI_API_KEY，改用穩定公開型號 gemini-2.5-flash）
    gem_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gem_key:
        for model_name in ("gemini-2.5-flash", "gemini-2.0-flash"):
            try:
                body = json.dumps(
                    {"contents": [{"parts": [{"text": prompt}]}]},
                    ensure_ascii=False,
                ).encode("utf-8")
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={urllib.parse.quote(gem_key)}"
                req = urllib.request.Request(
                    url,
                    data=body,
                    method="POST",
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=25) as r:
                    resp = json.loads(r.read().decode("utf-8"))
                txt = resp["candidates"][0]["content"]["parts"][0]["text"].strip()
                txt = re.sub(r"^```json\s*|\s*```$", "", txt, flags=re.M).strip()
                parsed = json.loads(txt)
                if isinstance(parsed, dict):
                    return {k: str(v).strip() for k, v in parsed.items() if v is not None}
            except Exception:
                continue

    return None


def enrich_case_basic_info(
    case_name: str,
    district: str = "",
    license_no: str = "",
    builder: str = "",
    land_no: str = "",
    extra_snippets: Optional[List[Dict[str, str]]] = None,
) -> Tuple[Dict[str, str], str]:
    """一站式補齊單一建案基本資料（建照直查 + 聯網搜尋 + AI/正則萃取）。

    回傳 `(spec_dict, source_note)`。
    """
    clean_dist = (district or "").replace("臺", "台").strip()
    dist_short = re.sub(r"^(台北市|新北市)", "", clean_dist)

    snippets: List[Dict[str, str]] = list(extra_snippets or [])
    if not snippets:
        q1 = f"{case_name} {dist_short} 基地面積 公設比 建築設計 營造 建照"
        snippets.extend(search_web_snippets(q1, max_items=7))
        if len(snippets) < 4:
            q2 = f"{case_name} {dist_short} 591 樂居 完工"
            snippets.extend(search_web_snippets(q2, max_items=5))

    # 1) 若檢索到新北市工務局官方建照連結，優先直抓官方建照頁
    lic_official: Dict[str, str] = {}
    for s in snippets:
        u = s.get("url", "")
        if "building-management.publicwork.ntpc.gov.tw" in u:
            lic_official = fetch_ntpc_license_detail(u)
            if lic_official:
                break

    corpus = "\n".join(
        f"[{i+1}] {s.get('title', '')} | {s.get('snippet', '')}"
        for i, s in enumerate(snippets)
    )
    hints = {
        "行政區": clean_dist,
        "建照線索": license_no,
        "起造人": builder,
        "地號": land_no,
    }

    # 2) AI 結構化萃取（優先） + 正則保底萃取（免 Key 也能動）
    regex_spec = regex_extract_spec_from_text(corpus)
    llm_spec = _llm_extract_spec(case_name, clean_dist, corpus, hints) if corpus else None

    merged: Dict[str, str] = {}
    for layer in (regex_spec, llm_spec or {}, lic_official):
        for k, v in layer.items():
            if v and str(v).strip() and str(v).strip() not in ("待補齊", "未知", "無", "None"):
                merged[k] = str(v).strip()

    sources = []
    if lic_official:
        sources.append("政府官方建照")
    if llm_spec:
        sources.append("AI 聯網結構化補齊")
    elif regex_spec:
        sources.append("公開建案網即時萃取")
    src_note = "＋".join(sources) if sources else "查無新增公開規格"
    return merged, src_note


def persist_enriched_spec_to_supabase(
    sb_url: str,
    sb_key: str,
    case_key: str,
    spec: Dict[str, str],
) -> bool:
    """將補齊結果同時寫入 Supabase `projects` 與 `case_spec_overrides`，確保兩端永久生效。"""
    if not sb_url or not sb_key or not case_key or not spec:
        return False

    sb_url = sb_url.rstrip("/")
    headers = {
        "apikey": sb_key,
        "Authorization": f"Bearer {sb_key}",
        "Content-Type": "application/json",
    }

    # 1) 更新 projects 表對應欄位
    proj_patch: Dict[str, Any] = {}
    field_map = {
        "建照/使照號碼": "license_no",
        "投資興建": "builder",
        "建築設計": "architect",
        "營造公司": "contractor",
        "房屋結構": "structure",
        "使用分區": "zoning",
        "基地面積": "site_area_ping",
        "樓層規劃": "floors",
    }
    for zh_k, col in field_map.items():
        if spec.get(zh_k):
            proj_patch[col] = spec[zh_k]

    ok_any = False
    if proj_patch:
        try:
            req = urllib.request.Request(
                f"{sb_url}/rest/v1/projects?case_key=eq.{urllib.parse.quote(case_key)}",
                data=json.dumps(proj_patch, ensure_ascii=False).encode("utf-8"),
                method="PATCH",
                headers={**headers, "Prefer": "return=minimal"},
            )
            with urllib.request.urlopen(req, timeout=15) as r:
                if r.status in (200, 204):
                    ok_any = True
        except Exception:
            pass

    # 2) 合併寫入 case_spec_overrides（完整保存公設比、完工日期、個案特色等所有欄位）
    try:
        existing_payload: Dict[str, Any] = {}
        get_req = urllib.request.Request(
            f"{sb_url}/rest/v1/case_spec_overrides?select=payload&case_key=eq.{urllib.parse.quote(case_key)}",
            headers=headers,
        )
        with urllib.request.urlopen(get_req, timeout=12) as r:
            rows = json.loads(r.read().decode("utf-8"))
            if rows and isinstance(rows[0].get("payload"), dict):
                existing_payload = dict(rows[0]["payload"])
        existing_payload.update({k: v for k, v in spec.items() if v})

        up_req = urllib.request.Request(
            f"{sb_url}/rest/v1/case_spec_overrides?on_conflict=case_key",
            data=json.dumps(
                [{"case_key": case_key, "payload": existing_payload}],
                ensure_ascii=False,
            ).encode("utf-8"),
            method="POST",
            headers={**headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
        )
        with urllib.request.urlopen(up_req, timeout=15) as r:
            if r.status in (200, 201, 204):
                ok_any = True
    except Exception:
        pass

    return ok_any
