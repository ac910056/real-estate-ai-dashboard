import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import requests
import zipfile
import io
import os
import json
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
from google import genai
from google.genai import types
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
import folium
from streamlit_folium import st_folium

# --- 網頁設定 ---
st.set_page_config(page_title="甲桂林廣告雙北實登｜業主報告版", layout="wide")

CACHE_FILE = "moi_dual_taipei_cache.pkl"
NTPC_LIC_CACHE = "ntpc_licenses_cache.pkl"
TPE_LIC_CACHE = "tpe_licenses_cache.pkl"
LIC_MAP_FILE = "license_map.json"
GEO_CACHE_FILE = "geo_cache.json"
SPEC_OVERRIDE_FILE = "case_spec_overrides.json"

NTPC_GEOVIEWER_URL = "https://building-apply.publicwork.ntpc.gov.tw/geoViewer/geoViewAction.do?infopage=1&pas=I30"

# --- 自訂 CSS：建築簡報風 / 暖白 Bento-Grid / 漢寶學府6 同款基本資料跳色 ---
st.markdown("""
<style>
    .stApp { background-color: #F7F6F2; color: #1E293B; }
    header[data-testid="stHeader"] { background: transparent; }
    .block-container { padding-top: 4.5rem; padding-bottom: 2.5rem; max-width: 1360px; }

    .brand-title { font-size: 1.35rem; font-weight: 800; color: #1E293B; letter-spacing: 0.02em; margin: 0; }
    .brand-sub { font-size: 0.72rem; font-weight: 600; color: #B89758; letter-spacing: 0.14em; text-transform: uppercase; margin-top: 2px; }

    .bento-card {
        background: #FFFFFF; border: 1px solid #E5E2D9; border-radius: 16px;
        padding: 22px 26px; box-shadow: 0 2px 10px rgba(30, 41, 59, 0.03);
        height: 100%;
    }
    .hero-head { display: flex; align-items: center; gap: 10px; margin-bottom: 14px; }
    .hero-title { font-size: 1.25rem; font-weight: 800; color: #1E293B; }
    .hero-tag {
        background: #F4EFE6; color: #8C6E36; font-size: 0.75rem; font-weight: 700;
        padding: 4px 10px; border-radius: 6px;
    }
    .hero-kpi-row { display: flex; justify-content: space-between; align-items: flex-end; margin-bottom: 20px; }
    .hero-big-num { font-size: 3.1rem; font-weight: 800; color: #1E293B; line-height: 1; letter-spacing: -0.02em; }
    .hero-big-unit { font-size: 1.05rem; font-weight: 600; color: #475569; margin-left: 6px; }
    .hero-sub-label { font-size: 0.82rem; color: #64748B; margin-top: 6px; }
    .hero-speed-num { font-size: 2.1rem; font-weight: 800; color: #1E293B; line-height: 1; }
    .hero-speed-unit { font-size: 0.9rem; font-weight: 600; color: #475569; margin-left: 4px; }

    .mini-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-top: 8px; }
    .mini-chip {
        background: #FAF9F6; border: 1px solid #EAE6DC; border-radius: 10px;
        padding: 12px 14px;
    }
    .mini-label { font-size: 0.74rem; color: #64748B; margin-bottom: 4px; }
    .mini-val { font-size: 1.02rem; font-weight: 800; color: #1E293B; }
    .mini-unit { font-size: 0.74rem; font-weight: 500; color: #64748B; margin-left: 2px; }

    /* 基本資料（漢寶學府6 同款排版） */
    .spec-section-title {
        font-size: 1.02rem; font-weight: 800; color: #1E3A5F;
        margin: 8px 0 6px 0; display: flex; align-items: center; gap: 6px;
    }
    .spec-list { font-size: 0.88rem; line-height: 1.78; margin: 0 0 12px 0; }
    .spec-row { margin: 2px 0; color: #334155; font-weight: 500; }
    .spec-row.highlight { color: #B45309; font-weight: 700; }
    .spec-feat-ul { margin: 4px 0 10px 18px; padding: 0; font-size: 0.86rem; line-height: 1.65; color: #334155; }

    .stTabs [data-baseweb="tab-list"] { gap: 22px; border-bottom: 1px solid #E2DFD5; margin-bottom: 12px; }
    .stTabs [data-baseweb="tab"] { font-size: 0.95rem; font-weight: 600; color: #64748B; padding-bottom: 8px; }
    .stTabs [aria-selected="true"] { color: #1E293B !important; border-bottom: 2px solid #B89758 !important; }

    .matrix-wrap { overflow-x: auto; border: 1px solid #DDD8CC; border-radius: 10px; margin-top: 8px; background: #FFFFFF; }
    table.sales-matrix { width: 100%; border-collapse: collapse; font-size: 0.82rem; text-align: center; }
    table.sales-matrix th {
        color: #1E293B; border: 1px solid #E5E2D9;
        padding: 6px 8px; font-weight: 700; white-space: nowrap;
    }
    table.sales-matrix th.sub-head { font-weight: 600; font-size: 0.76rem; color: #475569; }
    table.sales-matrix td {
        border: 1px solid #EFECE6; padding: 5px 8px; white-space: nowrap; height: 28px;
    }
    table.sales-matrix td.floor-col {
        background: #FAF9F6; font-weight: 700; color: #1E293B;
        width: 54px; border-right: 2px solid #334155 !important;
    }
    table.sales-matrix .bldg-sep { border-left: 2px solid #334155 !important; }
    .price-2026 { color: #B91C1C; font-weight: 700; }
    .price-old { color: #1E293B; font-weight: 600; }

    .news-card {
        border: 1px solid #E5E2D9; border-radius: 12px; padding: 14px 18px;
        margin-bottom: 10px; background: #FFFFFF;
    }
    .news-title { font-size: 1rem; font-weight: 700; color: #1E293B; text-decoration: none; }
    .news-title:hover { color: #B89758; }
    .news-meta { font-size: 0.78rem; color: #64748B; margin-top: 4px; }
</style>
""", unsafe_allow_html=True)

GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY", "")
client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

def format_ym(raw_date_str):
    s = re.sub(r"\D", "", str(raw_date_str))
    if len(s) >= 5:
        roc_y = int(s[:3])
        m = s[3:5]
        return f"{roc_y + 1911}-{m}"
    return str(raw_date_str)[:7]

def calc_months_span(ym_series):
    valid = sorted([y for y in ym_series.dropna().astype(str).unique() if re.match(r"^\d{4}-\d{2}$", y)])
    if not valid:
        return 1
    try:
        y1, m1 = map(int, valid[0].split("-"))
        y2, m2 = map(int, valid[-1].split("-"))
        return max((y2 - y1) * 12 + (m2 - m1) + 1, 1)
    except Exception:
        return 1

def clean_unit_no(raw_unit):
    if pd.isna(raw_unit):
        return ""
    u = str(raw_unit).strip()
    if "-" in u:
        return u.split("-")[0].strip()
    u = re.sub(r"\d{1,2}\s*[Ff樓]\s*號?$", "", u)
    return u.replace("號", "").strip()

def get_building_group(unit_label):
    s = str(unit_label).strip()
    m_dong = re.match(r"^([A-Za-z0-9一二三四五六七八九十]+棟)", s)
    if m_dong:
        return m_dong.group(1)
    m_alpha = re.match(r"^([A-Za-z]+)", s)
    if m_alpha:
        return m_alpha.group(1).upper()
    return "一般"

def natural_sort_key(s):
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r"(\d+)", str(s))]

def parse_floor_num(f_str):
    s = str(f_str)
    m = re.search(r"(\d+)", s)
    if m:
        return int(m.group(1))
    cn_map = {"一":1,"二":2,"三":3,"四":4,"五":5,"六":6,"七":7,"八":8,"九":9,"十":10}
    if "層" in s or "樓" in s:
        t = s.replace("層", "").replace("樓", "")
        if t == "十": return 10
        if t.startswith("十"): return 10 + cn_map.get(t[1:], 0)
        if "十" in t:
            parts = t.split("十")
            return cn_map.get(parts[0], 0) * 10 + cn_map.get(parts[1], 0)
        return cn_map.get(t, 0)
    return 0

BLDG_PALETTE = ["#F3F1EC", "#EFE7DA", "#E9EDF0", "#F2E8E5", "#E8ECE6", "#ECE8F0"]

# --- 讀寫基本資料覆寫與自動搜尋快取 ---
def load_spec_overrides():
    if os.path.exists(SPEC_OVERRIDE_FILE):
        try:
            with open(SPEC_OVERRIDE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_spec_overrides(data):
    try:
        with open(SPEC_OVERRIDE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def auto_fill_spec_with_search(case_name, dist):
    """透過 Gemini Google Search 搜尋建案公開規格，回傳 JSON 格式"""
    if not client:
        return None, "請先在 Streamlit Secrets 設定 GEMINI_API_KEY。"
    prompt = f"""
    請透過 Google 搜尋查詢台灣建案「{case_name}」（位於 {dist}）的公開規格表（參考 591、樂居、好房網或建商官網）。
    請只回傳合法 JSON 物件（不要有 ```json 標記或多餘文字），欄位如下；若真的完全查無資料請填空字串 ""：
    {{
        "投資興建": "",
        "基地位置": "",
        "使用分區": "",
        "基地面積": "",
        "建築設計": "",
        "營造公司": "",
        "房屋結構": "",
        "樓層規劃": "",
        "棟戶規劃": "",
        "坪數規劃": "",
        "公設比": "",
        "完工日期": "",
        "推案時間": "",
        "個案特色": "請列出 2 點生活圈、交通或產品特色，中間用換行符號分隔"
    }}
    """
    try:
        res = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                tools=[types.Tool(google_search=types.GoogleSearch())]
            ),
        )
        raw = res.text.strip()
        raw = re.sub(r"^```json\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()
        return json.loads(raw), None
    except Exception as e:
        return None, str(e)

# --- 修正版經緯度快取（完整門牌優先＋雙北邊界檢查＋手動微調支援）---
def load_geo_cache():
    if os.path.exists(GEO_CACHE_FILE):
        try:
            with open(GEO_CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_geo_cache(geo_map):
    try:
        with open(GEO_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(geo_map, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def _normalize_addr_for_geo(addr):
    s = str(addr).strip()
    trans = str.maketrans("０１２３４５６７８９－", "0123456789-")
    s = s.translate(trans)
    s = re.sub(r"\d+\s*[樓Ff層].*$", "", s)
    s = re.sub(r"之\d+", "", s)
    s = re.sub(r"\(.*?\)|（.*?）", "", s)
    return s.strip()

def _in_taipei_bounds(lat, lon):
    return (24.65 <= lat <= 25.32) and (121.25 <= lon <= 122.05)

def geocode_address(addr, dist, geo_map, fallback_case_name=""):
    manual_key = f"MANUAL::{fallback_case_name}".strip()
    if fallback_case_name and manual_key in geo_map:
        lat, lon = geo_map[manual_key]
        if _in_taipei_bounds(lat, lon):
            return [lat, lon]

    key = f"{dist}_{fallback_case_name}_{addr}".strip()
    if key in geo_map:
        lat, lon = geo_map[key]
        if _in_taipei_bounds(lat, lon):
            return [lat, lon]

    clean_a = _normalize_addr_for_geo(addr)
    queries = []
    m_full = re.search(r"([^\s市縣區鄉鎮]+(?:路|街|大道|段)\d*巷?\d*弄?\d*號?)", clean_a)
    if m_full and "號" in m_full.group(1):
        queries.append(f"{dist} {m_full.group(1)}")
    if fallback_case_name:
        queries.append(f"{dist} {fallback_case_name}")
    m_road = re.search(r"([^\s市縣區鄉鎮]{2,6}(?:路|街|大道|段))", clean_a)
    if m_road:
        queries.append(f"{dist} {m_road.group(1)}")

    url = "[https://nominatim.openstreetmap.org/search](https://nominatim.openstreetmap.org/search)"
    headers = {"User-Agent": "jialin-real-estate-dashboard/2.0"}

    for q in queries:
        try:
            resp = requests.get(
                url,
                params={
                    "q": q,
                    "format": "json",
                    "limit": 1,
                    "countrycodes": "tw",
                    "viewbox": "121.25,25.32,122.05,24.65",
                    "bounded": 1,
                },
                headers=headers,
                timeout=8,
            )
            if resp.status_code == 200 and resp.json():
                hit = resp.json()[0]
                lat, lon = float(hit["lat"]), float(hit["lon"])
                if _in_taipei_bounds(lat, lon):
                    coord = [lat, lon]
                    geo_map[key] = coord
                    save_geo_cache(geo_map)
                    return coord
            time.sleep(0.25)
        except Exception:
            continue
    return None

def get_price_color(price, q1, q2, q3):
    if price >= q3: return "#DC2626"
    if price >= q2: return "#D97706"
    if price >= q1: return "#2563EB"
    return "#16A34A"

# --- 建照／使照對照表 ---
def load_license_map():
    if os.path.exists(LIC_MAP_FILE):
        try:
            with open(LIC_MAP_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_license_map(lic_map):
    try:
        with open(LIC_MAP_FILE, "w", encoding="utf-8") as f:
            json.dump(lic_map, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def fetch_ntpc_licenses():
    all_rows = []
    for page in range(5):
        url = f"[https://data.ntpc.gov.tw/api/datasets/c1487d7b-fff1-43d3-a2ce-4716eab4d286/json?page=](https://data.ntpc.gov.tw/api/datasets/c1487d7b-fff1-43d3-a2ce-4716eab4d286/json?page=){page}&size=2000"
        try:
            resp = requests.get(url, timeout=25)
            if resp.status_code == 200:
                chunk = resp.json()
                if not chunk:
                    break
                all_rows.extend(chunk)
                if len(chunk) < 2000:
                    break
            else:
                break
        except Exception:
            break
    df_lic = pd.DataFrame(all_rows)
    if not df_lic.empty:
        try:
            df_lic.to_pickle(NTPC_LIC_CACHE)
        except Exception:
            pass
    return df_lic

def fetch_tpe_licenses():
    url = "[https://data.taipei/api/v1/dataset/3c1f6c4a-9f8e-4d2b-8a1e-1d2c3b4a5e6f?scope=resourceAquire](https://data.taipei/api/v1/dataset/3c1f6c4a-9f8e-4d2b-8a1e-1d2c3b4a5e6f?scope=resourceAquire)"
    rows = []
    try:
        resp = requests.get(url, timeout=25)
        if resp.status_code == 200:
            content_type = resp.headers.get("Content-Type", "")
            if "json" in content_type:
                data = resp.json().get("result", {}).get("results", [])
                for r in data:
                    rows.append({
                        "license_number": r.get("執照號碼", r.get("license_number", "")),
                        "proprietor": r.get("起造人", r.get("proprietor", "")),
                        "land_use_zoning": r.get("使用分區", r.get("land_use_zoning", "")),
                        "building_site": r.get("建築地點", r.get("門牌", r.get("building_site", ""))),
                        "date_licensing": r.get("核發日期", r.get("發照日期", "")),
                        "number_of_stories": r.get("地上層數", r.get("層數", "")),
                    })
            elif "xml" in content_type or resp.text.strip().startswith("<"):
                root = ET.fromstring(resp.content)
                for item in root.iter():
                    if item.tag.endswith("row") or item.tag.endswith("Data"):
                        rec = {child.tag.split("}")[-1]: (child.text or "").strip() for child in item}
                        if rec:
                            rows.append({
                                "license_number": rec.get("執照號碼", ""),
                                "proprietor": rec.get("起造人", ""),
                                "land_use_zoning": rec.get("使用分區", ""),
                                "building_site": rec.get("建築地點", rec.get("門牌", "")),
                                "date_licensing": rec.get("核發日期", ""),
                                "number_of_stories": rec.get("地上層數", ""),
                            })
    except Exception:
        pass
    df_tpe = pd.DataFrame(rows)
    if not df_tpe.empty:
        try:
            df_tpe.to_pickle(TPE_LIC_CACHE)
        except Exception:
            pass
    return df_tpe

def match_license(case_name, district, addr, target_floor, lic_df, lic_map):
    if lic_df.empty:
        return None, pd.DataFrame(), "no_data"

    if case_name in lic_map:
        saved_no = lic_map[case_name]
        exact = lic_df[lic_df["license_number"].astype(str) == str(saved_no)]
        if len(exact) > 0:
            return exact.iloc[0].to_dict(), exact, "locked"

    if not addr:
        return None, pd.DataFrame(), "no_addr"

    s_addr = str(addr)
    dist_short = district.replace("新北市", "").replace("台北市", "").replace("臺北市", "").strip()
    m_road = re.search(r"([^\s市縣區鄉鎮]{2,6}(?:路|街|大道|段))", s_addr)
    if not m_road:
        return None, pd.DataFrame(), "no_keyword"
    kw = m_road.group(1)

    site_col = lic_df["building_site"].astype(str)
    cand = lic_df[site_col.str.contains(kw, na=False)]
    if dist_short:
        cand_dist = cand[cand["building_site"].astype(str).str.contains(dist_short, na=False)]
        if len(cand_dist) > 0:
            cand = cand_dist

    if len(cand) == 0:
        return None, pd.DataFrame(), "not_found"

    if target_floor > 0 and "number_of_stories" in cand.columns:
        stories_num = cand["number_of_stories"].apply(parse_floor_num)
        cand_exact_floor = cand[stories_num == target_floor]
        if len(cand_exact_floor) == 1:
            matched = cand_exact_floor.iloc[0].to_dict()
            lic_map[case_name] = str(matched.get("license_number", ""))
            save_license_map(lic_map)
            return matched, cand_exact_floor, "auto_exact"
        elif len(cand_exact_floor) > 1:
            return cand_exact_floor.iloc[0].to_dict(), cand_exact_floor, "multi"

    if len(cand) == 1:
        matched = cand.iloc[0].to_dict()
        lic_map[case_name] = str(matched.get("license_number", ""))
        save_license_map(lic_map)
        return matched, cand, "auto_road"

    return cand.iloc[0].to_dict(), cand.head(15), "multi"

@st.cache_data(ttl=600)
def fetch_real_estate_news(query, max_items=15):
    encoded_q = urllib.parse.quote(query)
    url = f"[https://news.google.com/rss/search?q=](https://news.google.com/rss/search?q=){encoded_q}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    try:
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        items = []
        for item in root.findall("./channel/item")[:max_items]:
            title = item.findtext("title", "")
            link = item.findtext("link", "")
            pub_date = item.findtext("pubDate", "")
            source = item.findtext("source", "新聞來源")
            desc = re.sub(r"<[^>]+>", "", item.findtext("description", ""))
            items.append({"title": title, "link": link, "pub_date": pub_date[:16], "source": source, "desc": desc})
        return items
    except Exception:
        return []

def build_spec_from_moi(case_df, district, first_ym, latest_ym, avg_unit, min_unit, max_unit, park_avg_val):
    if case_df.empty:
        return {}, 0
    addr_sample = case_df["門牌"].dropna().astype(str).mode()
    base_loc = addr_sample.iloc[0] if len(addr_sample) > 0 else district

    net_areas = case_df["建坪"] - case_df.get("車位坪", 0)
    net_areas = net_areas[net_areas > 0]
    area_plan = f"{net_areas.min():.1f} – {net_areas.max():.1f} 坪" if len(net_areas) > 0 else "-"

    public_ratio_str = "需重新同步實登以計算"
    if "公設比(%)" in case_df.columns:
        pr = pd.to_numeric(case_df["公設比(%)"], errors="coerce")
        pr = pr[(pr > 15) & (pr < 55)]
        if len(pr) > 0:
            public_ratio_str = f"{pr.median():.1f}%"

    max_total_floor = 0
    if "總樓層" in case_df.columns:
        tf_vals = case_df["總樓層"].apply(parse_floor_num)
        max_total_floor = int(tf_vals.max()) if len(tf_vals) > 0 else 0
    if max_total_floor == 0:
        max_total_floor = int(case_df["樓層"].apply(parse_floor_num).max())
    floor_plan = f"{max_total_floor}F" if max_total_floor > 0 else "-"

    bldg_list = sorted(list({get_building_group(u) for u in case_df["戶號"].dropna().astype(str) if u}))
    bldg_str = f"{'、'.join(bldg_list)}（已揭露 {len(case_df)} 戶）" if bldg_list else f"已揭露 {len(case_df)} 戶"

    return {
        "基地位置": base_loc,
        "行政區": district,
        "推案時間": f"{first_ym} ～ {latest_ym}",
        "樓層規劃": floor_plan,
        "棟戶規劃": bldg_str,
        "坪數規劃": area_plan,
        "實測公設比": public_ratio_str,
    }, max_total_floor

def build_styled_excel(case_name, pivot_src, units, bldg_groups, bldg_color_map, max_f, case_df):
    wb = Workbook()
    ws = wb.active
    ws.title = "銷控表"
    ws.views.sheetView[0].showGridLines = False

    thin_side = Side(style="thin", color="E5E2D9")
    med_dark = Side(style="medium", color="334155")
    font_header = Font(name="Microsoft JhengHei", size=10, bold=True, color="1E293B")
    font_sub = Font(name="Microsoft JhengHei", size=9, bold=False, color="475569")
    font_floor = Font(name="Microsoft JhengHei", size=10, bold=True, color="1E293B")
    font_2026 = Font(name="Microsoft JhengHei", size=9, bold=True, color="B91C1C")
    font_old = Font(name="Microsoft JhengHei", size=9, bold=True, color="1E293B")
    fill_left = PatternFill("solid", fgColor="FAF9F6")
    center_align = Alignment(horizontal="center", vertical="center")

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(units) + 1)
    title_cell = ws.cell(row=1, column=1, value=f"{case_name}｜樓層戶別銷控矩陣（紅字：115年成交 / 黑字：114年成交）")
    title_cell.font = Font(name="Microsoft JhengHei", size=12, bold=True, color="1E293B")
    title_cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 28

    header_rows = [(2, "樓層＼戶別", font_header, 24), (3, "平均建坪", font_sub, 20), (4, "平均總價", font_sub, 20)]
    for r_idx, label, fnt, h in header_rows:
        ws.row_dimensions[r_idx].height = h
        c0 = ws.cell(row=r_idx, column=1, value=label)
        c0.font, c0.fill, c0.alignment = fnt, fill_left, center_align
        c0.border = Border(
            left=med_dark, right=med_dark,
            top=med_dark if r_idx == 2 else thin_side,
            bottom=med_dark if r_idx == 4 else thin_side,
        )

    for idx, u in enumerate(units):
        col = idx + 2
        hex_bg = bldg_color_map[bldg_groups[idx]].lstrip("#")
        fill_bldg = PatternFill("solid", fgColor=hex_bg)
        is_sep = (idx > 0 and bldg_groups[idx] != bldg_groups[idx - 1])
        is_last = (idx == len(units) - 1)
        avg_a = pivot_src[pivot_src["橫軸戶別"] == u]["建坪"].mean()
        avg_t = pivot_src[pivot_src["橫軸戶別"] == u]["總價(萬)"].mean()
        vals = [u, f"{avg_a:.1f}坪" if pd.notna(avg_a) else "-", f"{avg_t:,.0f}萬" if pd.notna(avg_t) else "-"]
        for offset, val in enumerate(vals):
            r_idx = 2 + offset
            cell = ws.cell(row=r_idx, column=col, value=val)
            cell.font = font_header if offset == 0 else font_sub
            cell.fill, cell.alignment = fill_bldg, center_align
            cell.border = Border(
                left=med_dark if is_sep else thin_side,
                right=med_dark if is_last else thin_side,
                top=med_dark if r_idx == 2 else thin_side,
                bottom=med_dark if r_idx == 4 else thin_side,
            )

    cur_row = 5
    for f in range(max_f, 0, -1):
        ws.row_dimensions[cur_row].height = 20
        cf = ws.cell(row=cur_row, column=1, value=f"{f}F")
        cf.font, cf.fill, cf.alignment = font_floor, fill_left, center_align
        cf.border = Border(left=med_dark, right=med_dark, top=thin_side, bottom=med_dark if f == 1 else thin_side)
        for idx, u in enumerate(units):
            col = idx + 2
            is_sep = (idx > 0 and bldg_groups[idx] != bldg_groups[idx - 1])
            is_last = (idx == len(units) - 1)
            sub = pivot_src[(pivot_src["樓層數"] == f) & (pivot_src["橫軸戶別"] == u)].sort_values("交易年月", ascending=False)
            cell = ws.cell(row=cur_row, column=col)
            if len(sub) > 0:
                row = sub.iloc[0]
                unit_p = row["扣車位單價"]
                ym = str(row["交易年月"])
                note = str(row.get("備註", "")) if pd.notna(row.get("備註")) else ""
                tags = [f"({t})" for t in ["露", "特", "裝"] if t in note]
                if len(sub) > 1:
                    tags.append("(重)")
                cell.value = f"{unit_p:.2f}萬{''.join(tags[:2])}"
                cell.font = font_2026 if ("2026" in ym or "115" in ym) else font_old
            cell.alignment = center_align
            cell.border = Border(
                left=med_dark if is_sep else thin_side,
                right=med_dark if is_last else thin_side,
                top=thin_side,
                bottom=med_dark if f == 1 else thin_side,
            )
        cur_row += 1

    ws.column_dimensions["A"].width = 13
    for idx in range(len(units)):
        ws.column_dimensions[get_column_letter(idx + 2)].width = 12.5
    ws.freeze_panes = "B5"

    ws2 = wb.create_sheet("交易明細")
    cols = list(case_df.columns)
    for c_idx, c_name in enumerate(cols, start=1):
        hc = ws2.cell(row=1, column=c_idx, value=c_name)
        hc.font = Font(name="Microsoft JhengHei", size=10, bold=True, color="FFFFFF")
        hc.fill = PatternFill("solid", fgColor="1E293B")
        hc.alignment = center_align
    for r_idx, row_vals in enumerate(case_df.itertuples(index=False), start=2):
        for c_idx, v in enumerate(row_vals, start=1):
            ws2.cell(row=r_idx, column=c_idx, value=v).font = Font(name="Microsoft JhengHei", size=9)
    for c_idx in range(1, len(cols) + 1):
        ws2.column_dimensions[get_column_letter(c_idx)].width = 14

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

def parse_moi_zip(content_bytes):
    z = zipfile.ZipFile(io.BytesIO(content_bytes))
    cleaned_rows = []
    for prefix, city_name in [("a", "台北市"), ("f", "新北市")]:
        target_file = f"{prefix}_lvr_land_b.csv" if f"{prefix}_lvr_land_b.csv" in z.namelist() else f"{prefix}_lvr_land_a.csv"
        if target_file not in z.namelist():
            continue
        with z.open(target_file) as f:
            raw_df = pd.read_csv(f, skiprows=[1], engine="python", on_bad_lines="skip", encoding="utf-8-sig")

        for _, row in raw_df.iterrows():
            try:
                ym_str = format_ym(row.get("交易年月日", ""))
                if len(ym_str) >= 4 and ym_str[:4].isdigit() and int(ym_str[:4]) < 2025:
                    continue

                total_price = float(row.get("總價元", 0)) / 10000
                total_area_sqm = float(row.get("建物移轉總面積平方公尺", 0))
                total_area = total_area_sqm * 0.3025
                park_price = float(row.get("車位總價元", 0)) / 10000
                park_area_sqm = float(row.get("車位移轉總面積平方公尺", 0))
                park_area = park_area_sqm * 0.3025
                net_area_sqm = total_area_sqm - park_area_sqm
                net_area = total_area - park_area
                net_unit = (total_price - park_price) / net_area if net_area > 0 else 0

                main_sqm = pd.to_numeric(row.get("主建物面積", 0), errors="coerce") or 0
                sub_sqm = pd.to_numeric(row.get("附屬建物面積", 0), errors="coerce") or 0
                if net_area_sqm > 0 and (main_sqm + sub_sqm) > 0:
                    public_ratio = round((1 - (main_sqm + sub_sqm) / net_area_sqm) * 100, 1)
                else:
                    public_ratio = None

                note = str(row.get("備註", "")) if pd.notna(row.get("備註")) else ""
                tags = []
                if "露" in note: tags.append("露")
                if "裝" in note: tags.append("裝")
                if "特殊" in note or "親友" in note: tags.append("特")
                main_use = str(row.get("主要用途", ""))
                floor = str(row.get("移轉層次", ""))
                total_floor = str(row.get("總樓層數", ""))
                is_excluded = "是" if ("解約" in note or ("商業" in main_use and "一層" in floor) or floor == "一層") else "否"
                dist = f"{city_name}{str(row.get('鄉鎮市區', ''))}"
                raw_dong = str(row.get("棟及號", "")).strip() if pd.notna(row.get("棟及號")) else ""

                cleaned_rows.append({
                    "建案名稱": str(row.get("建案名稱", row.get("鄉鎮市區", "未命名"))),
                    "行政區": dist,
                    "交易年月": ym_str,
                    "門牌": str(row.get("土地位置建物門牌", "")),
                    "原始棟及號": raw_dong,
                    "戶號": clean_unit_no(raw_dong),
                    "樓層": floor,
                    "總樓層": total_floor,
                    "總價(萬)": round(total_price, 1),
                    "建坪": round(total_area, 2),
                    "車位價(萬)": round(park_price, 1),
                    "車位坪": round(park_area, 2),
                    "扣車位單價": round(net_unit, 2),
                    "公設比(%)": public_ratio,
                    "格局": f"{row.get('建物現況格局-房', 0)}房{row.get('建物現況格局-廳', 0)}廳",
                    "備註": "+".join(tags) if tags else note[:20],
                    "是否排除": is_excluded
                })
            except Exception:
                continue
    return pd.DataFrame(cleaned_rows)

def fetch_moi_opendata():
    headers = {"User-Agent": "Mozilla/5.0"}
    current_roc_year = datetime.now().year - 1911
    urls = [("當期", "[https://plvr.land.moi.gov.tw/Download?type=zip&fileName=lvr_landcsv.zip](https://plvr.land.moi.gov.tw/Download?type=zip&fileName=lvr_landcsv.zip)")]
    for y in range(114, current_roc_year + 1):
        for s in range(1, 5):
            urls.append((f"{y}S{s}", f"[https://plvr.land.moi.gov.tw/DownloadSeason?season=](https://plvr.land.moi.gov.tw/DownloadSeason?season=){y}S{s}&type=zip&fileName=lvr_landcsv.zip"))

    dfs = []
    ok_list = []
    fail_list = []
    for label, u in urls:
        success = False
        last_err = ""
        for _attempt in range(3):
            try:
                resp = requests.get(u, headers=headers, timeout=45)
                if resp.status_code == 200 and len(resp.content) > 1000:
                    part = parse_moi_zip(resp.content)
                    if not part.empty:
                        dfs.append(part)
                        ok_list.append(f"{label}({len(part)}筆)")
                        success = True
                        break
                    else:
                        last_err = "檔案無資料"
                else:
                    last_err = f"HTTP {resp.status_code}"
            except Exception as e:
                last_err = str(e)[:30]
            time.sleep(1.2)

        if not success:
            fail_list.append(f"{label}({last_err})")
        time.sleep(0.5)

    if ok_list:
        st.info("成功下載期別：" + "、".join(ok_list))
    if fail_list:
        st.warning("未成功下載期別：" + "、".join(fail_list))
    if not dfs:
        return pd.DataFrame()
    combined = pd.concat(dfs, ignore_index=True)
    combined = combined.drop_duplicates(
        subset=["建案名稱", "門牌", "原始棟及號", "戶號", "樓層", "交易年月", "總價(萬)", "建坪"]
    )
    try:
        combined.to_pickle(CACHE_FILE)
    except Exception:
        pass
    return combined

# --- 啟動時載入本機快取 ---
if "live_df" not in st.session_state and os.path.exists(CACHE_FILE):
    try:
        st.session_state["live_df"] = pd.read_pickle(CACHE_FILE)
    except Exception:
        pass

if "ntpc_lic_df" not in st.session_state and os.path.exists(NTPC_LIC_CACHE):
    try:
        st.session_state["ntpc_lic_df"] = pd.read_pickle(NTPC_LIC_CACHE)
    except Exception:
        pass

if "tpe_lic_df" not in st.session_state and os.path.exists(TPE_LIC_CACHE):
    try:
        st.session_state["tpe_lic_df"] = pd.read_pickle(TPE_LIC_CACHE)
    except Exception:
        pass

lic_map = load_license_map()

# --- 側邊欄 ---
with st.sidebar:
    st.markdown("### 資料管理")
    current_roc = datetime.now().year - 1911
    if os.path.exists(CACHE_FILE):
        mtime = datetime.fromtimestamp(os.path.getmtime(CACHE_FILE)).strftime("%Y-%m-%d %H:%M")
        st.caption(f"⚡ 實登快取：{mtime}")
    if os.path.exists(NTPC_LIC_CACHE):
        lmtime = datetime.fromtimestamp(os.path.getmtime(NTPC_LIC_CACHE)).strftime("%Y-%m-%d %H:%M")
        st.caption(f"🏛️ 新北建照快取：{lmtime}")
    if os.path.exists(TPE_LIC_CACHE):
        tmtime = datetime.fromtimestamp(os.path.getmtime(TPE_LIC_CACHE)).strftime("%Y-%m-%d %H:%M")
        st.caption(f"🏛️ 台北使照快取：{tmtime}")

    if st.button(f"🔄 同步雙北實登 (114–{current_roc}年)", use_container_width=True):
        with st.spinner("下載雙北實登資料中（含自動重試與 115S1 容錯解析）..."):
            try:
                live = fetch_moi_opendata()
                if not live.empty:
                    st.session_state["live_df"] = live
                    st.success(f"實登更新：共 {len(live)} 筆")
                else:
                    st.warning("內政部伺服器未回傳有效資料。")
            except Exception as e:
                st.error(f"連線逾時：{e}")

    if st.button("🏛️ 同步雙北建照使照", use_container_width=True):
        with st.spinner("下載雙北建照與使照開放資料..."):
            ntpc_df = fetch_ntpc_licenses()
            if not ntpc_df.empty:
                st.session_state["ntpc_lic_df"] = ntpc_df
                st.success(f"新北建照更新：共 {len(ntpc_df)} 筆")
            tpe_df = fetch_tpe_licenses()
            if not tpe_df.empty:
                st.session_state["tpe_lic_df"] = tpe_df
                st.success(f"台北使照更新：共 {len(tpe_df)} 筆")

    if st.button("🧹 清除舊地圖座標快取", use_container_width=True):
        if os.path.exists(GEO_CACHE_FILE):
            os.remove(GEO_CACHE_FILE)
        st.success("已清除！下次載入將以新版定位重抓。")

    st.divider()
    exclude_bad = st.checkbox("排除一樓店面與解約戶", value=True)
    exclude_special = st.checkbox("排除特殊戶（露/特/裝）", value=False)

df = st.session_state.get("live_df", pd.DataFrame())
ntpc_lic_df = st.session_state.get("ntpc_lic_df", pd.DataFrame())
tpe_lic_df = st.session_state.get("tpe_lic_df", pd.DataFrame())

if df.empty:
    st.info(f"請展開左側欄點擊「🔄 同步雙北實登 (114–{current_roc}年)」載入資料。")
    st.stop()

for col in ["總價(萬)", "建坪", "扣車位單價", "車位價(萬)"]:
    if col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

df["交易年月"] = df["交易年月"].astype(str)
df["西元年"] = df["交易年月"].str[:4]
df = df[~(df["西元年"].str.isdigit() & (df["西元年"].astype(int, errors="ignore") < 2025))].copy() if df["西元年"].str.isdigit().any() else df
df["民國年"] = df["西元年"].apply(lambda x: f"{int(x)-1911}年" if x.isdigit() else "其他")
df["月份"] = df["交易年月"].str[5:7].apply(lambda x: f"{int(x)}月" if x.isdigit() else "其他")
df["季別"] = df["交易年月"].apply(lambda ym: f"Q{(int(ym[5:7])-1)//3+1}" if ym[5:7].isdigit() else "其他")

with st.sidebar:
    st.divider()
    st.markdown("### 區域與時間篩選")
    all_dists = sorted(df["行政區"].dropna().unique().tolist())
    selected_dists = st.multiselect("行政區（雙北）", all_dists, placeholder="全部雙北行政區")
    if selected_dists:
        df = df[df["行政區"].isin(selected_dists)]

    years = sorted([y for y in df["民國年"].dropna().unique().tolist() if y != "其他"])
    sel_years = st.multiselect("年份（民國）", years, default=years)
    if sel_years:
        df = df[df["民國年"].isin(sel_years)]

    quarters = sorted(df["季別"].dropna().unique().tolist())
    sel_quarters = st.multiselect("季度", quarters, placeholder="全部季度")
    if sel_quarters:
        df = df[df["季別"].isin(sel_quarters)]

    months = sorted(df["月份"].dropna().unique().tolist(), key=lambda x: int(x.replace("月","")) if x.replace("月","").isdigit() else 99)
    sel_months = st.multiselect("月份", months, placeholder="全部月份")
    if sel_months:
        df = df[df["月份"].isin(sel_months)]

h_left, h_mid, h_right = st.columns([2.3, 2.0, 1.1])
with h_left:
    st.markdown("""
        <div class="brand-title">甲桂林廣告雙北實登｜業主報告版</div>
        <div class="brand-sub">EXECUTIVE PROPERTY BI DASHBOARD</div>
    """, unsafe_allow_html=True)
with h_mid:
    all_projects = ["📊 【全區成交總覽 / 競品PK】"] + sorted(df["建案名稱"].dropna().unique().tolist())
    selected_case = st.selectbox("選擇建案或區域", all_projects, label_visibility="collapsed")
with h_right:
    dist_badge = "、".join(selected_dists) if selected_dists else "台北市 / 新北市"
    st.markdown(f'<div style="text-align:right; padding-top:6px;"><span class="hero-tag">{dist_badge}</span></div>', unsafe_allow_html=True)

is_area_view = (selected_case == "📊 【全區成交總覽 / 競品PK】")
case_all = df.copy() if is_area_view else df[df["建案名稱"] == selected_case].copy()
case_df = case_all.copy()
if exclude_bad and "是否排除" in case_df.columns:
    case_df = case_df[case_df["是否排除"] != "是"]
if exclude_special and "備註" in case_df.columns:
    case_df = case_df[~case_df["備註"].astype(str).str.contains("露|特|裝", na=False)]

n_filtered = len(case_df)
avg_unit = case_df["扣車位單價"].mean() if n_filtered > 0 else 0
min_unit = case_df["扣車位單價"].min() if n_filtered > 0 else 0
max_unit = case_df["扣車位單價"].max() if n_filtered > 0 else 0
avg_total = case_df["總價(萬)"].mean() if n_filtered > 0 else 0
sum_billion = case_df["總價(萬)"].sum() / 10000 if n_filtered > 0 else 0
valid_yms = sorted([y for y in case_df["交易年月"].dropna().unique() if "-" in y])
first_ym = valid_yms[0] if valid_yms else "-"
latest_ym = valid_yms[-1] if valid_yms else "-"
months_span = calc_months_span(case_df["交易年月"]) if n_filtered > 0 else 1
avg_monthly_sales = n_filtered / months_span if n_filtered > 0 else 0

park_df = case_df[case_df["車位價(萬)"] > 0]["車位價(萬)"] if n_filtered > 0 else pd.Series(dtype=float)
park_avg = park_df.mean() if len(park_df) > 0 else 0
park_chip = f"{park_avg:.0f}" if len(park_df) > 0 else "-"

dist_label = "、".join(selected_dists) if selected_dists else "雙北全區"
display_title = f"{dist_label}｜全區成交總覽" if is_area_view else selected_case
district = dist_label if is_area_view else (case_all["行政區"].iloc[0] if "行政區" in case_all.columns and len(case_all) > 0 else "")

tab1, tab2, tab3, tab4 = st.tabs(["戰情總覽", "交易明細", "地產新聞", "AI 報告輔助"])

with tab1:
    row1_left, row1_right = st.columns([1.05, 1.05], gap="medium")

    with row1_left:
        st.markdown(f"""
        <div class="bento-card">
            <div class="hero-head">
                <span class="hero-title">{display_title}</span>
                <span class="hero-tag">{district}</span>
            </div>
            <div class="hero-kpi-row">
                <div>
                    <span class="hero-big-num">{avg_unit:.1f}</span><span class="hero-big-unit">萬/坪</span>
                    <div class="hero-sub-label">平均成交單價（扣車位）</div>
                </div>
                <div style="text-align:right;">
                    <span class="hero-speed-num">{avg_monthly_sales:.1f}</span><span class="hero-speed-unit">戶/月</span>
                    <div class="hero-sub-label">平均月去化速度</div>
                </div>
            </div>
            <div class="mini-grid">
                <div class="mini-chip">
                    <div class="mini-label">單價區間</div>
                    <div class="mini-val">{min_unit:.1f}–{max_unit:.1f}<span class="mini-unit">萬</span></div>
                </div>
                <div class="mini-chip">
                    <div class="mini-label">平均總價</div>
                    <div class="mini-val">{avg_total:,.0f}<span class="mini-unit">萬</span></div>
                </div>
                <div class="mini-chip">
                    <div class="mini-label">車位均價</div>
                    <div class="mini-val">{park_chip}<span class="mini-unit">萬</span></div>
                </div>
                <div class="mini-chip">
                    <div class="mini-label">累計成交</div>
                    <div class="mini-val">{n_filtered}<span class="mini-unit">筆（{sum_billion:.1f}億）</span></div>
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)

    with row1_right:
        with st.container(border=True):
            st.markdown(f"**月度成交趨勢與去化單價**  \n<span style='font-size:0.78rem;color:#64748B;'>{first_ym} – {latest_ym} 交易筆數與單價走勢</span>", unsafe_allow_html=True)
            monthly = case_df.groupby("交易年月").agg(
                交易筆數=("門牌", "count"),
                平均單價=("扣車位單價", "mean")
            ).reset_index().sort_values("交易年月")

            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=monthly["交易年月"], y=monthly["交易筆數"], name="成交筆數",
                marker_color="#2C3E50", width=0.55, yaxis="y1"
            ))
            fig.add_trace(go.Scatter(
                x=monthly["交易年月"], y=monthly["平均單價"].round(1), name="平均單價 (萬/坪)",
                mode="lines+markers", line=dict(color="#B89758", width=2.2),
                marker=dict(size=6, color="#FFFFFF", line=dict(color="#B89758", width=2)), yaxis="y2"
            ))
            fig.update_layout(
                height=210, plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF",
                showlegend=False,
                xaxis=dict(type="category", title="", tickfont=dict(size=10, color="#64748B")),
                yaxis=dict(title="", gridcolor="#F1EFEA", tickfont=dict(size=10, color="#64748B")),
                yaxis2=dict(title="", overlaying="y", side="right", showgrid=False, tickfont=dict(size=10, color="#B89758")),
                margin=dict(l=20, r=20, t=10, b=20)
            )
            st.plotly_chart(fig, use_container_width=True)

    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

    if is_area_view:
        with st.container(border=True):
            st.markdown("#### 雙北建案分佈地圖（含均價標籤・依 PR 分色）")
            st.caption("底圖：內政部國土測繪中心通用電子地圖｜紅：PR75↑ 黃：PR50–74 藍：PR25–49 綠：PR0–24")
            geo_map = load_geo_cache()
            proj_stats = case_df.groupby("建案名稱").agg(
                行政區=("行政區", "first"),
                門牌=("門牌", "first"),
                平均單價=("扣車位單價", "mean"),
                成交筆數=("門牌", "count"),
            ).reset_index()

            if len(proj_stats) > 0:
                q1, q2, q3 = proj_stats["平均單價"].quantile([0.25, 0.5, 0.75]).tolist()
                valid_coords = []
                markers_data = []
                for _, r in proj_stats.head(60).iterrows():
                    coord = geocode_address(r["門牌"], r["行政區"], geo_map, fallback_case_name=r["建案名稱"])
                    if not coord:
                        continue
                    valid_coords.append(coord)
                    markers_data.append((r, coord))

                center = [
                    sum(c[0] for c in valid_coords) / len(valid_coords),
                    sum(c[1] for c in valid_coords) / len(valid_coords),
                ] if valid_coords else [25.0330, 121.5654]

                m = folium.Map(
                    location=center,
                    zoom_start=13 if selected_dists else 12,
                    tiles="[https://wmts.nlsc.gov.tw/wmts/EMAP/default/GoogleMapsCompatible/](https://wmts.nlsc.gov.tw/wmts/EMAP/default/GoogleMapsCompatible/){z}/{y}/{x}",
                    attr="內政部國土測繪中心",
                )
                for r, coord in markers_data:
                    color = get_price_color(r["平均單價"], q1, q2, q3)
                    tag_html = f"""
                    <div style="
                        display:inline-flex; align-items:center; gap:4px;
                        background:#FFFFFF; border:1.5px solid {color}; border-radius:6px;
                        padding:2px 6px; font-size:11px; font-weight:700; color:#1E293B;
                        white-space:nowrap; box-shadow:0 1px 4px rgba(0,0,0,0.18);
                    ">
                        <span style="width:7px;height:7px;border-radius:50%;background:{color};display:inline-block;"></span>
                        {r['建案名稱']}｜{r['平均單價']:.1f}萬
                    </div>
                    """
                    folium.Marker(
                        location=coord,
                        tooltip=f"{r['建案名稱']}｜{r['平均單價']:.1f}萬/坪（{r['成交筆數']}戶）",
                        icon=folium.DivIcon(html=tag_html),
                    ).add_to(m)
                st_folium(m, width=None, height=440, returned_objects=[])

        st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown("#### 競品 PK 比較與月度疊圖")
            proj_options = sorted(case_df["建案名稱"].dropna().unique().tolist())
            pk_default = proj_options[:3] if len(proj_options) >= 3 else proj_options
            pk_cases = st.multiselect("勾選 2～4 個同生活圈建案進行並排比較", proj_options, default=pk_default, max_selections=4)

            if pk_cases:
                pk_rows = []
                fig_pk = go.Figure()
                for p in pk_cases:
                    sub = case_df[case_df["建案名稱"] == p]
                    p_yms = sorted([y for y in sub["交易年月"].dropna().unique() if "-" in y])
                    p_span = calc_months_span(sub["交易年月"])
                    p_cnt = len(sub)
                    pk_rows.append({
                        "建案名稱": p,
                        "首筆實登": p_yms[0] if p_yms else "-",
                        "揭露戶數": p_cnt,
                        "平均單價(萬/坪)": round(sub["扣車位單價"].mean(), 1),
                        "總價帶(萬)": f"{sub['總價(萬)'].min():,.0f}–{sub['總價(萬)'].max():,.0f}",
                        "月均去化(戶/月)": round(p_cnt / p_span, 1)
                    })
                    m_sub = sub.groupby("交易年月").agg(筆數=("門牌", "count")).reset_index().sort_values("交易年月")
                    fig_pk.add_trace(go.Scatter(x=m_sub["交易年月"], y=m_sub["筆數"], mode="lines+markers", name=p))

                st.dataframe(pd.DataFrame(pk_rows), use_container_width=True, hide_index=True)
                fig_pk.update_layout(
                    height=300, plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF",
                    xaxis=dict(type="category", title=""),
                    yaxis=dict(title="月成交戶數", gridcolor="#F1EFEA"),
                    legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="left", x=0),
                    margin=dict(l=30, r=30, t=25, b=25)
                )
                st.plotly_chart(fig_pk, use_container_width=True)
    else:
        row2_left, row2_right = st.columns([0.92, 1.28], gap="medium")

        with row2_left:
            with st.container(border=True):
                spec, max_tf = build_spec_from_moi(case_df, district, first_ym, latest_ym, avg_unit, min_unit, max_unit, park_avg)

                # 先跑雙北建照／使照三層比對，讓起造人、使用分區、樓層直接帶入基本資料
                is_tpe = ("台北" in district or "臺北" in district)
                active_lic_df = tpe_lic_df if is_tpe else ntpc_lic_df
                matched_lic, cand_df, match_status = match_license(
                    selected_case, district, spec.get("基地位置", ""), max_tf, active_lic_df, lic_map
                )

                # --- 組裝漢寶捷運學府6 同款 14 項基本資料（不含銷售率）---
                spec_overrides = load_spec_overrides()
                ov = spec_overrides.get(selected_case, {})

                area_by_room = []
                if n_filtered > 0 and "格局" in case_df.columns:
                    tmp_df = case_df.copy()
                    tmp_df["房數"] = tmp_df["格局"].astype(str).str.extract(r"(\d+房)")[0]
                    tmp_df["純建坪"] = tmp_df["建坪"] - tmp_df.get("車位坪", 0)
                    for rm, grp in tmp_df.dropna(subset=["房數"]).groupby("房數"):
                        a_min, a_max = grp["純建坪"].min(), grp["純建坪"].max()
                        if pd.notna(a_min) and a_max > 0:
                            area_by_room.append(f"{rm}：{a_min:.0f}–{a_max:.0f}坪" if abs(a_max - a_min) >= 1 else f"{rm}：{a_min:.0f}坪")
                auto_area_plan = "，".join(area_by_room) if area_by_room else spec.get("坪數規劃", "-")

                latest_roc_yr = int(latest_ym[:4]) - 1911 if latest_ym[:4].isdigit() else 115
                park_part = f"，車位均{park_avg:.0f}萬" if park_avg > 0 else ""
                auto_price_str = f"{latest_roc_yr}年實登{n_filtered}筆均{avg_unit:.1f}萬{park_part}"

                lic_prop = matched_lic.get("proprietor", "") if matched_lic else ""
                lic_zone = matched_lic.get("land_use_zoning", "") if matched_lic else ""
                lic_stories = matched_lic.get("number_of_stories", "") if matched_lic else ""

                spec_items = [
                    ("投資興建", ov.get("投資興建") or lic_prop or "待確認", True),
                    ("基地位置", ov.get("基地位置") or spec.get("基地位置", "待確認"), False),
                    ("使用分區", ov.get("使用分區") or lic_zone or "待確認", False),
                    ("基地面積", ov.get("基地面積") or "待確認", True),
                    ("建築設計", ov.get("建築設計") or "待確認", False),
                    ("營造公司", ov.get("營造公司") or "待確認", False),
                    ("房屋結構", ov.get("房屋結構") or "RC", False),
                    ("樓層規劃", ov.get("樓層規劃") or (f"{lic_stories}F" if lic_stories else spec.get("樓層規劃", "待確認")), True),
                    ("棟戶規劃", ov.get("棟戶規劃") or spec.get("棟戶規劃", "待確認"), True),
                    ("坪數規劃", ov.get("坪數規劃") or auto_area_plan, True),
                    ("成交價格", ov.get("成交價格") or auto_price_str, True),
                    ("公設比", ov.get("公設比") or spec.get("實測公設比", "待確認"), False),
                    ("完工日期", ov.get("完工日期") or "待確認", False),
                    ("推案時間", ov.get("推案時間") or f"{first_ym.replace('-', '年')}月（依首筆實登）", True),
                ]

                st.markdown('<div class="spec-section-title">➢ 基本資料</div>', unsafe_allow_html=True)
                spec_html = '<div class="spec-list">'
                for k, v, is_hl in spec_items:
                    cls = "spec-row highlight" if is_hl else "spec-row"
                    spec_html += f'<div class="{cls}">{k}：{v}</div>'
                spec_html += '</div>'
                st.markdown(spec_html, unsafe_allow_html=True)

                feat_text = ov.get("個案特色", "")
                st.markdown('<div class="spec-section-title">➢ 個案特色</div>', unsafe_allow_html=True)
                if feat_text.strip():
                    lis = "".join(f"<li>{line.strip()}</li>" for line in feat_text.splitlines() if line.strip())
                    st.markdown(f'<ul class="spec-feat-ul">{lis}</ul>', unsafe_allow_html=True)
                else:
                    st.caption("尚未填寫個案特色，可點擊下方按鈕自動搜尋補齊。")

                # --- 一鍵上網搜尋並補齊缺漏欄位（永久存檔、不覆蓋實登與手動資料）---
                if st.button("🔍 自動上網搜尋並補齊缺漏欄位", key=f"autofill_{selected_case}", use_container_width=True):
                    with st.spinner("透過 Google 搜尋建案規格表（抓到後永久存檔）..."):
                        found, err = auto_fill_spec_with_search(selected_case, district)
                        if err:
                            if "429" in err or "RESOURCE_EXHAUSTED" in err:
                                st.warning("Gemini API 免費額度已達上限（429），請稍後再試或展開下方手動補齊。")
                            else:
                                st.error(f"搜尋或解析失敗：{err}")
                        elif found:
                            cur = spec_overrides.get(selected_case, {})
                            for k, v in found.items():
                                if v and not str(cur.get(k, "")).strip():
                                    cur[k] = str(v).strip()
                            spec_overrides[selected_case] = cur
                            save_spec_overrides(spec_overrides)
                            st.success("已自動搜尋並補齊欄位（已永久存檔）！")
                            st.rerun()

                # --- 手動微調表單 ---
                with st.expander("✏️ 編輯 / 補齊此建案基本資料與特色"):
                    with st.form(key=f"spec_form_{selected_case}"):
                        e_inv = st.text_input("投資興建", value=ov.get("投資興建", lic_prop))
                        e_loc = st.text_input("基地位置", value=ov.get("基地位置", spec.get("基地位置", "")))
                        e_zone = st.text_input("使用分區", value=ov.get("使用分區", lic_zone))
                        e_area = st.text_input("基地面積", value=ov.get("基地面積", ""), placeholder="例：1,141坪")
                        e_arch = st.text_input("建築設計", value=ov.get("建築設計", ""))
                        e_build = st.text_input("營造公司", value=ov.get("營造公司", ""))
                        e_struct = st.text_input("房屋結構", value=ov.get("房屋結構", "RC"))
                        e_floor = st.text_input("樓層規劃", value=ov.get("樓層規劃", f"{lic_stories}F" if lic_stories else ""))
                        e_unit = st.text_input("棟戶規劃", value=ov.get("棟戶規劃", ""), placeholder="例：2棟，309戶住家，13戶店面")
                        e_ping = st.text_input("坪數規劃", value=ov.get("坪數規劃", auto_area_plan))
                        e_ratio = st.text_input("公設比", value=ov.get("公設比", ""))
                        e_done = st.text_input("完工日期", value=ov.get("完工日期", ""), placeholder="例：2030年Q4")
                        e_launch = st.text_input("推案時間", value=ov.get("推案時間", f"{first_ym.replace('-', '年')}月"))
                        e_feat = st.text_area("個案特色（一行一點）", value=ov.get("個案特色", ""), height=90)
                        if st.form_submit_button("💾 永久儲存基本資料", use_container_width=True):
                            spec_overrides[selected_case] = {
                                "投資興建": e_inv, "基地位置": e_loc, "使用分區": e_zone,
                                "基地面積": e_area, "建築設計": e_arch, "營造公司": e_build,
                                "房屋結構": e_struct, "樓層規劃": e_floor, "棟戶規劃": e_unit,
                                "坪數規劃": e_ping, "公設比": e_ratio, "完工日期": e_done,
                                "推案時間": e_launch, "個案特色": e_feat,
                            }
                            save_spec_overrides(spec_overrides)
                            st.success("已儲存！下次開啟直接套用此版面。")
                            st.rerun()

                if match_status == "multi" and len(cand_df) > 1:
                    with st.expander("🏛️ 同路段有多筆執照，點選正確一筆永久鎖定"):
                        opts = {
                            f"{r.get('license_number','')}｜{r.get('proprietor','')}｜{r.get('number_of_stories','')}層｜{str(r.get('building_site',''))[:18]}": str(r.get("license_number", ""))
                            for _, r in cand_df.iterrows()
                        }
                        chosen = st.selectbox("選擇對應執照", list(opts.keys()), key=f"sel_lic_{selected_case}")
                        if st.button("💾 鎖定此執照", key=f"btn_lic_{selected_case}", use_container_width=True):
                            lic_map[selected_case] = opts[chosen]
                            save_license_map(lic_map)
                            st.success("已鎖定！下次開啟自動帶出。")
                            st.rerun()

                # --- 個案基地與地籍分界小地圖 ---
                geo_map = load_geo_cache()
                coord = geocode_address(spec.get("基地位置", ""), district, geo_map, fallback_case_name=selected_case)
                if coord:
                    mini_m = folium.Map(
                        location=coord,
                        zoom_start=17,
                        tiles="[https://wmts.nlsc.gov.tw/wmts/EMAP/default/GoogleMapsCompatible/](https://wmts.nlsc.gov.tw/wmts/EMAP/default/GoogleMapsCompatible/){z}/{y}/{x}",
                        attr="內政部國土測繪中心",
                    )
                    folium.TileLayer(
                        tiles="[https://wmts.nlsc.gov.tw/wmts/LANDSECT/default/GoogleMapsCompatible/](https://wmts.nlsc.gov.tw/wmts/LANDSECT/default/GoogleMapsCompatible/){z}/{y}/{x}",
                        attr="NLSC 地籍圖",
                        name="地籍分界",
                        overlay=True,
                        opacity=0.6,
                    ).add_to(mini_m)
                    folium.Marker(
                        location=coord,
                        tooltip=f"{selected_case}（{avg_unit:.1f}萬/坪）",
                        icon=folium.Icon(color="darkred", icon="home"),
                    ).add_to(mini_m)
                    folium.LayerControl().add_to(mini_m)

                    st.markdown('<div class="spec-section-title">➢ 基地位置與地籍分界</div>', unsafe_allow_html=True)
                    st_folium(mini_m, width=None, height=260, returned_objects=[])

                with st.expander("📍 手動修正此建案座標（貼上 Google Maps 經緯度）"):
                    col_lat, col_lon = st.columns(2)
                    def_lat = float(coord[0]) if coord else 25.0330
                    def_lon = float(coord[1]) if coord else 121.5654
                    in_lat = col_lat.number_input("緯度 (lat)", value=def_lat, format="%.6f", key=f"lat_{selected_case}")
                    in_lon = col_lon.number_input("經度 (lon)", value=def_lon, format="%.6f", key=f"lon_{selected_case}")
                    if st.button("💾 儲存精準座標", key=f"save_geo_{selected_case}", use_container_width=True):
                        geo_map[f"MANUAL::{selected_case}"] = [float(in_lat), float(in_lon)]
                        save_geo_cache(geo_map)
                        st.success("已鎖定此建案座標！")
                        st.rerun()

                if is_tpe:
                    st.link_button("🏛️ 台北市建管處執照存根查詢", "[https://dba.gov.taipei/](https://dba.gov.taipei/)", use_container_width=True)
                else:
                    st.link_button("🏛️ 開啟新北建物套繪圖台 (GeoViewer)", NTPC_GEOVIEWER_URL, use_container_width=True)

        with row2_right:
            with st.container(border=True):
                m_h, m_dl = st.columns([3.2, 1.3])
                with m_h:
                    st.markdown("**樓層戶別銷控矩陣 (Sales Control Matrix)**  \n<span style='font-size:0.78rem;color:#B91C1C;'>紅字代表 115年(2026) 成交</span><span style='font-size:0.78rem;color:#64748B;'>｜黑字代表 114年 成交｜已分棟上色</span>", unsafe_allow_html=True)

                if n_filtered > 0:
                    pivot_src = case_df.copy()
                    pivot_src["樓層數"] = pivot_src["樓層"].apply(parse_floor_num)
                    if "戶號" in pivot_src.columns and pivot_src["戶號"].astype(str).str.strip().replace("nan", "").ne("").any():
                        pivot_src["橫軸戶別"] = pivot_src["戶號"].astype(str).str.strip()
                    else:
                        pivot_src["橫軸戶別"] = pivot_src.apply(
                            lambda r: f"{str(r.get('格局','')).replace('0廳','')} ({r['建坪']:.0f}坪)" if pd.notna(r['建坪']) else "一般戶",
                            axis=1
                        )

                    units = sorted(pivot_src["橫軸戶別"].dropna().unique().tolist(), key=natural_sort_key)
                    bldg_groups = [get_building_group(u) for u in units]
                    unique_bldgs = list(dict.fromkeys(bldg_groups))
                    bldg_color_map = {b: BLDG_PALETTE[i % len(BLDG_PALETTE)] for i, b in enumerate(unique_bldgs)}
                    max_f = int(pivot_src["樓層數"].max()) if pivot_src["樓層數"].max() > 0 else 15

                    excel_bytes = build_styled_excel(
                        selected_case, pivot_src, units, bldg_groups, bldg_color_map, max_f, case_df
                    )
                    with m_dl:
                        st.download_button(
                            "📥 匯出同款 Excel", data=excel_bytes,
                            file_name=f"{selected_case}_銷控表.xlsx",
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            use_container_width=True
                        )

                    html = ['<div class="matrix-wrap"><table class="sales-matrix">']
                    html.append('<thead><tr><th style="background:#FAF9F6; border-right:2px solid #334155;">樓層＼戶別</th>')
                    for idx, u in enumerate(units):
                        bg = bldg_color_map[bldg_groups[idx]]
                        sep_cls = ' class="bldg-sep"' if (idx > 0 and bldg_groups[idx] != bldg_groups[idx - 1]) else ''
                        html.append(f'<th{sep_cls} style="background:{bg};">{u}</th>')
                    html.append('</tr><tr><th class="sub-head" style="background:#FAF9F6; border-right:2px solid #334155;">平均建坪</th>')
                    for idx, u in enumerate(units):
                        bg = bldg_color_map[bldg_groups[idx]]
                        sep_cls = ' bldg-sep' if (idx > 0 and bldg_groups[idx] != bldg_groups[idx - 1]) else ''
                        avg_a = pivot_src[pivot_src["橫軸戶別"] == u]["建坪"].mean()
                        txt = f"{avg_a:.1f}坪" if pd.notna(avg_a) else "-"
                        html.append(f'<th class="sub-head{sep_cls}" style="background:{bg};">{txt}</th>')
                    html.append('</tr><tr><th class="sub-head" style="background:#FAF9F6; border-right:2px solid #334155; border-bottom:2px solid #334155;">平均總價</th>')
                    for idx, u in enumerate(units):
                        bg = bldg_color_map[bldg_groups[idx]]
                        sep_cls = ' bldg-sep' if (idx > 0 and bldg_groups[idx] != bldg_groups[idx - 1]) else ''
                        avg_t = pivot_src[pivot_src["橫軸戶別"] == u]["總價(萬)"].mean()
                        txt = f"{avg_t:,.0f}萬" if pd.notna(avg_t) else "-"
                        html.append(f'<th class="sub-head{sep_cls}" style="background:{bg}; border-bottom:2px solid #334155;">{txt}</th>')
                    html.append('</tr></thead><tbody>')

                    for f in range(max_f, 0, -1):
                        html.append(f'<tr><td class="floor-col">{f}F</td>')
                        for idx, u in enumerate(units):
                            sep_cls = 'bldg-sep' if (idx > 0 and bldg_groups[idx] != bldg_groups[idx - 1]) else ''
                            sub = pivot_src[(pivot_src["樓層數"] == f) & (pivot_src["橫軸戶別"] == u)].sort_values("交易年月", ascending=False)
                            if len(sub) > 0:
                                row = sub.iloc[0]
                                unit_p = row["扣車位單價"]
                                ym = str(row["交易年月"])
                                note = str(row.get("備註", "")) if pd.notna(row.get("備註")) else ""
                                tags = [f"({t})" for t in ["露", "特", "裝"] if t in note]
                                if len(sub) > 1: tags.append("(重)")
                                cls = "price-2026" if ("2026" in ym or "115" in ym) else "price-old"
                                full_cls = f"{cls} {sep_cls}".strip()
                                html.append(f'<td class="{full_cls}">{unit_p:.2f}萬{"".join(tags[:2])}</td>')
                            else:
                                td_cls = f' class="{sep_cls}"' if sep_cls else ''
                                html.append(f'<td{td_cls}></td>')
                        html.append('</tr>')
                    html.append('</tbody></table></div>')
                    st.markdown("".join(html), unsafe_allow_html=True)

with tab2:
    st.markdown(f"#### {display_title}｜交易明細（{n_filtered} 筆）")
    st.dataframe(case_df, use_container_width=True, hide_index=True)

with tab3:
    st.markdown("#### 地產與國際宏觀房市新聞")
    case_search_label = "搜尋「雙北建案」相關新聞" if is_area_view else f"搜尋「{selected_case}」相關新聞"
    news_topic = st.radio(
        "新聞主題",
        ["雙北房市最新動態", "國際新聞（台灣房地產相關）", case_search_label],
        horizontal=True, label_visibility="collapsed"
    )
    if news_topic == "雙北房市最新動態":
        q = "台北 新北 房市 建案"
    elif news_topic == "國際新聞（台灣房地產相關）":
        q = "(Fed 降息 OR 聯準會 OR 關稅 OR 央行 OR 日圓) 台灣 房地產 房市"
    else:
        q = f"{selected_case} 建案 房地產" if not is_area_view else f"{dist_label} 建案 房地產"

    news_list = fetch_real_estate_news(q)
    if news_list:
        for item in news_list:
            st.markdown(f"""
            <div class="news-card">
                <a class="news-title" href="{item['link']}" target="_blank">{item['title']}</a>
                <div class="news-meta">{item['source']} &nbsp;·&nbsp; {item['pub_date']}</div>
            </div>
            """, unsafe_allow_html=True)
    else:
        st.info("目前暫時查無相關新聞。")

with tab4:
    st.markdown("#### AI 業主報告輔助（點擊按鈕才呼叫）")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("✨ 生成 150 字內簡報摘要", use_container_width=True):
            if not client:
                st.warning("請先在 Streamlit Secrets 設定 GEMINI_API_KEY。")
            else:
                with st.spinner("撰寫中..."):
                    try:
                        prompt = f"""
                        你是甲桂林廣告資深代銷企劃，請根據以下實登數據撰寫 120–150 字簡報摘要，語氣內斂精準、不喊口號：
                        - 標的：{display_title}（{district}）
                        - 成交筆數：{n_filtered} 筆（月均去化 {avg_monthly_sales:.1f} 戶/月），最新紀錄：{latest_ym}
                        - 平均單價：{avg_unit:.1f} 萬/坪（區間 {min_unit:.1f}–{max_unit:.1f}）
                        - 平均總價：{avg_total:,.0f} 萬，車位均價：{park_chip} 萬，成交總額：{sum_billion:.2f} 億
                        """
                        res = client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=prompt,
                        )
                        st.success(res.text)
                    except Exception as e:
                        if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                            st.warning("Gemini API 免費額度已達上限（429），請稍後再試。")
                        else:
                            st.error(f"生成失敗：{e}")
    with c2:
        if st.button("📝 一鍵生成業主週報判讀與策略建議", use_container_width=True):
            if not client:
                st.warning("請先在 Streamlit Secrets 設定 GEMINI_API_KEY。")
            else:
                with st.spinner("結合最新新聞撰寫中..."):
                    try:
                        top_news = fetch_real_estate_news("台北 新北 房市 央行", max_items=3)
                        news_str = "；".join([n["title"] for n in top_news]) if top_news else "無最新新聞"
                        prompt = f"""
                        你是甲桂林廣告專案主管，請撰寫一段放在業主週報結尾的「市場判讀與價格策略建議」（約 180–220 字），語氣沉穩客觀、不喊銷售口號：
                        - 標的：{display_title}（{district}）
                        - 表現：{n_filtered} 筆、均價 {avg_unit:.1f} 萬/坪、月均去化 {avg_monthly_sales:.1f} 戶/月
                        - 近期新聞：{news_str}
                        """
                        res = client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=prompt,
                        )
                        st.info(res.text)
                    except Exception as e:
                        if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                            st.warning("Gemini API 免費額度已達上限（429），請稍後再試。")
                        else:
                            st.error(f"生成失敗：{e}")
