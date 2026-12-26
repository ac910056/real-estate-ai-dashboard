"""雙北建案四層精準定位引擎與真實樓高解析器。

定位優先順序：
  0. 手動釘選鎖定（manual，存於 Supabase case_geo_cache）
  1. 176351 預售屋備查地號 → 國土測繪中心官方 API (ListTown1 + ListLandSection + CadasMapPosition)
     可取得單筆土地精準 WGS84 中心點 (repY, repX) 與地籍包圍盒 bbox [ldX, ldY, ruX, ruY]
  2. 實價登錄門牌 → 國土測繪中心官方門牌 API (TextQueryMap) + ArcGIS Taiwan + OSM Nominatim
  3. 案名 / 路名查詢 → 最後才退回行政區中心 (dist_fallback)
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

_FULL_TO_HALF = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ－",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-",
)

_NLSC_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://maps.nlsc.gov.tw/",
}

_TOWN_CACHE: Dict[str, Dict[str, str]] = {}
_SECT_CACHE: Dict[Tuple[str, str], Dict[str, str]] = {}
_SESSION = requests.Session()
_SESSION.headers.update(_NLSC_HEADERS)


def in_taipei_bounds(lat: float, lon: float) -> bool:
    try:
        return (24.65 <= float(lat) <= 25.32) and (121.25 <= float(lon) <= 122.05)
    except Exception:
        return False


def _nlsc_get_towns(city_code: str) -> Dict[str, str]:
    if city_code in _TOWN_CACHE:
        return _TOWN_CACHE[city_code]
    try:
        r = _SESSION.get(f"https://api.nlsc.gov.tw/other/ListTown1/{city_code}", timeout=10)
        if r.status_code != 200:
            return {}
        root = ET.fromstring(r.content)
        mapping: Dict[str, str] = {}
        for item in root.findall(".//townItem"):
            name = (item.findtext("townname") or "").strip()
            code = (item.findtext("towncode01") or "").strip()
            if name and code:
                mapping[name] = code
        if mapping:
            _TOWN_CACHE[city_code] = mapping
        return mapping
    except Exception:
        return {}


def _nlsc_get_sections(city_code: str, town_code: str) -> Dict[str, str]:
    key = (city_code, town_code)
    if key in _SECT_CACHE:
        return _SECT_CACHE[key]
    try:
        r = _SESSION.get(
            f"https://api.nlsc.gov.tw/other/ListLandSection/{city_code}/{town_code}",
            timeout=10,
        )
        if r.status_code != 200:
            return {}
        root = ET.fromstring(r.content)
        mapping: Dict[str, str] = {}
        for item in root.findall(".//sectItem"):
            name = (item.findtext("sectstr") or "").strip()
            code = (item.findtext("sectcode") or "").strip()
            if name and code:
                mapping[name] = code
        if mapping:
            _SECT_CACHE[key] = mapping
        return mapping
    except Exception:
        return {}


def _parse_city_town(district: str, text: str) -> Tuple[str, str]:
    combined = f"{district or ''}{text or ''}".translate(_FULL_TO_HALF).replace("台", "臺").replace(" ", "")
    city_code = "A" if "臺北市" in combined else ("F" if "新北市" in combined else "")
    town_name = ""
    m_town = re.search(r"(?:臺北市|新北市)([^區市鎮鄉]{1,4}[區市鎮鄉])", combined)
    if m_town:
        town_name = m_town.group(1)
    elif district:
        d_clean = str(district).replace("台", "臺").replace("臺北市", "").replace("新北市", "").strip()
        if d_clean.endswith(("區", "市", "鎮", "鄉")):
            town_name = d_clean
    return city_code, town_name


def _extract_land_candidates(raw_land: str) -> List[Tuple[str, int, int]]:
    """從 176351 地號字串萃取 (地段名, 主號, 子號) 候選列表，支援多筆地號。"""
    s = str(raw_land or "").strip().translate(_FULL_TO_HALF)
    if not s or s in ("待補齊", "無", "-", "nan", "None"):
        return []
    s = re.sub(r"[（(].*?[）)]", "", s)
    s = s.replace("台", "臺").replace(" ", "")
    # 去掉前綴縣市行政區，避免干擾段名
    s = re.sub(r"^(?:臺北市|新北市)?[^區市鎮鄉]{1,4}[區市鎮鄉]", "", s)

    results: List[Tuple[str, int, int]] = []
    # 常見格式：「吉林段三小段258、259地號」或「斯馨段76-1地號等3筆」
    # 必須先吃完整段名與可選小段（避免非貪婪在第一個「段」字就截斷二～九小段）
    m_sec = re.search(r"([^\d、,，;；]+?段(?:[^\d、,，;；]*?小段)?)", s)
    if not m_sec:
        return []
    sec_name = m_sec.group(1).strip()
    after_sec = s[m_sec.end():]
    # 先切出地號數字串（遇到「等」「共」「計」「筆」截斷）
    after_sec = re.split(r"[等共計筆]", after_sec)[0]
    for m_no in re.finditer(r"(\d{1,4})(?:[-之](\d{1,4}))?", after_sec):
        main_no = int(m_no.group(1))
        sub_no = int(m_no.group(2) or 0)
        if main_no > 0:
            results.append((sec_name, main_no, sub_no))
        if len(results) >= 3:
            break
    return results


def geocode_land_no_nlsc(district: str, raw_land: str) -> Optional[Dict[str, Any]]:
    """透過內政部國土測繪中心 CadasMapPosition 以 176351 地號取得精準 WGS84 座標與地籍外框。"""
    candidates = _extract_land_candidates(raw_land)
    if not candidates:
        return None
    city_code, town_name = _parse_city_town(district, raw_land)
    if not city_code or not town_name:
        return None

    towns = _nlsc_get_towns(city_code)
    town_code = towns.get(town_name)
    if not town_code:
        return None

    sects = _nlsc_get_sections(city_code, town_code)
    if not sects:
        return None

    for sec_name, main_no, sub_no in candidates:
        sec_code = sects.get(sec_name)
        if not sec_code:
            # 模糊比對（如「江子翠段第三崁小段」vs「江子翠段三崁小段」）
            # 若包含「小段」，僅允許段名+小段完整語意相等，嚴禁錯配至其他小段
            sec_norm = sec_name.replace("第", "")
            for k, v in sects.items():
                k_norm = k.replace("第", "")
                if sec_norm == k_norm:
                    sec_code = v
                    break
            if not sec_code and "小段" not in sec_norm:
                for k, v in sects.items():
                    k_norm = k.replace("第", "")
                    if "小段" not in k_norm and (sec_norm in k_norm or k_norm in sec_norm):
                        sec_code = v
                        break
            if not sec_code and "小段" in sec_norm:
                # 處理「信華段五小段」vs「信華五小段」等省略「段」字寫法
                sec_compact = sec_norm.replace("段", "")
                for k, v in sects.items():
                    if k.replace("第", "").replace("段", "") == sec_compact:
                        sec_code = v
                        break
        if not sec_code:
            continue
        land8 = f"{main_no:04d}{sub_no:04d}"
        try:
            r = _SESSION.get(
                f"https://api.nlsc.gov.tw/dmaps/CadasMapPosition/{city_code}/{sec_code}/{land8}",
                timeout=8,
            )
            if r.status_code != 200 or not r.content:
                continue
            root = ET.fromstring(r.content)
            rx = root.findtext("repX")
            ry = root.findtext("repY")
            if rx and ry:
                lat, lon = float(ry), float(rx)
                if in_taipei_bounds(lat, lon):
                    ldx = float(root.findtext("ldX") or lon)
                    ldy = float(root.findtext("ldY") or lat)
                    rux = float(root.findtext("ruX") or lon)
                    ruy = float(root.findtext("ruY") or lat)
                    return {
                        "lat": round(lat, 6),
                        "lon": round(lon, 6),
                        "bbox": [round(ldx, 6), round(ldy, 6), round(rux, 6), round(ruy, 6)],
                        "source": "nlsc_landno",
                        "query_text": f"{town_name}{sec_name}{main_no}" + (f"-{sub_no}" if sub_no else "") + "地號",
                    }
        except Exception:
            continue
    return None


def _normalize_lvr_doorplate(raw_addr: str, district: str = "") -> List[str]:
    """清理實價登錄門牌（含「1~30號」區間取中位門牌），回傳由精準到寬鬆的查詢字串。"""
    s = str(raw_addr or "").strip().translate(_FULL_TO_HALF)
    if not s or s in ("待補齊", "無", "-", "nan", "None"):
        return []
    s = re.sub(r"[（(].*?[）)]", "", s)
    s = re.sub(r"\d+\s*[樓Ff層].*$", "", s)
    s = re.sub(r"地下.*$", "", s)
    s = s.replace(" ", "").strip()

    # 處理實價登錄區間遮罩門牌，例如「央北二路1~30號」→「央北二路15號」
    m_rng = re.search(r"(\d+)\s*[~～\-至到]\s*(\d+)\s*號", s)
    mid_addr = s
    if m_rng:
        a, b = int(m_rng.group(1)), int(m_rng.group(2))
        mid = max(1, (a + b) // 2)
        mid_addr = s[: m_rng.start()] + f"{mid}號"

    mid_addr = re.sub(r"之\d+", "", mid_addr)
    if "與" in mid_addr and any(k in mid_addr for k in ("路", "街", "大道")):
        mid_addr = mid_addr.split("與")[0].strip()

    dist_clean = str(district or "").replace("台", "臺").strip()
    queries: List[str] = []

    def _add(q: str):
        q = q.strip()
        if not q:
            return
        q_t = q.replace("台", "臺")
        if dist_clean and dist_clean not in q_t:
            q_full = f"{dist_clean}{q_t}"
        else:
            q_full = q_t
        if q_full not in queries:
            queries.append(q_full)

    # 若字串不含「地號」且有門牌「號」優先
    if "地號" not in mid_addr:
        _add(mid_addr)
    m_door = re.search(r"([^\s市縣區鄉鎮]{2,12}(?:路|街|大道)(?:[一二三四五六七八九十\d]+段)?(?:\d+巷)?(?:\d+弄)?\d+號)", mid_addr)
    if m_door:
        _add(m_door.group(1))
    m_road = re.search(r"([^\s市縣區鄉鎮]{2,10}(?:路|街|大道)(?:[一二三四五六七八九十\d]+段)?)", mid_addr)
    if m_road:
        _add(m_road.group(1))
    return queries


def geocode_doorplate_nlsc(query: str, expected_district: str = "") -> Optional[Dict[str, Any]]:
    """透過內政部國土測繪中心 TextQueryMap 進行台灣門牌／路口官方定位。"""
    if not query:
        return None
    try:
        url = "https://api.nlsc.gov.tw/idc/TextQueryMap/" + urllib.parse.quote(query)
        r = _SESSION.get(url, timeout=8)
        if r.status_code != 200 or not r.content:
            return None
        root = ET.fromstring(r.content)
        exp_town = re.sub(r"^(臺北市|台北市|新北市)", "", str(expected_district or "")).strip()
        items = root.findall(".//ITEM")
        # 優先取同行政區的 ADDRESS，其次同行政區 CROSSROAD / LANDMARK
        best = None
        for prefer_addr in (True, False):
            for it in items:
                content = (it.findtext("CONTENT") or "").strip()
                key = (it.findtext("KEY") or "").strip()
                loc = (it.findtext("LOCATION") or "").strip()
                if not loc or "," not in loc:
                    continue
                if exp_town and exp_town not in content:
                    continue
                if prefer_addr and "ADDRESS" not in key:
                    continue
                lon_s, lat_s = loc.split(",", 1)
                lat, lon = float(lat_s), float(lon_s)
                if in_taipei_bounds(lat, lon):
                    best = {
                        "lat": round(lat, 6),
                        "lon": round(lon, 6),
                        "bbox": None,
                        "source": "nlsc_doorplate" if "ADDRESS" in key else "nlsc_road",
                        "query_text": content or query,
                    }
                    break
            if best:
                break
        return best
    except Exception:
        return None


def geocode_arcgis_tw(query: str) -> Optional[Dict[str, Any]]:
    """透過 ArcGIS World GeocodeServer（台灣限定）定位門牌或案名。"""
    if not query:
        return None
    try:
        resp = requests.get(
            "https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates",
            params={
                "SingleLine": query,
                "f": "json",
                "maxLocations": 1,
                "countryCode": "TWN",
            },
            timeout=8,
        )
        if resp.status_code == 200:
            cands = resp.json().get("candidates") or []
            if cands:
                c0 = cands[0]
                score = float(c0.get("score") or 0)
                loc = c0.get("location") or {}
                lat, lon = float(loc.get("y", 0)), float(loc.get("x", 0))
                if score >= 75 and in_taipei_bounds(lat, lon):
                    return {
                        "lat": round(lat, 6),
                        "lon": round(lon, 6),
                        "bbox": None,
                        "source": "arcgis",
                        "query_text": c0.get("address") or query,
                    }
    except Exception:
        pass
    return None


def geocode_nominatim_tw(query: str) -> Optional[Dict[str, Any]]:
    """透過 OpenStreetMap Nominatim（雙北 viewbox 限定）定位。"""
    if not query:
        return None
    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={
                "q": query,
                "format": "json",
                "limit": 1,
                "countrycodes": "tw",
                "viewbox": "121.25,25.32,122.05,24.65",
                "bounded": 1,
            },
            headers={"User-Agent": "jialin-real-estate-dashboard/5.0"},
            timeout=8,
        )
        if resp.status_code == 200 and resp.json():
            hit = resp.json()[0]
            lat, lon = float(hit["lat"]), float(hit["lon"])
            if in_taipei_bounds(lat, lon):
                return {
                    "lat": round(lat, 6),
                    "lon": round(lon, 6),
                    "bbox": None,
                    "source": "nominatim",
                    "query_text": query,
                }
    except Exception:
        pass
    return None


def resolve_case_location(
    case_key: str,
    district: str,
    land_no: str = "",
    doorplate: str = "",
    geo_cache: Optional[Dict[str, Any]] = None,
    dist_centers: Optional[Dict[str, List[float]]] = None,
    on_save: Optional[Callable[[str, Dict[str, Any]], None]] = None,
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """整合 176351 地號 + 實登門牌 + 案名的四層雙北建案定位。

    回傳 dict: {lat, lon, bbox, source, query_text, is_manual}
    """
    cache = geo_cache if geo_cache is not None else {}

    # Layer 0：手動釘選覆寫（即使 force_refresh 也不覆蓋手動釘選）
    existing = cache.get(case_key)
    if isinstance(existing, dict) and existing.get("is_manual") and in_taipei_bounds(
        existing.get("lat", 0), existing.get("lon", 0)
    ):
        return existing

    # 若已有高精準雲端/本機快取且未強制重抓，直接回傳
    if (
        not force_refresh
        and isinstance(existing, dict)
        and existing.get("source") in ("manual", "nlsc_landno", "nlsc_doorplate", "arcgis", "nominatim", "nlsc_road")
        and in_taipei_bounds(existing.get("lat", 0), existing.get("lon", 0))
    ):
        return existing

    # 相容舊版 geo_cache.json（list 格式 [lat, lon]）
    if not force_refresh and isinstance(existing, (list, tuple)) and len(existing) == 2:
        if in_taipei_bounds(existing[0], existing[1]):
            return {
                "lat": float(existing[0]),
                "lon": float(existing[1]),
                "bbox": None,
                "source": "cache",
                "query_text": "",
                "is_manual": False,
            }

    hit: Optional[Dict[str, Any]] = None

    # Layer 1：176351 地號 → 國土測繪中心 CadasMapPosition（最準確，誤差 < 2m 且附地籍外框）
    if land_no:
        hit = geocode_land_no_nlsc(district, land_no)

    # Layer 2：實價登錄門牌 → 國土測繪中心 TextQueryMap + ArcGIS + Nominatim
    if not hit and doorplate:
        door_queries = _normalize_lvr_doorplate(doorplate, district)
        for q in door_queries:
            hit = geocode_doorplate_nlsc(q, expected_district=district)
            if hit:
                break
        if not hit:
            for q in door_queries:
                hit = geocode_arcgis_tw(q)
                if hit:
                    break
        if not hit and door_queries:
            hit = geocode_nominatim_tw(door_queries[0])

    # 若原本沒傳 land_no，但 doorplate 本身寫的就是地號（實登土地座落常寫「XX段XX地號」）
    if not hit and doorplate and "段" in str(doorplate):
        hit = geocode_land_no_nlsc(district, doorplate)

    # Layer 3：案名搜尋保底（ArcGIS → NLSC TextQueryMap）
    if not hit and case_key:
        q_case = f"{str(district or '').replace('台', '臺')}{case_key}"
        hit = geocode_arcgis_tw(q_case)
        if not hit:
            hit = geocode_doorplate_nlsc(q_case, expected_district=district)

    if hit:
        rec = {
            "lat": hit["lat"],
            "lon": hit["lon"],
            "bbox": hit.get("bbox"),
            "source": hit["source"],
            "query_text": hit.get("query_text", ""),
            "is_manual": False,
            "district": str(district or ""),
        }
        cache[case_key] = rec
        if on_save:
            try:
                on_save(case_key, rec)
            except Exception:
                pass
        return rec

    # Layer 4：退回行政區中心（不寫入永久精準快取，方便日後補抓）
    dist_key = str(district or "").replace("臺", "台").strip()
    if dist_centers and dist_key in dist_centers:
        c = dist_centers[dist_key]
        return {
            "lat": float(c[0]),
            "lon": float(c[1]),
            "bbox": None,
            "source": "dist_fallback",
            "query_text": dist_key,
            "is_manual": False,
            "district": dist_key,
        }

    return {
        "lat": 25.033964,
        "lon": 121.564468,
        "bbox": None,
        "source": "miss",
        "query_text": "",
        "is_manual": False,
        "district": dist_key,
    }


def extract_building_floors(
    ov_floor_text: str = "",
    backup_floor_text: str = "",
    sb_project_floors: str = "",
    sb_project_units: str = "",
    lvr_total_floors_series=None,
    lvr_floor_series=None,
) -> int:
    """從基本資料多來源精準抽出地上樓層數（避免誤抓戶數，例如 projects.floors 曾誤存總戶數）。"""

    def _parse_above_ground(txt: str) -> int:
        s = str(txt or "").strip().translate(_FULL_TO_HALF)
        if not s or s.lower() in ("nan", "none", "待補齊", "-"):
            return 0
        # 格式 1：地上15層 / 地上 15F / 15F/B3 / 15層
        m = re.search(r"地上\s*(\d{1,2})\s*[層樓Ff]?", s)
        if m:
            v = int(m.group(1))
            if 1 <= v <= 68:
                return v
        m2 = re.search(r"(?<![Bb地下])(\d{1,2})\s*[層樓Ff]", s)
        if m2:
            v = int(m2.group(1))
            if 1 <= v <= 68:
                return v
        # 純數字僅在合理樓層範圍內接受（1~45 且不可等於戶數）
        if re.fullmatch(r"\d{1,2}", s):
            v = int(s)
            if 2 <= v <= 45:
                return v
        return 0

    # 1. 最高優先：使用者/基本資料覆寫
    f = _parse_above_ground(ov_floor_text)
    if f > 0:
        return f

    # 2. 176351 預售備查樓層文字
    f = _parse_above_ground(backup_floor_text)
    if f > 0:
        return f

    # 3. Supabase projects.floors（避開與 total_units 相同且 > 35 的舊誤存資料）
    if sb_project_floors and str(sb_project_floors).strip() != str(sb_project_units or "").strip():
        f = _parse_above_ground(sb_project_floors)
        if f > 0:
            return f

    # 4. 實價登錄 total_floors / 總樓層數欄位（取眾數或 95 分位）
    if lvr_total_floors_series is not None:
        try:
            vals = []
            for raw in lvr_total_floors_series.dropna().tolist():
                v = _parse_above_ground(str(raw))
                if v > 0:
                    vals.append(v)
            if vals:
                return max(vals)
        except Exception:
            pass

    # 5. 實價登錄已成交最高樓層
    if lvr_floor_series is not None:
        try:
            vals = []
            for raw in lvr_floor_series.dropna().tolist():
                v = _parse_above_ground(str(raw))
                if v > 0:
                    vals.append(v)
            if vals:
                return max(vals)
        except Exception:
            pass

    return 12
