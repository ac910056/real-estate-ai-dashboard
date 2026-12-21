import io
import json
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime

import folium
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from google import genai
from google.genai import types
from openpyxl import Workbook
from openpyxl.formatting.rule import DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from streamlit_folium import st_folium

try:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.oxml import parse_xml
    from pptx.util import Inches, Pt

    PPTX_AVAILABLE = True
except ModuleNotFoundError:
    Presentation = RGBColor = MSO_ANCHOR = PP_ALIGN = parse_xml = Inches = Pt = None
    PPTX_AVAILABLE = False

# --- 網頁設定（含專屬分頁圖示） ---
st.set_page_config(
    page_title="甲桂林廣告雙北實登｜業主報告版",
    page_icon="🏛️",
    layout="wide",
)

CACHE_FILE = "moi_dual_taipei_cache.pkl"
NTPC_LIC_CACHE = "ntpc_licenses_cache.pkl"
TPE_LIC_CACHE = "tpe_licenses_cache.pkl"
PRESALE_BACKUP_CACHE = "presale_backup_cache.pkl"
LIC_MAP_FILE = "license_map.json"
MANUAL_LIC_META_FILE = "manual_license_meta.json"
GEO_CACHE_FILE = "geo_cache.json"
SPEC_OVERRIDE_FILE = "case_spec_overrides.json"
RESALE_CACHE_FILE = "resale_count_cache.json"
ALIAS_MAP_FILE = "case_alias_map.json"
SNAPSHOT_FILE = "sync_snapshot.json"
MEDIA_META_FILE = "case_media_meta.json"
MEDIA_DIR = "case_media"
os.makedirs(MEDIA_DIR, exist_ok=True)

AUTO_LOOKUP_COOLDOWN_SEC = 600
MOI_176351_ZIP_URL = "https://plvr.land.moi.gov.tw/opendata/lvr_buildcasecsv.zip"

NTPC_GEOVIEWER_URL = (
    "https://building-apply.publicwork.ntpc.gov.tw/geoViewer/geoViewAction.do?infopage=1&pas=I30"
)

TPE_LIC_URLS = [
    (
        "115年度",
        "https://data.taipei/api/frontstage/tpeod/dataset/resource.download?rid=0f3f9675-8356-4f1a-9908-1ce8892012fa",
    ),
    (
        "115年度",
        "https://data.taipei/api/frontstage/tpeod/dataset/resource.download?rid=74a8b311-906e-44c4-91fb-7f413842d4e1",
    ),
]

EXTERNAL_SOURCES = [
    ("臺北地政雲 ↗", "https://cloud.land.taipei/"),
    ("台北地政找房+ ↗", "https://dora.land.taipei/"),
    ("新北不動產愛連網 ↗", "https://landire.land.moi.gov.tw/"),
    ("內政部不動產交易實價查詢服務網 ↗", "https://lvr.land.moi.gov.tw/"),
    ("158空間資訊網 ↗", "https://www.158.moi.gov.tw/"),
    ("內政部不動產資訊平台（指數/負擔）", "https://pip.moi.gov.tw/"),
    ("新北建物套繪圖台 (GeoViewer)", NTPC_GEOVIEWER_URL),
    ("臺北市建管處執照存根查詢", "https://dba.gov.taipei/"),
]

MOI_URLS = [
    ("當期", "https://plvr.land.moi.gov.tw/Download?type=zip&fileName=lvr_landcsv.zip"),
    ("114S1", "https://plvr.land.moi.gov.tw/DownloadSeason?season=114S1&type=zip&fileName=lvr_landcsv.zip"),
    ("114S2", "https://plvr.land.moi.gov.tw/DownloadSeason?season=114S2&type=zip&fileName=lvr_landcsv.zip"),
    ("114S3", "https://plvr.land.moi.gov.tw/DownloadSeason?season=114S3&type=zip&fileName=lvr_landcsv.zip"),
    ("114S4", "https://plvr.land.moi.gov.tw/DownloadSeason?season=114S4&type=zip&fileName=lvr_landcsv.zip"),
    ("115S1", "https://plvr.land.moi.gov.tw/DownloadSeason?season=115S1&type=zip&fileName=lvr_landcsv.zip"),
    ("115S2", "https://plvr.land.moi.gov.tw/DownloadSeason?season=115S2&type=zip&fileName=lvr_landcsv.zip"),
    ("115S3", "https://plvr.land.moi.gov.tw/DownloadSeason?season=115S3&type=zip&fileName=lvr_landcsv.zip"),
]

# --- 5 種簡報版型主題定義 ---
THEMES = {
    "建築簡報暖白風（現行）": {
        "app_bg": "#F7F6F2", "card_bg": "#FFFFFF", "chip_bg": "#FAF9F6", "border": "#E5E2D9",
        "text": "#1E293B", "muted": "#64748B", "accent": "#B89758", "tag_bg": "#F4EFE6",
        "tag_fg": "#8C6E36", "spec_title": "#1E3A5F", "spec_hl": "#B45309", "bar_color": "#2C3E50",
        "line_color": "#B89758", "grid_color": "#F1EFEA", "price_new": "#B91C1C", "price_old": "#1E293B",
        "header_sep": "#334155", "banner_bg": "", "banner_fg": "#1E293B", "radius": "14px",
        "shadow": "0 2px 10px rgba(30, 41, 59, 0.03)", "font_family": "'Noto Sans TC', 'Microsoft JhengHei', sans-serif",
        "editorial": False,
    },
    "深海藏青商務董事風": {
        "app_bg": "#EEF2F6", "card_bg": "#FFFFFF", "chip_bg": "#F8FAFC", "border": "#CBD5E1",
        "text": "#0F172A", "muted": "#475569", "accent": "#C5A059", "tag_bg": "#1E293B",
        "tag_fg": "#FDE68A", "spec_title": "#0F172A", "spec_hl": "#B45309", "bar_color": "#1E3A8A",
        "line_color": "#D97706", "grid_color": "#E2E8F0", "price_new": "#B91C1C", "price_old": "#0F172A",
        "header_sep": "#0F172A", "banner_bg": "linear-gradient(135deg, #0F172A 0%, #1E293B 100%)",
        "banner_fg": "#F8FAFC", "radius": "12px", "shadow": "0 4px 16px rgba(15, 23, 42, 0.08)",
        "font_family": "'Noto Sans TC', 'Microsoft JhengHei', sans-serif", "editorial": False,
    },
    "日系極簡建築美學風": {
        "app_bg": "#FAF9F5", "card_bg": "#FAF9F5", "chip_bg": "#F3F1EC", "border": "#9CA3AF",
        "text": "#111827", "muted": "#4B5563", "accent": "#991B1B", "tag_bg": "#FEF2F2",
        "tag_fg": "#991B1B", "spec_title": "#111827", "spec_hl": "#991B1B", "bar_color": "#6B7280",
        "line_color": "#991B1B", "grid_color": "#E5E7EB", "price_new": "#991B1B", "price_old": "#1F2937",
        "header_sep": "#374151", "banner_bg": "", "banner_fg": "#111827", "radius": "0px",
        "shadow": "none", "font_family": "'Noto Serif TC', 'Noto Sans TC', serif", "editorial": False,
    },
    "夜間戰情室高對比風": {
        "app_bg": "#0B0F19", "card_bg": "#131A2A", "chip_bg": "#1A2338", "border": "#28354F",
        "text": "#F1F5F9", "muted": "#94A3B8", "accent": "#FBBF24", "tag_bg": "#1E293B",
        "tag_fg": "#38BDF8", "spec_title": "#38BDF8", "spec_hl": "#FBBF24", "bar_color": "#38BDF8",
        "line_color": "#FBBF24", "grid_color": "#1E293B", "price_new": "#FB7185", "price_old": "#E2E8F0",
        "header_sep": "#38BDF8", "banner_bg": "linear-gradient(90deg, #090D16 0%, #162036 100%)",
        "banner_fg": "#F8FAFC", "radius": "12px", "shadow": "0 8px 24px rgba(0, 0, 0, 0.35)",
        "font_family": "'Noto Sans TC', 'Microsoft JhengHei', sans-serif", "editorial": False,
    },
    "精品雜誌雙欄刊物風": {
        "app_bg": "#FFFDF9", "card_bg": "#FFFFFF", "chip_bg": "#F7F3EC", "border": "#D6CEC2",
        "text": "#2C2A29", "muted": "#6B655E", "accent": "#A27B5C", "tag_bg": "#EFE9E1",
        "tag_fg": "#3F4E4F", "spec_title": "#3F4E4F", "spec_hl": "#A27B5C", "bar_color": "#3F4E4F",
        "line_color": "#A27B5C", "grid_color": "#EAE4DA", "price_new": "#9A3412", "price_old": "#2C2A29",
        "header_sep": "#3F4E4F", "banner_bg": "", "banner_fg": "#2C2A29", "radius": "12px",
        "shadow": "0 2px 12px rgba(63, 78, 79, 0.05)", "font_family": "'Noto Serif TC', 'Noto Sans TC', serif",
        "editorial": True,
    },
}

if "theme_name" not in st.session_state:
    st.session_state["theme_name"] = "建築簡報暖白風（現行）"

T = THEMES[st.session_state["theme_name"]]
IS_DARK_THEME = st.session_state["theme_name"] == "夜間戰情室高對比風"
banner_css = (
    f"background: {T['banner_bg']}; color: {T['banner_fg']}; padding: 12px 18px; "
    f"border-radius: {T['radius']}; margin-bottom: 6px;"
    if T["banner_bg"]
    else f"background: transparent; color: {T['text']}; padding: 0 0 4px 0;"
)

st.markdown(f"""
<style>
    #MainMenu {{ visibility: hidden; }}
    footer {{ visibility: hidden; }}
    [data-testid="stToolbar"] {{ visibility: hidden; height: 0%; position: fixed; pointer-events: none; }}
    [data-testid="stDecoration"] {{ display: none; }}
    [data-testid="stStatusWidget"] {{ visibility: hidden; pointer-events: none; }}
    header[data-testid="stHeader"] {{ background: transparent !important; pointer-events: none !important; }}
    header[data-testid="stHeader"] button {{ pointer-events: auto !important; }}

    .stApp {{ background-color: {T['app_bg']}; color: {T['text']}; font-family: {T['font_family']}; }}
    .block-container {{ padding: 1.8rem 1.8rem 1.8rem 1.8rem !important; max-width: 100% !important; }}
    div[data-testid="stVerticalBlock"] {{ gap: 0.6rem; }}

    .brand-banner {{ {banner_css} }}
    .brand-title {{ font-size: 1.32rem; font-weight: 800; letter-spacing: 0.02em; margin: 0; color: {T['banner_fg'] if T['banner_bg'] else T['text']}; }}
    .brand-sub {{ font-size: 0.7rem; font-weight: 600; color: {T['accent']}; letter-spacing: 0.14em; text-transform: uppercase; margin-top: 1px; }}

    .bento-card {{
        background: {T['card_bg']}; border: 1px solid {T['border']}; border-radius: {T['radius']};
        padding: 24px 28px; box-shadow: {T['shadow']}; height: 100%;
    }}
    .hero-head {{ display: flex; align-items: center; gap: 12px; margin-bottom: 16px; flex-wrap: wrap; }}
    .hero-title {{ font-size: 1.55rem; font-weight: 800; color: {T['text']}; }}
    .hero-tag {{
        background: {T['tag_bg']}; color: {T['tag_fg']}; font-size: 0.86rem; font-weight: 700;
        padding: 5px 12px; border-radius: { '0px' if T['radius']=='0px' else '6px' };
    }}
    .hero-kpi-row {{ display: flex; justify-content: space-between; align-items: flex-end; margin-bottom: 22px; }}
    .hero-big-num {{ font-size: 3.8rem; font-weight: 800; color: {T['text']}; line-height: 1; letter-spacing: -0.02em; }}
    .hero-big-unit {{ font-size: 1.25rem; font-weight: 600; color: {T['muted']}; margin-left: 6px; }}
    .hero-sub-label {{ font-size: 0.92rem; color: {T['muted']}; margin-top: 6px; }}
    .hero-speed-num {{ font-size: 2.6rem; font-weight: 800; color: {T['text']}; line-height: 1; }}
    .hero-speed-unit {{ font-size: 1.05rem; font-weight: 600; color: {T['muted']}; margin-left: 4px; }}

    .mini-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-top: 8px; }}
    .mini-chip {{
        background: {T['chip_bg']}; border: 1px solid {T['border']};
        border-radius: { '0px' if T['radius']=='0px' else '10px' }; padding: 14px 16px;
    }}
    .mini-label {{ font-size: 0.84rem; color: {T['muted']}; margin-bottom: 4px; }}
    .mini-val {{ font-size: 1.22rem; font-weight: 800; color: {T['text']}; }}
    .mini-unit {{ font-size: 0.84rem; font-weight: 500; color: {T['muted']}; margin-left: 3px; }}

    .intel-panel {{
        background: {T['card_bg']}; border: 1px solid {T['border']}; border-radius: {T['radius']};
        padding: 18px 22px; box-shadow: {T['shadow']}; margin-top: 4px;
    }}
    .intel-head {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }}
    .intel-title {{ font-size: 1.12rem; font-weight: 800; color: {T['text']}; }}
    .intel-sub {{ font-size: 0.84rem; color: {T['muted']}; }}
    .intel-badge {{
        background: #EFF6FF; color: #1D4ED8; border: 1px solid #BFDBFE;
        font-size: 0.82rem; font-weight: 800; padding: 4px 12px; border-radius: 999px;
    }}
    .intel-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }}
    .intel-card {{
        background: {T['chip_bg']}; border: 1px solid {T['border']};
        border-radius: { '0px' if T['radius']=='0px' else '12px' }; padding: 14px 16px;
    }}
    .intel-k {{ font-size: 0.82rem; color: {T['muted']}; font-weight: 700; }}
    .intel-v {{ font-size: 1.15rem; font-weight: 800; color: {T['text']}; margin-top: 6px; line-height: 1.3; }}
    .intel-d {{ font-size: 0.80rem; color: {T['muted']}; margin-top: 4px; }}

    .lic-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; margin: 8px 0 12px 0; }}
    .lic-card {{
        background: {T['chip_bg']}; border: 1px solid {T['border']};
        border-radius: { '0px' if T['radius']=='0px' else '10px' }; padding: 11px 14px;
    }}
    .lic-k {{ font-size: 0.76rem; color: {T['muted']}; font-weight: 700; }}
    .lic-v {{ font-size: 0.96rem; font-weight: 800; color: {T['text']}; margin-top: 3px; }}

    .spec-section-title {{
        font-size: 0.98rem; font-weight: 800; color: {T['spec_title']};
        margin: 8px 0 4px 0; display: flex; align-items: center; gap: 6px;
    }}
    .spec-list {{ font-size: 0.86rem; line-height: 1.68; margin: 0 0 8px 0; }}
    .spec-row {{ margin: 1px 0; color: {T['text']}; font-weight: 500; }}
    .spec-row.highlight {{ color: {T['spec_hl']}; font-weight: 700; }}
    .spec-feat-ul {{ margin: 4px 0 8px 18px; padding: 0; font-size: 0.84rem; line-height: 1.6; color: {T['text']}; }}

    .resale-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 6px 0; }}
    .resale-box {{
        background: {T['chip_bg']}; border: 1px solid {T['border']};
        border-radius: { '0px' if T['radius']=='0px' else '8px' }; padding: 8px 6px; text-align: center;
    }}
    .resale-brand {{ font-size: 0.72rem; color: {T['muted']}; font-weight: 700; }}
    .resale-num {{ font-size: 1rem; font-weight: 800; color: {T['spec_hl']}; margin-top: 2px; }}

    .stTabs [data-baseweb="tab-list"] {{ gap: 20px; border-bottom: 1px solid {T['border']}; margin-bottom: 8px; }}
    .stTabs [data-baseweb="tab"] {{ font-size: 0.96rem; font-weight: 700; color: {T['muted']}; padding-bottom: 6px; }}
    .stTabs [aria-selected="true"] {{ color: {T['text']} !important; border-bottom: 2px solid {T['accent']} !important; }}

    .matrix-wrap {{ overflow-x: auto; border: 1px solid {T['border']}; border-radius: { '0px' if T['radius']=='0px' else '10px' }; margin-top: 6px; background: {T['card_bg']}; }}
    table.sales-matrix {{ width: 100%; border-collapse: collapse; font-size: 0.84rem; text-align: center; }}
    table.sales-matrix th {{
        color: {T['text']}; border: 1px solid {T['border']};
        padding: 6px 8px; font-weight: 700; white-space: nowrap;
    }}
    table.sales-matrix td {{
        border: 1px solid {T['border']}; padding: 5px 8px; white-space: nowrap; height: 28px; color: {T['text']};
    }}
    table.sales-matrix td.floor-col {{
        background: {T['chip_bg']}; font-weight: 700; color: {T['text']};
        width: 54px; border-right: 2px solid {T['header_sep']} !important;
    }}
    table.sales-matrix .bldg-sep {{ border-left: 2px solid {T['header_sep']} !important; }}
    .price-2026 {{ color: {T['price_new']} !important; font-weight: 700; }}
    .price-old {{ color: {T['price_old']} !important; font-weight: 600; }}

    .struct-card {{
        background: #FFFFFF; border: 1.5px solid #1E293B; border-radius: 4px;
        overflow: hidden; margin-top: 8px; color: #1E293B;
    }}
    .struct-title {{
        text-align: center; font-size: 1.05rem; font-weight: 800; color: #0F172A;
        padding: 14px 12px; background: #FFFFFF; border-bottom: 1px solid #E2E8F0;
    }}
    table.struct-table {{ width: 100%; border-collapse: collapse; font-size: 0.92rem; text-align: center; }}
    table.struct-table th {{
        background: #F4F6F9; color: #334155; font-weight: 700; padding: 12px 10px;
        border: 1px solid #E2E8F0; line-height: 1.35;
    }}
    table.struct-table td {{
        padding: 12px 10px; border: 1px solid #E2E8F0; color: #0F172A; font-weight: 500;
    }}
    table.struct-table tr.total-row td {{
        background: #F8FAFC; font-weight: 800; color: #0F172A; border-top: 1.5px solid #CBD5E1;
    }}
    .bar-track {{ width: 100%; display: flex; align-items: center; justify-content: flex-start; padding: 0 6px; }}
    .bar-fill {{ height: 14px; background: #1D56E8; border-radius: 2px; min-width: 4px; }}

    .insight-box {{
        background: {T['chip_bg']}; border: 1px solid {T['border']}; border-left: 4px solid {T['accent']};
        border-radius: 8px; padding: 14px 18px; margin-top: 8px;
    }}
    .insight-title {{ font-size: 0.96rem; font-weight: 800; color: {T['spec_title']}; margin-bottom: 6px; }}
    .insight-ul {{ margin: 0 0 0 18px; padding: 0; font-size: 0.88rem; line-height: 1.72; color: {T['text']}; }}

    .news-card {{
        border: 1px solid {T['border']}; border-radius: { '0px' if T['radius']=='0px' else '10px' };
        padding: 12px 16px; margin-bottom: 8px; background: {T['card_bg']};
    }}
    .news-title {{ font-size: 0.98rem; font-weight: 700; color: {T['text']}; text-decoration: none; }}
    .news-title:hover {{ color: {T['accent']}; }}
    .news-meta {{ font-size: 0.76rem; color: {T['muted']}; margin-top: 3px; }}
</style>
""", unsafe_allow_html=True)

GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY", "")
client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

BLDG_PALETTE = ["#F4F5F7"] * 6
ROOM_BG_COLORS = {
    "套房": "#E8E0F2", "1房": "#F2C6C6", "2房": "#F9DEC9",
    "3房": "#DCE8F7", "4房": "#E2F0D9", "5房": "#E5E7EB",
}

_FULL_TO_HALF = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ－",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-",
)


def load_json_cache(path):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_json_cache(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# --- Supabase REST 雙寫與稽核（連線失敗自動退回本機 JSON） ---
def _supabase_headers():
    url = str(st.secrets.get("SUPABASE_URL", "")).rstrip("/")
    key = str(st.secrets.get("SUPABASE_KEY", "")).strip()
    if not url or not key:
        return None, None
    return url, {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates",
    }


def sb_upsert(table, row_dict, on_conflict=None):
    url, headers = _supabase_headers()
    if not url:
        return False
    endpoint = f"{url}/rest/v1/{table}"
    if on_conflict:
        endpoint += f"?on_conflict={on_conflict}"
    try:
        resp = requests.post(endpoint, headers=headers, json=row_dict, timeout=10)
        return resp.status_code in (200, 201, 204)
    except Exception:
        return False


def sb_select(table, order_col=None, limit=None):
    url, headers = _supabase_headers()
    if not url:
        return None
    qs = ["select=*"]
    if order_col:
        qs.append(f"order={order_col}")
    if limit:
        qs.append(f"limit={int(limit)}")
    try:
        resp = requests.get(f"{url}/rest/v1/{table}?{'&'.join(qs)}", headers=headers, timeout=10)
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return None


def write_audit_log(action, case_key="", detail=None, actor="單人作業"):
    entry = {
        "action": action,
        "case_key": case_key,
        "detail_json": detail or {},
        "actor": actor,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    ok = sb_upsert("audit_logs", {k: v for k, v in entry.items() if k != "created_at"})
    logs = load_json_cache("audit_logs_backup.json")
    if not isinstance(logs, list):
        logs = []
    logs.append(entry)
    save_json_cache("audit_logs_backup.json", logs[-200:])
    return ok


def sync_overrides_from_supabase(local_map):
    rows = sb_select("spec_overrides")
    if not rows:
        return local_map
    merged = dict(local_map)
    for r in rows:
        ck = r.get("case_key")
        payload = r.get("payload_json")
        if ck and isinstance(payload, dict):
            merged[ck] = payload
    save_json_cache(SPEC_OVERRIDE_FILE, merged)
    return merged


def sync_licenses_from_supabase(lic_map, manual_meta):
    rows = sb_select("license_bindings")
    if not rows:
        return lic_map, manual_meta
    m_map = dict(lic_map)
    m_meta = dict(manual_meta)
    for r in rows:
        ck = r.get("case_key")
        lic_no = r.get("license_no")
        meta = r.get("meta_json")
        if ck and lic_no:
            m_map[ck] = lic_no
            if isinstance(meta, dict) and meta:
                m_meta[ck] = meta
    save_json_cache(LIC_MAP_FILE, m_map)
    save_json_cache(MANUAL_LIC_META_FILE, m_meta)
    return m_map, m_meta


def _in_gemini_cooldown():
    return time.time() < st.session_state.get("gemini_cooldown_until", 0.0)


def _set_gemini_cooldown(seconds=AUTO_LOOKUP_COOLDOWN_SEC):
    st.session_state["gemini_cooldown_until"] = time.time() + seconds


ALIAS_MAP = load_json_cache(ALIAS_MAP_FILE)


def normalize_case_name(name):
    s = str(name or "").strip().translate(_FULL_TO_HALF)
    s = re.sub(r"\s+", "", s)
    if not s:
        return "未命名"
    if s in ALIAS_MAP:
        return str(ALIAS_MAP[s]).strip()
    norm_alias = {
        str(k).strip().translate(_FULL_TO_HALF).replace(" ", ""): str(v).strip()
        for k, v in ALIAS_MAP.items()
    }
    return norm_alias.get(s, s)


def extract_room_label(layout_series):
    s = layout_series.astype(str).str.extract(r"(\d+房)")[0].fillna("其他")
    return s.replace({"0房": "套房"})


def format_license_no(raw_no):
    s = str(raw_no or "").strip()
    s = re.sub(r"\.0$", "", s)
    if not s or s.lower() == "nan":
        return ""
    m = re.match(r"^(\d{2,3}[^\d]+字)(?!第)(\d+)(?!號)$", s)
    if m:
        return f"{m.group(1)}第{m.group(2)}號"
    return s


def format_site_area_ping(raw_area):
    s = str(raw_area or "").strip()
    if not s or s.lower() == "nan":
        return ""
    if "坪" in s:
        return s
    m = re.search(r"([\d,]+(?:\.\d+)?)", s)
    if not m:
        return s
    val = float(m.group(1).replace(",", ""))
    if "㎡" in s or "平方公尺" in s or val > 1500:
        return f"{val * 0.3025:,.1f}坪"
    return f"{val:,.1f}坪"


def parse_floor_num(f_str):
    s = str(f_str)
    m = re.search(r"(\d+)", s)
    if m:
        return int(m.group(1))
    cn_map = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
    if "層" in s or "樓" in s:
        t = s.replace("層", "").replace("樓", "")
        if t == "十":
            return 10
        if t.startswith("十"):
            return 10 + cn_map.get(t[1:], 0)
        if "十" in t:
            parts = t.split("十")
            return cn_map.get(parts[0], 0) * 10 + cn_map.get(parts[1], 0)
        return cn_map.get(t, 0)
    return 0


def format_floor_plan(above_floors, below_floors="", fallback=""):
    a_str = str(above_floors or "").strip()
    b_str = str(below_floors or "").strip()
    a_num = parse_floor_num(a_str)
    b_num = parse_floor_num(b_str)
    if a_num > 0 and b_num > 0:
        return f"{a_num}F / B{b_num}"
    if a_num > 0:
        return f"{a_num}F"
    if a_str and a_str.lower() != "nan":
        return a_str
    return fallback


def extract_road_label(addr, dist):
    clean_a = str(addr or "").strip().translate(_FULL_TO_HALF)
    m = re.search(r"([^\s市縣區鄉鎮]{2,8}(?:路|街|大道|段))", clean_a)
    dist_short = str(dist).replace("台北市", "").replace("新北市", "")
    return f"{dist_short}-{m.group(1)}" if m else f"{dist_short}-其他門牌"


def extract_road_lane_key(addr, dist):
    clean_a = str(addr or "").strip().translate(_FULL_TO_HALF)
    dist_short = str(dist).replace("台北市", "").replace("新北市", "")
    m = re.search(r"([^\s市縣區鄉鎮]{2,8}(?:路|街|大道|段)(?:\d+巷)?)", clean_a)
    return f"{dist_short}_{m.group(1)}" if m else extract_road_label(addr, dist)


def format_ym(raw_date_str):
    s = re.sub(r"\D", "", str(raw_date_str))
    if len(s) >= 5:
        return f"{int(s[:3]) + 1911}-{s[3:5]}"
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
    return m_alpha.group(1).upper() if m_alpha else "一般"


def natural_sort_key(s):
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r"(\d+)", str(s))]


def create_styled_map(center, zoom, is_dark=False):
    base_tile = "CartoDB dark_matter" if is_dark else "CartoDB positron"
    m = folium.Map(location=center, zoom_start=zoom, tiles=base_tile, scrollWheelZoom=False, control_scale=True)
    folium.TileLayer(
        tiles="https://wmts.nlsc.gov.tw/wmts/EMAP/default/GoogleMapsCompatible/{z}/{y}/{x}",
        attr="內政部國土測繪中心",
        name="國土測繪電子地圖",
        overlay=False,
    ).add_to(m)
    return m


def save_uploaded_media(case_key, slot, uploaded_file):
    if uploaded_file is None:
        return None
    ext = os.path.splitext(uploaded_file.name)[1].lower() or ".png"
    safe_key = re.sub(r"[^\w\-一-鿥]", "_", str(case_key))
    out_path = os.path.join(MEDIA_DIR, f"{safe_key}_{slot}{ext}")
    with open(out_path, "wb") as f:
        f.write(uploaded_file.getbuffer())
    meta = load_json_cache(MEDIA_META_FILE)
    meta.setdefault(case_key, {})[slot] = out_path
    save_json_cache(MEDIA_META_FILE, meta)
    return out_path


def get_unfiltered_case_df(df_raw, deal_mode, norm_case_name, is_area_view, selected_dists, exclude_bad=True, exclude_special=False):
    if df_raw is None or df_raw.empty:
        return pd.DataFrame()
    base = df_raw.copy()
    if "交易類型" in base.columns:
        base = base[base["交易類型"] == deal_mode].copy()
    base["建案名稱"] = base["建案名稱"].apply(normalize_case_name)
    if is_area_view:
        if selected_dists and "行政區" in base.columns:
            base = base[base["行政區"].isin(selected_dists)].copy()
    else:
        base = base[base["建案名稱"] == norm_case_name].copy()
    if exclude_bad and "是否排除" in base.columns:
        base = base[base["是否排除"] != "是"].copy()
    if exclude_special and "備註" in base.columns:
        base = base[~base["備註"].astype(str).str.contains("露|特|裝", na=False)].copy()
    base["交易年月"] = base["交易年月"].astype(str)
    return base


def analyze_period_windows(case_df, anchor_df=None):
    if case_df.empty or "交易年月" not in case_df.columns:
        return []
    src_anchor = anchor_df if (anchor_df is not None and not anchor_df.empty) else case_df
    tmp_cur = case_df.copy()
    tmp_cur["_ym_dt"] = pd.to_datetime(tmp_cur["交易年月"].astype(str) + "-01", errors="coerce")
    tmp_cur = tmp_cur.dropna(subset=["_ym_dt"]).sort_values("_ym_dt")
    if tmp_cur.empty:
        return []
    tmp_anc = src_anchor.copy()
    tmp_anc["_ym_dt"] = pd.to_datetime(tmp_anc["交易年月"].astype(str) + "-01", errors="coerce")
    tmp_anc = tmp_anc.dropna(subset=["_ym_dt"]).sort_values("_ym_dt")
    start_dt = tmp_anc["_ym_dt"].iloc[0] if not tmp_anc.empty else tmp_cur["_ym_dt"].iloc[0]
    latest_dt = tmp_cur["_ym_dt"].iloc[-1]
    roc_start = f"{start_dt.year - 1911}-{start_dt.month:02d}"
    span_months = (latest_dt.year - start_dt.year) * 12 + (latest_dt.month - start_dt.month) + 1
    overall_avg = float(tmp_anc["扣車位單價"].mean()) if ("扣車位單價" in tmp_anc.columns and not tmp_anc.empty) else float(tmp_cur["扣車位單價"].mean())
    rows = []
    for label, m_cnt in [("第 1 個月", 1), ("前 3 個月", 3), ("前半年", 6), ("1 年", 12)]:
        if span_months < m_cnt:
            rows.append({"期間": label, "起算年月": roc_start, "狀態": f"未滿（{span_months} 個月）", "成交筆數": "-", "主力戶型": "-", "平均扣車位坪數": "-", "平均單價(萬/坪)": "-", "小結": "期數未滿，待補齊。"})
            continue
        cutoff = start_dt + pd.DateOffset(months=m_cnt)
        sub = tmp_cur[(tmp_cur["_ym_dt"] >= start_dt) & (tmp_cur["_ym_dt"] < cutoff)]
        if sub.empty:
            rows.append({"期間": label, "起算年月": roc_start, "狀態": "無成交", "成交筆數": 0, "主力戶型": "-", "平均扣車位坪數": "-", "平均單價(萬/坪)": "-", "小結": "該區間無成交。"})
            continue
        rooms = extract_room_label(sub["格局"])
        top_room = rooms.mode().iloc[0] if not rooms.mode().empty else "-"
        net_ping = (sub["建坪"] - sub.get("車位坪", 0)).mean()
        sub_avg = float(sub["扣車位單價"].mean())
        diff_u = sub_avg - overall_avg
        price_tag = "貼近均價" if abs(diff_u) < 0.8 else (f"高均價{diff_u:.1f}萬" if diff_u >= 0.8 else f"低均價{abs(diff_u):.1f}萬")
        rows.append({"期間": label, "起算年月": roc_start, "狀態": "已達成", "成交筆數": int(len(sub)), "主力戶型": top_room, "平均扣車位坪數": f"{net_ping:.1f} 坪", "平均單價(萬/坪)": f"{sub_avg:.1f} 萬", "小結": f"{top_room}領跑，{price_tag}。"})
    return rows


def _sanitize_hex(hex_color, default="1E293B"):
    cleaned = re.sub(r"[^0-9A-Fa-f]", "", str(hex_color or ""))
    return cleaned if len(cleaned) == 6 else default


def _set_cell_bg(cell, hex_color):
    cell.fill.solid()
    cell.fill.fore_color.rgb = RGBColor.from_string(_sanitize_hex(hex_color, "FFFFFF"))


def _style_cell(cell, text, size=10, bold=False, color="1E293B", bg=None, align=None, font_name="Microsoft JhengHei", pad_lr=0.05, pad_tb=0.03, line_spacing=1.22):
    cell.text = ""
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = Inches(max(pad_lr, 0.0))
    cell.margin_right = Inches(max(pad_lr, 0.0))
    cell.margin_top = Inches(max(pad_tb, 0.0))
    cell.margin_bottom = Inches(max(pad_tb, 0.0))
    lines = str(text).split("\n")
    main_color = _sanitize_hex(color, "1E293B")
    for idx, line in enumerate(lines):
        p = cell.text_frame.paragraphs[0] if idx == 0 else cell.text_frame.add_paragraph()
        p.alignment = align if align is not None else PP_ALIGN.CENTER
        p.space_before = Pt(0)
        p.space_after = Pt(0)
        p.line_spacing = line_spacing
        r = p.add_run()
        r.text = line
        r.font.name = font_name
        r.font.size = Pt(max(size if idx == 0 else max(size - 1.0, 7.5), 5.5))
        r.font.bold = bold if idx == 0 else False
        r.font.color.rgb = RGBColor.from_string(main_color if idx == 0 else "475569")
    if bg:
        _set_cell_bg(cell, bg)


def _set_cell_borders(cell, top=None, bottom=None, left=None, right=None):
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("lnL", "lnR", "lnT", "lnB"):
        existing = tcPr.find(f"{{http://schemas.openxmlformats.org/drawingml/2006/main}}{tag}")
        if existing is not None:
            tcPr.remove(existing)

    def _ln(tag, hex_c):
        if hex_c:
            c = _sanitize_hex(hex_c, "CBD5E1")
            xml = f'<a:{tag} xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" w="6350" cap="flat" cmpd="sng"><a:solidFill><a:srgbClr val="{c}"/></a:solidFill></a:{tag}>'
        else:
            xml = f'<a:{tag} xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" w="0"><a:noFill/></a:{tag}>'
        return parse_xml(xml)

    for tag, col in [("lnL", left), ("lnR", right), ("lnT", top), ("lnB", bottom)]:
        tcPr.append(_ln(tag, col))


def _add_rect_bar(slide, left, top, width, height, fill_hex, line_hex=None):
    w = max(int(width), int(Inches(0.02)))
    h = max(int(height), int(Inches(0.02)))
    shape = slide.shapes.add_shape(1, int(left), int(top), w, h)
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor.from_string(_sanitize_hex(fill_hex, "FFFFFF"))
    if line_hex:
        shape.line.color.rgb = RGBColor.from_string(_sanitize_hex(line_hex, "E2E8F0"))
        shape.line.width = Pt(0.75)
    else:
        shape.line.fill.background()
    return shape


def export_3slide_pptx(
    case_name, spec_lines, features_text, perspective_path, map_path, struct_df,
    period_rows, matrix_df, unit_area_row=None, price_range_row=None, total_cnt=0,
    avg_unit=0.0, latest_roc_yr=115, case_df=None, template_path=None,
    bldg_groups=None, bldg_color_map=None, pacing_insights=None,
):
    if not PPTX_AVAILABLE:
        return None
    FONT_CN = "Microsoft JhengHei"
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    def paint_bg(slide, hex_color="FFFFFF"):
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor.from_string(_sanitize_hex(hex_color, "FFFFFF"))

    def add_header(slide, title_text, right_sub="MARKET OVERVIEW"):
        paint_bg(slide, "FFFFFF")
        _add_rect_bar(slide, Inches(0.50), Inches(0.27), Inches(0.06), Inches(0.42), "B89758")
        bar = slide.shapes.add_textbox(Inches(0.68), Inches(0.20), Inches(8.60), Inches(0.54))
        tf = bar.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT
        r = p.add_run()
        r.text = str(title_text or "未命名建案")
        r.font.name = FONT_CN
        r.font.size = Pt(25)
        r.font.bold = True
        r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
        sub = slide.shapes.add_textbox(Inches(9.30), Inches(0.20), Inches(3.53), Inches(0.54))
        stf = sub.text_frame
        stf.vertical_anchor = MSO_ANCHOR.MIDDLE
        stf.margin_left = stf.margin_right = stf.margin_top = stf.margin_bottom = Inches(0)
        sp = stf.paragraphs[0]
        sp.alignment = PP_ALIGN.RIGHT
        sr = sp.add_run()
        sr.text = right_sub
        sr.font.name = FONT_CN
        sr.font.size = Pt(12)
        sr.font.bold = True
        sr.font.color.rgb = RGBColor(0xB8, 0x97, 0x58)
        _add_rect_bar(slide, Inches(0.50), Inches(0.79), Inches(12.33), Inches(0.014), "E2E8F0")

    s1 = prs.slides.add_slide(blank)
    add_header(s1, case_name)
    text_x, text_w = Inches(6.65), Inches(6.18)
    p_hdr = s1.shapes.add_textbox(text_x, Inches(0.95), text_w, Inches(0.36))
    ph_tf = p_hdr.text_frame
    ph_tf.margin_left = ph_tf.margin_right = ph_tf.margin_top = ph_tf.margin_bottom = Inches(0)
    ph_p = ph_tf.paragraphs[0]
    ph_p.alignment = PP_ALIGN.LEFT
    rh_cn = ph_p.add_run()
    rh_cn.text = "基本資料"
    rh_cn.font.name = FONT_CN
    rh_cn.font.size = Pt(14.5)
    rh_cn.font.bold = True
    rh_cn.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)
    rh_en = ph_p.add_run()
    rh_en.text = "      PROJECT SPECS"
    rh_en.font.name = FONT_CN
    rh_en.font.size = Pt(10.0)
    rh_en.font.bold = True
    rh_en.font.color.rgb = RGBColor(0xB8, 0x97, 0x58)

    hl_keys = ("投資興建", "基地面積", "樓層規劃", "棟戶規劃", "坪數規劃", "成交價格", "推案時間")
    safe_specs = list(spec_lines) if spec_lines else ["建照/使照號碼：待補齊"]
    n_specs = len(safe_specs)
    spec_tbl_top, spec_tbl_h = Inches(1.35), Inches(4.40)
    spec_tbl = s1.shapes.add_table(n_specs, 2, text_x, spec_tbl_top, text_w, spec_tbl_h).table
    key_w = Inches(1.12)
    spec_tbl.columns[0].width = key_w
    spec_tbl.columns[1].width = text_w - key_w
    weights = [1.65 if len(l.split("：", 1)[1].strip()) > 34 else (1.25 if len(l.split("：", 1)[1].strip()) > 22 else 1.0) if "：" in l else 1.0 for l in safe_specs]
    w_sum = sum(weights) or 1.0
    for idx_l, line in enumerate(safe_specs):
        k_part, v_part = line.split("：", 1) if "：" in line else (line, "")
        is_hl = any(k_part.startswith(k) for k in hl_keys)
        spec_tbl.rows[idx_l].height = max(int(Inches(0.24)), int(spec_tbl_h * (weights[idx_l] / w_sum)))
        c_k, c_v = spec_tbl.cell(idx_l, 0), spec_tbl.cell(idx_l, 1)
        _style_cell(c_k, k_part.strip(), size=10.8, bold=True, color="0F172A", bg="FFFFFF", align=PP_ALIGN.LEFT, pad_lr=0.0, pad_tb=0.025)
        _style_cell(c_v, v_part.strip(), size=10.8, bold=is_hl, color="B45309" if is_hl else "0F172A", bg="FFFFFF", align=PP_ALIGN.LEFT, pad_lr=0.04, pad_tb=0.025)
        top_b = "1E3A5F" if idx_l == 0 else None
        bot_b = "CBD5E1" if idx_l == n_specs - 1 else "EFECE4"
        _set_cell_borders(c_k, top=top_b, bottom=bot_b)
        _set_cell_borders(c_v, top=top_b, bottom=bot_b)

    spec_bottom = spec_tbl_top + spec_tbl_h
    feat_top, feat_h = Inches(5.92), Inches(1.24)
    feat_bottom = feat_top + feat_h
    feat_box = s1.shapes.add_textbox(text_x, feat_top, text_w, feat_h)
    ftf = feat_box.text_frame
    ftf.word_wrap = True
    ftf.margin_left = ftf.margin_right = ftf.margin_top = ftf.margin_bottom = Inches(0)
    fp = ftf.paragraphs[0]
    fp.space_after = Pt(6)
    rf_cn = fp.add_run()
    rf_cn.text = "個案特色"
    rf_cn.font.name = FONT_CN
    rf_cn.font.size = Pt(14.0)
    rf_cn.font.bold = True
    rf_cn.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)
    rf_en = fp.add_run()
    rf_en.text = "      HIGHLIGHTS"
    rf_en.font.name = FONT_CN
    rf_en.font.size = Pt(10.0)
    rf_en.font.bold = True
    rf_en.font.color.rgb = RGBColor(0xB8, 0x97, 0x58)
    feat_lines = [ln.strip() for ln in (features_text or "").splitlines() if ln.strip()]
    while len(feat_lines) < 2:
        feat_lines.append("待補齊")
    for line in feat_lines[:2]:
        p = ftf.add_paragraph()
        p.line_spacing = 1.38
        p.space_after = Pt(4)
        r = p.add_run()
        r.text = f"•  {line}"
        r.font.name = FONT_CN
        r.font.size = Pt(10.5)
        r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    img_x, img_w = Inches(0.50), Inches(5.80)
    persp_y, persp_h = Inches(0.95), max(spec_bottom - Inches(0.95), Inches(0.60))
    _add_rect_bar(s1, img_x, persp_y, img_w, persp_h, "FFFFFF", line_hex="E2E8F0")
    if perspective_path and os.path.exists(perspective_path):
        try:
            s1.shapes.add_picture(perspective_path, img_x + Inches(0.04), persp_y + Inches(0.04), width=max(int(img_w - Inches(0.08)), int(Inches(0.50))), height=max(int(persp_h - Inches(0.08)), int(Inches(0.50))))
        except Exception:
            pass
    map_y, map_h = feat_top, max(feat_bottom - feat_top, Inches(0.50))
    _add_rect_bar(s1, img_x, map_y, img_w, map_h, "FFFFFF", line_hex="E2E8F0")
    if map_path and os.path.exists(map_path):
        try:
            s1.shapes.add_picture(map_path, img_x + Inches(0.04), map_y + Inches(0.04), width=max(int(img_w - Inches(0.08)), int(Inches(0.50))), height=max(int(map_h - Inches(0.08)), int(Inches(0.40))))
        except Exception:
            pass

    s2 = prs.slides.add_slide(blank)
    add_header(s2, case_name)
    _add_rect_bar(s2, Inches(0.50), Inches(0.92), Inches(12.33), Inches(0.44), "1E3A5F")
    kpi_bar = s2.shapes.add_textbox(Inches(0.68), Inches(0.92), Inches(7.70), Inches(0.44))
    ktf = kpi_bar.text_frame
    ktf.vertical_anchor = MSO_ANCHOR.MIDDLE
    ktf.margin_left = ktf.margin_right = ktf.margin_top = ktf.margin_bottom = Inches(0)
    kr = ktf.paragraphs[0].add_run()
    kr.text = f"{latest_roc_yr}年實價登錄    |    成交戶數：{total_cnt} 戶    |    扣車位成交均價：{avg_unit:.1f} 萬/坪"
    kr.font.name = FONT_CN
    kr.font.size = Pt(12.5)
    kr.font.bold = True
    kr.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    if matrix_df is not None and not matrix_df.empty:
        unit_cols = list(matrix_df.columns)
        n_cols = len(unit_cols) + 1
        has_area = bool(unit_area_row)
        has_range = bool(price_range_row)
        n_rows = 1 + (1 if has_area else 0) + (1 if has_range else 0) + len(matrix_df)
        f_hdr, f_body = (10.5, 10.2) if n_cols <= 12 else (7.4, 7.2)
        tbl_left, tbl_top, tbl_w, tbl_h = Inches(0.35), Inches(1.44), Inches(12.63), Inches(5.72)
        tbl = s2.shapes.add_table(n_rows, n_cols, tbl_left, tbl_top, tbl_w, tbl_h).table
        floor_w = Inches(0.90)
        unit_w = max(int((tbl_w - floor_w) / max(len(unit_cols), 1)), int(Inches(0.28)))
        tbl.columns[0].width = floor_w
        for ci in range(1, n_cols):
            tbl.columns[ci].width = unit_w
        row_h_2 = max(int(Inches(0.20)), int(tbl_h / max(n_rows, 1)))
        for ri in range(n_rows):
            tbl.rows[ri].height = row_h_2
        _style_cell(tbl.cell(0, 0), "樓層＼戶別", size=f_hdr, bold=True, color="0F172A", bg="F4F5F7")
        for ci, u in enumerate(unit_cols, start=1):
            _style_cell(tbl.cell(0, ci), str(u), size=f_hdr, bold=True, color="0F172A", bg="F4F5F7")
        cur_r = 1
        if has_area:
            _style_cell(tbl.cell(cur_r, 0), "平均建坪", size=f_body, bold=True, color="475569", bg="F8FAFC")
            for ci, u in enumerate(unit_cols, start=1):
                _style_cell(tbl.cell(cur_r, ci), str(unit_area_row.get(u, "-")), size=f_body, color="64748B", bg="FFFFFF")
            cur_r += 1
        if has_range:
            _style_cell(tbl.cell(cur_r, 0), "總價區間", size=f_body, bold=True, color="334155", bg="F4F5F7")
            for ci, u in enumerate(unit_cols, start=1):
                _style_cell(tbl.cell(cur_r, ci), str(price_range_row.get(u, "-")), size=max(f_body - 0.6, 5.8), color="475569", bg="FAFBFD")
            cur_r += 1
        for r_idx, (idx_val, row_vals) in enumerate(matrix_df.iterrows()):
            zebra_bg = "FFFFFF" if r_idx % 2 == 0 else "FCFCFD"
            _style_cell(tbl.cell(cur_r, 0), str(idx_val), size=f_body, bold=True, color="1E293B", bg="F8FAFC")
            for ci, v in enumerate(row_vals, start=1):
                raw = "" if pd.isna(v) else str(v)
                is_new = raw.startswith("115*") or raw.startswith("2026*")
                clean_txt = raw.replace("115*", "").replace("2026*", "")
                _style_cell(tbl.cell(cur_r, ci), clean_txt, size=f_body, bold=bool(is_new and clean_txt), color="B91C1C" if is_new else "1E293B", bg=zebra_bg)
            cur_r += 1

    s3 = prs.slides.add_slide(blank)
    add_header(s3, case_name)
    if struct_df is not None and not struct_df.empty:
        n_data_rows = len(struct_df)
        has_total = case_df is not None and not case_df.empty
        tbl_rows = n_data_rows + 1 + (1 if has_total else 0)
        tbl_left, tbl_top, tbl_w = Inches(0.50), Inches(1.28), Inches(12.33)
        row_h = max(int(Inches(0.34)), min(int(Inches(0.62)), int(Inches(3.05) / max(tbl_rows, 1))))
        tbl_s = s3.shapes.add_table(tbl_rows, 7, tbl_left, tbl_top, tbl_w, row_h * tbl_rows).table
        col_widths = [1.55, 2.50, 1.90, 1.90, 1.80, 1.34, 1.34]
        for idx_w, cw in enumerate(col_widths):
            tbl_s.columns[idx_w].width = Inches(cw)
        for ri in range(tbl_rows):
            tbl_s.rows[ri].height = row_h
        headers = ["戶型分類", "佔比進度條", "平均單價\n(不含車位)", "平均總價\n(含車位)", "平均坪數\n(扣車位)", "成交筆數", "成交佔比"]
        for c_i, h_txt in enumerate(headers):
            _style_cell(tbl_s.cell(0, c_i), h_txt, size=10.5, bold=True, color="334155", bg="F8FAFC")
        for r_i, (_, r) in enumerate(struct_df.iterrows(), start=1):
            vals = [str(r["房型"]), "", f"{r['平均單價']:.1f} 萬/坪", f"{r['平均總價']:,.0f} 萬", f"{r['平均純建坪']:.1f} 坪", f"{int(r['成交戶數'])} 筆", f"{float(r['佔比(%)']):.1f}%"]
            for ci, txt in enumerate(vals):
                _style_cell(tbl_s.cell(r_i, ci), txt, size=11.0, bold=ci in (0, 2, 6), color="0F172A", bg="FFFFFF")
    if period_rows:
        box = s3.shapes.add_textbox(Inches(0.50), Inches(4.75), Inches(12.33), Inches(2.20))
        tf = box.text_frame
        tf.word_wrap = True
        for i, pr in enumerate(period_rows[:4]):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            r = p.add_run()
            r.text = f"{pr.get('期間','')}：{pr.get('平均單價(萬/坪)','-')}（{pr.get('狀態','-')}｜{pr.get('小結','')}）"
            r.font.name = FONT_CN
            r.font.size = Pt(11)
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def build_unit_type_summary(case_df):
    if case_df.empty or "格局" not in case_df.columns:
        return pd.DataFrame()
    tmp = case_df.copy()
    tmp["房型"] = extract_room_label(tmp["格局"])
    tmp["純建坪"] = tmp["建坪"] - tmp.get("車位坪", 0)
    total_cnt = len(tmp)
    grp = tmp.groupby("房型", as_index=False).agg(成交戶數=("門牌", "count"), 平均純建坪=("純建坪", "mean"), 平均單價=("扣車位單價", "mean"), 平均總價=("總價(萬)", "mean"))
    grp["_sort"] = grp["房型"].apply(lambda x: 0 if x == "套房" else (int(re.search(r"(\d+)", x).group(1)) if re.search(r"(\d+)", x) else 99))
    grp = grp.sort_values("_sort").drop(columns=["_sort"])
    grp["佔比(%)"] = (grp["成交戶數"] / total_cnt * 100).round(1)
    grp["平均純建坪"] = grp["平均純建坪"].round(1)
    grp["平均單價"] = grp["平均單價"].round(1)
    grp["平均總價"] = grp["平均總價"].round(0)
    return grp[["房型", "成交戶數", "佔比(%)", "平均純建坪", "平均單價", "平均總價"]]


def render_unit_structure_html(case_df, unit_summary_df):
    if case_df.empty or unit_summary_df.empty:
        return ""
    total_cnt = len(case_df)
    all_avg_u = case_df["扣車位單價"].mean()
    all_avg_t = case_df["總價(萬)"].mean()
    all_net_a = (case_df["建坪"] - case_df.get("車位坪", 0)).mean()
    max_pct = max(float(unit_summary_df["佔比(%)"].max()), 1.0)
    rows_html = []
    for _, r in unit_summary_df.iterrows():
        rm = str(r["房型"])
        bg = ROOM_BG_COLORS.get(rm, "#EAECEF")
        pct = float(r["佔比(%)"])
        bar_w = min(max(pct / max_pct * 78.0, 4.0), 92.0)
        rows_html.append(f'<tr><td style="background:{bg};font-weight:800;width:13%;">{rm}</td><td style="width:20%;"><div class="bar-track"><div class="bar-fill" style="width:{bar_w:.1f}%;"></div></div></td><td style="width:15%;">{r["平均單價"]:.1f} 萬/坪</td><td style="width:15%;">{r["平均總價"]:,.0f} 萬</td><td style="width:15%;">{r["平均純建坪"]:.1f} 坪</td><td style="width:11%;">{int(r["成交戶數"])} 筆</td><td style="width:11%;color:#475569;font-weight:700;">{pct:.1f}%</td></tr>')
    rows_html.append(f'<tr class="total-row"><td colspan="2">全案合計 / 總平均</td><td>{all_avg_u:.1f} 萬/坪</td><td>{all_avg_t:,.0f} 萬</td><td>{all_net_a:.1f} 坪</td><td>{total_cnt} 筆</td><td>100.0%</td></tr>')
    return '<div class="struct-card"><div class="struct-title">戶型成交結構與均價總覽</div><table class="struct-table"><thead><tr><th>戶型分類</th><th>佔比進度條</th><th>平均單價<br>(不含車位)</th><th>平均總價<br>(含車位)</th><th>平均坪數<br>(扣車位)</th><th>成交筆數</th><th>成交佔比</th></tr></thead><tbody>' + "".join(rows_html) + "</tbody></table></div>"


def analyze_sales_pacing(case_df, unit_summary_df):
    if case_df.empty or len(case_df) < 3:
        return []
    tmp = case_df.copy()
    tmp["房型"] = extract_room_label(tmp["格局"])
    tmp["純建坪"] = tmp["建坪"] - tmp.get("車位坪", 0)
    tmp["樓層數"] = tmp["樓層"].apply(parse_floor_num)
    tmp = tmp.sort_values("交易年月", ascending=True)
    insights = []
    if not unit_summary_df.empty:
        top_row = unit_summary_df.sort_values("成交戶數", ascending=False).iloc[0]
        insights.append(f"<b>主力去化戶型</b>：以 <b>{top_row['房型']}</b> 為主力，佔全案成交 <b>{top_row['佔比(%)']:.1f}%</b>。")
    return insights


def calc_floor_premium(case_df):
    if case_df.empty:
        return None
    tmp = case_df.copy()
    tmp["樓層數"] = tmp["樓層"].apply(parse_floor_num)
    tmp = tmp[(tmp["樓層數"] > 0) & (tmp["扣車位單價"] > 0)]
    if len(tmp) < 4 or tmp["樓層數"].nunique() < 2:
        return None
    xs = tmp["樓層數"].astype(float).tolist()
    ys = tmp["扣車位單價"].astype(float).tolist()
    x_mean, y_mean = sum(xs) / len(xs), sum(ys) / len(ys)
    denom = sum((x - x_mean) ** 2 for x in xs)
    slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys)) / denom if denom > 0 else 0.0
    q25, q75 = tmp["樓層數"].quantile([0.25, 0.75]).tolist()
    low_avg = tmp[tmp["樓層數"] <= q25]["扣車位單價"].mean()
    high_avg = tmp[tmp["樓層數"] >= q75]["扣車位單價"].mean()
    spread_pct = ((high_avg / low_avg - 1) * 100) if (pd.notna(low_avg) and low_avg > 0) else 0.0
    return {"slope": round(slope, 2), "low_avg": round(low_avg, 2), "high_avg": round(high_avg, 2), "spread_pct": round(spread_pct, 1), "low_floor": int(q25), "high_floor": int(q75)}


def calc_market_reading(df_mode_all, case_df, norm_case_name, district, latest_ym):
    if df_mode_all.empty or case_df.empty:
        return {}
    proj_stats = df_mode_all.groupby("建案名稱", as_index=False).agg(行政區=("行政區", "first"), 均價=("扣車位單價", "mean"))
    case_avg = float(case_df["扣車位單價"].mean())
    dist_stats = proj_stats[proj_stats["行政區"] == district].sort_values("均價", ascending=False).reset_index(drop=True)
    rank_str, dist_diff_str = "-", "-"
    if not dist_stats.empty:
        hit = dist_stats[dist_stats["建案名稱"] == norm_case_name]
        if not hit.empty:
            rank_str = f"第 {int(hit.index[0]) + 1} / {len(dist_stats)}"
        dist_avg = float(dist_stats["均價"].mean())
        if dist_avg > 0:
            diff_pct = (case_avg / dist_avg - 1) * 100
            dist_diff_str = f"{'高於' if diff_pct >= 0 else '低於'}區域均價 {abs(diff_pct):.1f}%"
    return {"dist_diff": dist_diff_str, "rank": rank_str, "seg": "同區案群比對", "freshness": f"更新至 {latest_ym.replace('-', '/')}", "count_note": f"{len(case_df)} 筆成交紀錄可供比較"}


def calc_absorption_and_supply(case_df, backup_spec, rc, avg_monthly_sales):
    out = {}
    if backup_spec and backup_spec.get("棟戶規劃"):
        m = re.search(r"(\d+)", str(backup_spec["棟戶規劃"]))
        if m and int(m.group(1)) > 0:
            total_u = int(m.group(1))
            out["total_units"] = total_u
            out["absorption_rate"] = min(round(len(case_df) / total_u * 100, 1), 100.0)
            out["remaining_units"] = max(total_u - len(case_df), 0)
    return out


def save_and_diff_snapshot(combined_df):
    prev = load_json_cache(SNAPSHOT_FILE)
    cur_cases = sorted(combined_df["建案名稱"].dropna().unique().tolist())
    cur = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "total_rows": int(len(combined_df)),
        "presale_rows": int((combined_df["交易類型"] == "預售").sum()),
        "resale_rows": int((combined_df["交易類型"] == "成屋").sum()),
        "case_count": len(cur_cases),
        "cases": cur_cases,
    }
    diff_msg = ""
    if prev and "total_rows" in prev:
        diff_msg = f"較前次同步（{prev.get('updated_at','-')}）：總筆數 {cur['total_rows'] - int(prev.get('total_rows',0)):+d}"
    save_json_cache(SNAPSHOT_FILE, cur)
    return diff_msg


def auto_fill_spec_with_search(case_name, dist):
    if not client:
        return None, "請先在 Streamlit Secrets 設定 GEMINI_API_KEY。"
    prompt = f'請查詢台灣建案「{case_name}」（{dist}）公開規格，只回傳合法 JSON：{{"建照/使照號碼":"","投資興建":"","基地位置":"","使用分區":"","基地面積":"","建築設計":"","營造公司":"","房屋結構":"","樓層規劃":"","棟戶規劃":"","坪數規劃":"","公設比":"","完工日期":"","推案時間":"","個案特色":""}}'
    try:
        res = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt, config=types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())]))
        raw = re.sub(r"^```json\s*|\s*```$", "", res.text.strip(), flags=re.MULTILINE).strip()
        return json.loads(raw), None
    except Exception as e:
        return None, str(e)


def search_resale_listings(case_name, dist):
    if not client:
        return None, "請先在 Streamlit Secrets 設定 GEMINI_API_KEY。"
    prompt = f'請查詢台灣社區「{case_name}」（{dist}）在 591、信義、永慶待售筆數，只回傳合法 JSON：{{"591待售":"","信義待售":"","永慶待售":""}}'
    try:
        res = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt, config=types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())]))
        raw = re.sub(r"^```json\s*|\s*```$", "", res.text.strip(), flags=re.MULTILINE).strip()
        parsed = json.loads(raw)
        parsed["查詢時間"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        return parsed, None
    except Exception as e:
        return None, str(e)


def ensure_case_enriched_for_export(norm_case_key, clean_case_query, district, spec_overrides, resale_cache, force=False):
    if not client or not norm_case_key or _in_gemini_cooldown():
        return spec_overrides, resale_cache, []
    seen = st.session_state.setdefault("auto_enriched_cases", set())
    if not force and norm_case_key in seen:
        return spec_overrides, resale_cache, []
    seen.add(norm_case_key)
    return spec_overrides, resale_cache, []


def _normalize_addr_for_geo(addr):
    s = re.sub(r"\d+\s*[樓Ff層].*$", "", str(addr).strip().translate(_FULL_TO_HALF))
    return re.sub(r"\(.*?\)|（.*?）", "", re.sub(r"之\d+", "", s)).strip()


def _in_taipei_bounds(lat, lon):
    return (24.65 <= lat <= 25.32) and (121.25 <= lon <= 122.05)


def geocode_address(addr, dist, geo_map, fallback_case_name=""):
    norm_case = normalize_case_name(fallback_case_name)
    manual_key = f"MANUAL::{norm_case}".strip()
    if fallback_case_name and manual_key in geo_map:
        lat, lon = geo_map[manual_key]
        if _in_taipei_bounds(lat, lon):
            return [lat, lon]
    key = f"{dist}_{norm_case}_{addr}".strip()
    if key in geo_map:
        lat, lon = geo_map[key]
        if _in_taipei_bounds(lat, lon):
            return [lat, lon]
    return None


def get_price_color(price, q1, q2, q3):
    return "#DC2626" if price >= q3 else ("#D97706" if price >= q2 else ("#2563EB" if price >= q1 else "#16A34A"))


def fetch_presale_backup_176351():
    try:
        resp = requests.get(MOI_176351_ZIP_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
        if resp.status_code != 200 or len(resp.content) < 500:
            return pd.DataFrame(), f"HTTP {resp.status_code}"
        z = zipfile.ZipFile(io.BytesIO(resp.content))
        frames = []
        for name in [n for n in z.namelist() if n.lower().endswith(".csv")]:
            with z.open(name) as f:
                raw = f.read()
            for enc in ("utf-8-sig", "cp950", "big5"):
                try:
                    tmp = pd.read_csv(io.BytesIO(raw), encoding=enc, engine="python", on_bad_lines="skip")
                    if not tmp.empty and len(tmp.columns) >= 2:
                        frames.append(tmp)
                        break
                except Exception:
                    continue
        if not frames:
            return pd.DataFrame(), "無 CSV"
        merged = pd.concat(frames, ignore_index=True)
        merged.to_pickle(PRESALE_BACKUP_CACHE)
        return merged, "OK"
    except Exception as e:
        return pd.DataFrame(), str(e)[:50]


def lookup_176351_spec(backup_df, case_name, dist):
    if backup_df is None or backup_df.empty:
        return {}
    name_cols = [c for c in backup_df.columns if any(k in str(c) for k in ("建案名稱", "案名", "名稱"))]
    if not name_cols:
        return {}
    nc = name_cols[0]
    norm_target = normalize_case_name(case_name)
    hits = backup_df[backup_df[nc].astype(str).apply(normalize_case_name) == norm_target]
    if hits.empty:
        return {}
    row = hits.iloc[0]
    return {"棟戶規劃": str(row.get("戶數", "")).strip()}


def _normalize_license_row(rec):
    usage_lic = format_license_no(rec.get("usage_license_number") or rec.get("使照號碼") or "")
    build_lic = format_license_no(rec.get("license_number") or rec.get("執照號碼") or rec.get("建照號碼") or "")
    lic_no = usage_lic or build_lic
    if not lic_no:
        return None
    above_f = rec.get("number_of_stories") or rec.get("地上層數") or ""
    below_f = rec.get("地下層數") or ""
    return {
        "license_number": lic_no,
        "lic_type": "使照" if usage_lic else "建照",
        "issue_date": rec.get("completion_date") or rec.get("date_licensing") or "",
        "proprietor": rec.get("proprietor") or rec.get("起造人") or "",
        "architect": rec.get("architect") or rec.get("建築師") or "",
        "contractor": rec.get("contractor") or rec.get("營造公司") or "",
        "structure": rec.get("structure") or rec.get("構造種類") or "",
        "land_use_zoning": rec.get("land_use_zoning") or rec.get("使用分區") or "",
        "site_area": format_site_area_ping(rec.get("site_area") or rec.get("基地面積") or ""),
        "unit_count": rec.get("unit_count") or rec.get("戶數") or "",
        "building_site": rec.get("building_site") or rec.get("建築地點") or "",
        "completion_date": rec.get("completion_date") or "",
        "number_of_stories": above_f,
        "floor_plan": format_floor_plan(above_f, below_f),
        "height": rec.get("height") or "",
        "floor_area": rec.get("floor_area") or "",
        "coverage_far": rec.get("coverage_far") or "",
        "parking_count": rec.get("parking_count") or "",
    }


def fetch_ntpc_licenses(existing_df=None, focus_districts=None):
    rows_by_lic = {}
    if existing_df is not None and not existing_df.empty and "license_number" in existing_df.columns:
        for _, r in existing_df.iterrows():
            rows_by_lic[str(r.get("license_number", "")).strip()] = r.to_dict()
    with requests.Session() as s:
        for page in range(3):
            try:
                resp = s.get(f"https://data.ntpc.gov.tw/api/datasets/c1487d7b-fff1-43d3-a2ce-4716eab4d286/json?page={page}&size=2000", timeout=25)
                if resp.status_code == 200 and resp.json():
                    for r in resp.json():
                        norm = _normalize_license_row(r)
                        if norm:
                            rows_by_lic[norm["license_number"]] = norm
                else:
                    break
            except Exception:
                break
    df_lic = pd.DataFrame(list(rows_by_lic.values()))
    if not df_lic.empty:
        df_lic.to_pickle(NTPC_LIC_CACHE)
    return df_lic


def fetch_tpe_licenses(existing_df=None):
    rows_by_lic = {}
    if existing_df is not None and not existing_df.empty and "license_number" in existing_df.columns:
        for _, r in existing_df.iterrows():
            rows_by_lic[str(r.get("license_number", "")).strip()] = r.to_dict()
    for _lbl, url in TPE_LIC_URLS:
        try:
            resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=45)
            if resp.status_code == 200 and len(resp.content) > 500:
                root = ET.fromstring(resp.content)
                for item in root.iter():
                    if item.tag.endswith(("row", "Row", "Data", "data", "執照")):
                        rec = {child.tag.split("}")[-1].strip(): (child.text or "").strip() for child in item}
                        norm = _normalize_license_row(rec)
                        if norm:
                            rows_by_lic[norm["license_number"]] = norm
        except Exception:
            continue
    df_tpe = pd.DataFrame(list(rows_by_lic.values()))
    if not df_tpe.empty:
        df_tpe.to_pickle(TPE_LIC_CACHE)
    return df_tpe


def match_license(case_name, district, addr, target_floor, lic_df, lic_map, manual_meta=None):
    norm_case = normalize_case_name(case_name)
    saved_no = lic_map.get(norm_case) or lic_map.get(case_name)
    if lic_df is not None and not lic_df.empty and saved_no:
        exact = lic_df[lic_df["license_number"].astype(str) == str(saved_no)]
        if len(exact) > 0:
            return exact.iloc[0].to_dict(), exact, "locked"
    if manual_meta and norm_case in manual_meta:
        m_rec = dict(manual_meta[norm_case])
        if m_rec.get("license_number"):
            return m_rec, pd.DataFrame([m_rec]), "manual_locked"
    return None, pd.DataFrame(), "no_data"


@st.cache_data(ttl=600)
def fetch_real_estate_news(query, max_items=15):
    url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    try:
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        root = ET.fromstring(resp.content)
        return [
            {
                "title": item.findtext("title", ""),
                "link": item.findtext("link", ""),
                "pub_date": item.findtext("pubDate", "")[:16],
                "source": item.findtext("source", "新聞來源"),
            }
            for item in root.findall("./channel/item")[:max_items]
        ]
    except Exception:
        return []


def build_spec_from_moi(case_df, district, first_ym, latest_ym):
    if case_df.empty:
        return {}, 0
    addr_sample = case_df["門牌"].dropna().astype(str).mode()
    base_loc = addr_sample.iloc[0] if len(addr_sample) > 0 else district
    net_areas = case_df["建坪"] - case_df.get("車位坪", 0)
    net_areas = net_areas[net_areas > 0]
    area_plan = f"{net_areas.min():.1f} – {net_areas.max():.1f} 坪" if len(net_areas) > 0 else "-"
    max_total_floor = int(case_df["樓層"].apply(parse_floor_num).max())
    return {
        "基地位置": base_loc,
        "行政區": district,
        "推案時間": f"{first_ym} ～ {latest_ym}",
        "樓層規劃": f"{max_total_floor}F" if max_total_floor > 0 else "依實登最高樓",
        "棟戶規劃": f"實登已揭露 {len(case_df)} 戶",
        "坪數規劃": area_plan,
        "實測公設比": "實登反推待確認",
    }, max_total_floor


def run_data_audit(case_df, backup_spec, matched_lic, max_tf):
    issues = []
    audit_df = case_df.copy()
    if audit_df.empty:
        return audit_df, issues
    park_mismatch = ((audit_df["車位價(萬)"] > 0) & (audit_df["車位坪"] <= 0)) | ((audit_df["車位價(萬)"] <= 0) & (audit_df["車位坪"] > 0))
    if int(park_mismatch.sum()) > 0:
        issues.append(f"車位價／坪數不匹配：{int(park_mismatch.sum())} 筆")
    return audit_df, issues


def build_styled_excel(case_name, pivot_src, units, bldg_groups, bldg_color_map, max_f, case_df, audit_issues=None, unit_summary_df=None):
    wb = Workbook()
    ws = wb.active
    ws.title = "銷控表"
    ws.cell(row=1, column=1, value=f"{case_name}｜樓層戶別銷控矩陣")
    ws2 = wb.create_sheet("交易明細")
    cols = list(case_df.columns)
    for c_idx, c_name in enumerate(cols, start=1):
        ws2.cell(row=1, column=c_idx, value=c_name)
    for r_idx, row_vals in enumerate(case_df.itertuples(index=False), start=2):
        for c_idx, v in enumerate(row_vals, start=1):
            ws2.cell(row=r_idx, column=c_idx, value=v)

    ws3 = wb.create_sheet("稽核與來源紀錄")
    audit_rows = [
        ("匯出時間", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ("建案／模式", case_name),
        ("有效筆數", len(case_df)),
        ("三向對帳結果", "；".join(audit_issues) if audit_issues else "通過（無異常）"),
        ("資料來源", "內政部實價登錄 + 176351 預售備查 + 雙北建照/使照 + 臺北地政雲/找房+ + 新北愛連網 + 158空間資訊網"),
    ]
    recent_logs = sb_select("audit_logs", order_col="id.desc", limit=5) or load_json_cache("audit_logs_backup.json")
    if isinstance(recent_logs, list):
        for lg in recent_logs[-5:]:
            audit_rows.append(("操作稽核", f"{lg.get('created_at','')}｜{lg.get('action','')}｜{lg.get('case_key','')}"))
    for idx, (k, v) in enumerate(audit_rows, start=1):
        ws3.cell(row=idx, column=1, value=k).font = Font(name="Microsoft JhengHei", size=10, bold=True)
        ws3.cell(row=idx, column=2, value=v).font = Font(name="Microsoft JhengHei", size=10)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def parse_moi_zip(content_bytes):
    z = zipfile.ZipFile(io.BytesIO(content_bytes))
    cleaned_rows = []
    for prefix, city_name in [("a", "台北市"), ("f", "新北市")]:
        for target_file, deal_type in [(f"{prefix}_lvr_land_b.csv", "預售"), (f"{prefix}_lvr_land_a.csv", "成屋")]:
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
                    park_area = float(row.get("車位移轉總面積平方公尺", 0)) * 0.3025
                    net_area = total_area - park_area
                    net_unit = (total_price - park_price) / net_area if net_area > 0 else 0
                    note = str(row.get("備註", "")) if pd.notna(row.get("備註")) else ""
                    floor = str(row.get("移轉層次", ""))
                    is_excluded = "是" if ("解約" in note or floor == "一層") else "否"
                    raw_dong = str(row.get("棟及號", "")).strip() if pd.notna(row.get("棟及號")) else ""
                    dist_full = f"{city_name}{str(row.get('鄉鎮市區', ''))}"
                    addr = str(row.get("土地位置建物門牌", ""))
                    raw_case = str(row.get("建案名稱", row.get("鄉鎮市區", "未命名")))
                    norm_case = normalize_case_name(raw_case) if deal_type == "預售" else (normalize_case_name(raw_case) if raw_case and raw_case.lower() != "nan" else extract_road_label(addr, dist_full))
                    rm_cnt = row.get("建物現況格局-房", 0)
                    hall_cnt = row.get("建物現況格局-廳", 0)
                    layout_str = "套房" if str(rm_cnt).strip() in ("0", "0.0") else f"{rm_cnt}房{hall_cnt}廳"
                    cleaned_rows.append({
                        "交易類型": deal_type, "建案名稱": norm_case, "行政區": dist_full, "交易年月": ym_str,
                        "門牌": addr, "原始棟及號": raw_dong, "戶號": clean_unit_no(raw_dong), "樓層": floor,
                        "總價(萬)": round(total_price, 1), "建坪": round(total_area, 2),
                        "車位價(萬)": round(park_price, 1), "車位坪": round(park_area, 2),
                        "扣車位單價": round(net_unit, 2), "格局": layout_str, "備註": note[:20], "是否排除": is_excluded,
                    })
                except Exception:
                    continue
    return pd.DataFrame(cleaned_rows), 0


def fetch_moi_opendata():
    dfs = []
    with requests.Session() as sess:
        sess.headers.update({"User-Agent": "Mozilla/5.0"})
        for _label, u in MOI_URLS:
            try:
                resp = sess.get(u, timeout=45)
                if resp.status_code == 200 and len(resp.content) > 1000:
                    part, _ = parse_moi_zip(resp.content)
                    if not part.empty:
                        dfs.append(part)
            except Exception:
                continue
    if not dfs:
        return pd.DataFrame()
    combined = pd.concat(dfs, ignore_index=True).drop_duplicates(subset=["交易類型", "建案名稱", "門牌", "樓層", "交易年月", "總價(萬)"])
    save_and_diff_snapshot(combined)
    combined.to_pickle(CACHE_FILE)
    write_audit_log("sync_moi", "雙北全區", {"rows": int(len(combined))})
    return combined


# --- 載入快取與 Supabase 同步 ---
for key, path in [
    ("live_df", CACHE_FILE),
    ("ntpc_lic_df", NTPC_LIC_CACHE),
    ("tpe_lic_df", TPE_LIC_CACHE),
    ("presale_backup_df", PRESALE_BACKUP_CACHE),
]:
    if key not in st.session_state:
        if os.path.exists(path):
            try:
                st.session_state[key] = pd.read_pickle(path)
            except Exception:
                st.session_state[key] = pd.DataFrame()
        else:
            st.session_state[key] = pd.DataFrame()

lic_map = load_json_cache(LIC_MAP_FILE)
manual_lic_meta = load_json_cache(MANUAL_LIC_META_FILE)
spec_overrides = load_json_cache(SPEC_OVERRIDE_FILE)
media_meta = load_json_cache(MEDIA_META_FILE)
current_roc = datetime.now().year - 1911

if "sb_synced_once" not in st.session_state:
    spec_overrides = sync_overrides_from_supabase(spec_overrides)
    lic_map, manual_lic_meta = sync_licenses_from_supabase(lic_map, manual_lic_meta)
    st.session_state["sb_synced_once"] = True

df_raw = st.session_state.get("live_df", pd.DataFrame())
ntpc_lic_df = st.session_state.get("ntpc_lic_df", pd.DataFrame())
tpe_lic_df = st.session_state.get("tpe_lic_df", pd.DataFrame())
presale_backup_df = st.session_state.get("presale_backup_df", pd.DataFrame())

# --- 側邊欄（永遠先定義、避免 df_raw NameError） ---
with st.sidebar:
    if df_raw.empty:
        st.info(f"請展開左側欄點擊「🔄 一鍵同步雙北實登＋建照使照 (114–{current_roc}年)」載入資料。")
    st.markdown("### 🎨 簡報版型切換（5 種）")
    chosen_theme = st.selectbox("選擇視覺風格", list(THEMES.keys()), index=list(THEMES.keys()).index(st.session_state["theme_name"]), label_visibility="collapsed")
    if chosen_theme != st.session_state["theme_name"]:
        st.session_state["theme_name"] = chosen_theme
        st.rerun()

    st.divider()
    st.markdown("### 資料管理")
    sb_ok = bool(_supabase_headers()[0])
    st.caption(f"🗄️ Supabase 狀態：{'已設定 Secrets' if sb_ok else '未設定（使用本機備援）'}")

    if st.button(f"🔄 一鍵同步雙北實登＋建照使照 (114–{current_roc}年)", use_container_width=True):
        with st.spinner("同步雙北實登與建照使照中..."):
            live = fetch_moi_opendata()
            if not live.empty:
                st.session_state["live_df"] = live
                st.success(f"實登更新：共 {len(live)} 筆")
                st.rerun()
            else:
                st.warning("內政部伺服器未回傳有效資料。")

    st.divider()
    auto_enrich_on_output = st.checkbox("輸出／檢視前自動補齊缺漏與待售量", value=True)
    exclude_bad = st.checkbox("排除一樓店面與解約戶", value=True)
    exclude_special = st.checkbox("排除特殊戶（露/特/裝）", value=False)

    st.divider()
    st.markdown("### 官方資料來源")
    src_cols = st.columns(2)
    for idx, (label, url) in enumerate(EXTERNAL_SOURCES[:5]):
        src_cols[idx % 2].link_button(label, url, use_container_width=True)

if df_raw.empty:
    st.info(f"請展開左側欄點擊「🔄 一鍵同步雙北實登＋建照使照 (114–{current_roc}年)」載入資料。")
    st.stop()

if "交易類型" not in df_raw.columns:
    df_raw["交易類型"] = "預售"

h_left, h_mode, h_mid, h_right = st.columns([2.0, 1.0, 2.0, 1.1])
with h_left:
    st.markdown('<div class="brand-banner"><div class="brand-title">甲桂林廣告雙北實登｜業主報告版</div><div class="brand-sub">EXECUTIVE PROPERTY BI DASHBOARD</div></div>', unsafe_allow_html=True)
with h_mode:
    deal_mode = st.radio("資料分流", ["預售", "成屋"], horizontal=True, label_visibility="collapsed", key="deal_mode_radio")

df = df_raw[df_raw["交易類型"] == deal_mode].copy()
df["建案名稱"] = df["建案名稱"].apply(normalize_case_name)
for col in ["總價(萬)", "建坪", "扣車位單價", "車位價(萬)"]:
    if col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")
df["交易年月"] = df["交易年月"].astype(str)

with st.sidebar:
    st.divider()
    st.markdown("### 區域篩選")
    all_dists = sorted(df["行政區"].dropna().unique().tolist())
    selected_dists = st.multiselect("行政區（雙北）", all_dists, placeholder="全部雙北行政區")
    if selected_dists:
        df = df[df["行政區"].isin(selected_dists)]

with h_mid:
    all_projects = [f"📊 【{deal_mode}全區總覽 / 競品PK】"] + sorted(df["建案名稱"].dropna().unique().tolist())
    selected_case = st.selectbox("選擇建案或區域", all_projects, label_visibility="collapsed")
with h_right:
    dist_badge = "、".join(selected_dists) if selected_dists else "台北市 / 新北市"
    st.markdown(f'<div style="text-align:right; padding-top:4px;"><span class="hero-tag">{deal_mode}｜{dist_badge}</span></div>', unsafe_allow_html=True)

is_area_view = selected_case == f"📊 【{deal_mode}全區總覽 / 競品PK】"
clean_case_query = re.sub(r"^📊\s*【.*?】\s*", "", str(selected_case)).strip()
norm_selected_case = normalize_case_name(clean_case_query)
case_all = df.copy() if is_area_view else df[df["建案名稱"] == norm_selected_case].copy()
case_df = case_all.copy()
if exclude_bad and "是否排除" in case_df.columns:
    case_df = case_df[case_df["是否排除"] != "是"]
if exclude_special and "備註" in case_df.columns:
    case_df = case_df[~case_df["備註"].astype(str).str.contains("露|特|裝", na=False)]

n_filtered = len(case_df)
avg_unit = case_df["扣車位單價"].mean() if n_filtered > 0 else 0
avg_total = case_df["總價(萬)"].mean() if n_filtered > 0 else 0
valid_yms = sorted([y for y in case_df["交易年月"].dropna().unique() if "-" in y])
first_ym = valid_yms[0] if valid_yms else "-"
latest_ym = valid_yms[-1] if valid_yms else "-"
months_span = calc_months_span(case_df["交易年月"]) if n_filtered > 0 else 1
avg_monthly_sales = n_filtered / months_span if n_filtered > 0 else 0
district = "雙北全區" if is_area_view else (case_all["行政區"].iloc[0] if len(case_all) > 0 else "")

unit_summary_df = build_unit_type_summary(case_df)
pacing_insights = analyze_sales_pacing(case_df, unit_summary_df)
period_rows = analyze_period_windows(case_df)
spec, max_tf = build_spec_from_moi(case_df, district, first_ym, latest_ym) if not is_area_view else ({}, 0)
backup_spec = lookup_176351_spec(presale_backup_df, norm_selected_case, district) if not is_area_view else {}
is_tpe = "台北" in district or "臺北" in district
matched_lic, cand_df, match_status = match_license(norm_selected_case, district, spec.get("基地位置", ""), max_tf, tpe_lic_df if is_tpe else ntpc_lic_df, lic_map, manual_meta=manual_lic_meta) if not is_area_view else (None, pd.DataFrame(), "area")
audit_df, audit_issues = run_data_audit(case_df, backup_spec, matched_lic, max_tf)
ov = spec_overrides.get(norm_selected_case, {})

tab1, tab_matrix, tab2, tab3 = st.tabs(["戰情總覽", "銷控表與銷售分析", "交易明細", "地產新聞"])

with tab1:
    st.metric("平均成交單價（扣車位）", f"{avg_unit:.1f} 萬/坪", f"累計 {n_filtered} 筆")
    st.metric("平均月去化速度", f"{avg_monthly_sales:.1f} 戶/月", f"平均總價 {avg_total:,.0f} 萬")

    if not is_area_view:
        with st.expander("🏛️ 鎖定建照／使照並寫入 Supabase", expanded=False):
            with st.form(key=f"manual_lic_{norm_selected_case}"):
                in_lic_no = st.text_input("建照／使照字號", value=lic_map.get(norm_selected_case, ""))
                in_lic_type = st.selectbox("類別", ["建照", "使照"])
                in_prop = st.text_input("起造人／建設公司", value=manual_lic_meta.get(norm_selected_case, {}).get("proprietor", ""))
                if st.form_submit_button("💾 鎖定並同步 Supabase", use_container_width=True):
                    clean_no = format_license_no(in_lic_no)
                    if clean_no:
                        lic_map[norm_selected_case] = clean_no
                        manual_lic_meta[norm_selected_case] = {"license_number": clean_no, "lic_type": in_lic_type, "proprietor": in_prop.strip()}
                        save_json_cache(LIC_MAP_FILE, lic_map)
                        save_json_cache(MANUAL_LIC_META_FILE, manual_lic_meta)
                        sb_upsert("license_bindings", {"case_key": norm_selected_case, "license_no": clean_no, "lic_type": in_lic_type, "meta_json": manual_lic_meta[norm_selected_case], "updated_by": "單人作業"}, on_conflict="case_key")
                        write_audit_log("lock_license", norm_selected_case, {"license_no": clean_no})
                        st.success(f"已鎖定 {clean_no}！")
                        st.rerun()

        with st.expander("✏️ 覆寫建案基本資料並寫入 Supabase", expanded=False):
            with st.form(key=f"spec_ov_{norm_selected_case}"):
                e_feat = st.text_area("個案特色", value=ov.get("個案特色", ""))
                if st.form_submit_button("💾 儲存覆寫並同步 Supabase", use_container_width=True):
                    spec_overrides[norm_selected_case] = {"個案特色": e_feat}
                    save_json_cache(SPEC_OVERRIDE_FILE, spec_overrides)
                    sb_upsert("spec_overrides", {"case_key": norm_selected_case, "payload_json": spec_overrides[norm_selected_case], "updated_by": "單人作業"}, on_conflict="case_key")
                    write_audit_log("save_spec_override", norm_selected_case, {"fields": ["個案特色"]})
                    st.success("已儲存覆寫！")
                    st.rerun()

        xlsx_bytes = build_styled_excel(selected_case, pd.DataFrame(), [], [], {}, 1, audit_df, audit_issues=audit_issues, unit_summary_df=unit_summary_df)
        if st.download_button("📥 下載 Excel（含稽核與來源紀錄）", data=xlsx_bytes, file_name=f"{selected_case}_報表.xlsx", use_container_width=True):
            write_audit_log("export_xlsx", selected_case, {"rows": n_filtered})

        if PPTX_AVAILABLE:
            pptx_bytes = export_3slide_pptx(selected_case, [f"推案時間：{first_ym} ～ {latest_ym}"], ov.get("個案特色", ""), None, None, unit_summary_df, period_rows, pd.DataFrame(), total_cnt=n_filtered, avg_unit=avg_unit, case_df=case_df)
            if st.download_button("📊 下載 3 頁版 PPTX", data=pptx_bytes, file_name=f"{selected_case}_業主簡報.pptx", use_container_width=True):
                write_audit_log("export_pptx", selected_case, {"rows": n_filtered})

with tab_matrix:
    st.markdown(render_unit_structure_html(case_df, unit_summary_df), unsafe_allow_html=True)

with tab2:
    st.dataframe(audit_df, use_container_width=True, hide_index=True)

with tab3:
    for item in fetch_real_estate_news(f"{dist_label if is_area_view else clean_case_query} 房市"):
        st.markdown(f'<div class="news-card"><a class="news-title" href="{item["link"]}" target="_blank">{item["title"]}</a><div class="news-meta">{item["source"]} · {item["pub_date"]}</div></div>', unsafe_allow_html=True)
