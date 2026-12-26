import hashlib
import html
import io
import json
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from dateutil.relativedelta import relativedelta


def round_half_up_1(val) -> float:
    try:
        return float(Decimal(str(float(val))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
    except Exception:
        return 0.0


def ping_bucket_label(net_ping_val) -> str:
    p = round_half_up_1(net_ping_val)
    p_int = int(Decimal(str(p)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if p <= 20:
        return "20坪以下"
    if 21 <= p_int <= 30:
        return "21-30坪"
    if 31 <= p_int <= 40:
        return "31-40坪"
    if 41 <= p_int <= 50:
        return "41-50坪"
    if 51 <= p_int <= 60:
        return "51-60坪"
    if 61 <= p_int <= 70:
        return "61-70坪"
    return "71坪以上"


PING_BUCKETS = [
    "20坪以下", "21-30坪", "31-40坪", "41-50坪",
    "51-60坪", "61-70坪", "71坪以上",
]

try:
    from zoneinfo import ZoneInfo
    TW_TZ = ZoneInfo("Asia/Taipei")
except Exception:
    TW_TZ = timezone(timedelta(hours=8))


def now_tw() -> datetime:
    return datetime.now(TW_TZ)


def fmt_tw_from_ts(ts: float, fmt: str = "%Y-%m-%d %H:%M") -> str:
    return datetime.fromtimestamp(ts, tz=TW_TZ).strftime(fmt)


import folium
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st
import streamlit.components.v1 as st_components
from google import genai
from google.genai import types
from openpyxl import Workbook

from geo_engine import (
    extract_building_floors,
    in_taipei_bounds as _geo_in_taipei_bounds,
    resolve_case_location,
)
from case_enricher import enrich_case_basic_info, persist_enriched_spec_to_supabase
from map3d_component import build_maplibre_3d_html
from sales_board import render_sales_board_tab
from openpyxl.formatting.rule import DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from streamlit_folium import st_folium

try:
    from PIL import Image as PILImage
    PIL_AVAILABLE = True
except ModuleNotFoundError:
    PILImage = None
    PIL_AVAILABLE = False

try:
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.oxml import parse_xml
    from pptx.util import Inches, Pt

    PPTX_AVAILABLE = True
except ModuleNotFoundError:
    Presentation = CategoryChartData = RGBColor = MSO_ANCHOR = PP_ALIGN = parse_xml = Inches = Pt = None
    XL_CHART_TYPE = XL_LABEL_POSITION = XL_LEGEND_POSITION = None
    PPTX_AVAILABLE = False

# --- 網頁設定 ---
st.set_page_config(
    page_title="甲桂林報告用｜雙北實登",
    page_icon="🏛️",
    layout="wide",
    initial_sidebar_state="expanded",
)

CACHE_FILE = "moi_dual_taipei_cache.pkl"
SB_META_FILE = "sb_sync_meta.json"
NTPC_LIC_CACHE = "ntpc_licenses_cache.pkl"
TPE_LIC_CACHE = "tpe_licenses_cache.pkl"
PRESALE_BACKUP_CACHE = "presale_backup_cache.pkl"
LIC_MAP_FILE = "license_map.json"
MANUAL_LIC_META_FILE = "manual_license_meta.json"
GEO_CACHE_FILE = "geo_cache.json"
SPEC_OVERRIDE_FILE = "case_spec_overrides.json"
ALIAS_MAP_FILE = "case_alias_map.json"
SNAPSHOT_FILE = "sync_snapshot.json"
MEDIA_META_FILE = "case_media_meta.json"
DEDUP_AUDIT_CSV = "sync_dedup_audit.csv"
PREV_BATCHES_FILE = "synced_prev_batches.json"
MOI_OPENDATA_PAGE_URL = "https://plvr.land.moi.gov.tw/Opendata"
MEDIA_DIR = "case_media"
os.makedirs(MEDIA_DIR, exist_ok=True)

# --- 總體與房市指標（已拆分為 12 項，每項獨立一頁） ---
MACRO_CACHE_FILE = "app_macro_cache.json"
MACRO_PAGES = [
    "CPI（消費者物價指數）",
    "CCI（消費者信心指數）",
    "營造工程物價指數",
    "家戶人口變化",
    "戶量變化",
    "CPI 房租指數",
    "五大行庫房貸利率",
    "貸款負擔率",
    "M1B/M2 貨幣供給",
    "核發建照／使照宅數",
    "房貸違約率",
    "購屋負擔率",
]
MACRO_META = {
    "CPI（消費者物價指數）": ("行政院主計總處", "中性偏緊（利空槓桿／利多抗通膨）", "CPI 年增走高會提高央行維持緊縮的機率、壓抑貸款買盤；但長期通膨也強化抗通膨資產敘事。"),
    "CCI（消費者信心指數）": ("中央大學台灣經濟發展研究中心", "視走勢而定", "中央大學每月公布，反映購屋與耐久財信心；回升有利看屋與成交，下滑則決策拉長。"),
    "營造工程物價指數": ("行政院主計總處", "利多已購客／利空建商毛利", "建材與工資居高會墊高新案造價地板，對銷售端是「跌價空間有限」的理由，對建商則是成本控管壓力。"),
    "家戶人口變化": ("內政部戶政司", "結構觀察", "觀察總戶數與人口結構變化，與戶量分開看能更準確判斷區域剛性需求。"),
    "戶量變化": ("內政部戶政司", "利多小宅／中性大坪數", "每戶人口數下滑代表家戶拆分與小家庭增加，支撐 1～2 房去化；換屋大坪數更依賴地段稀缺。"),
    "CPI 房租指數": ("行政院主計總處", "偏多", "官方正式名稱為 CPI 房租類指數；租金走高強化「租不如買」體感，對首購與收租型產品具下檔支撐。"),
    "五大行庫房貸利率": ("中央銀行", "偏空／資金成本壓力", "直接影響首購與換屋族月付能力與審核緊度，利率上行時對高總價與蛋白區去化較不利。"),
    "貸款負擔率": ("內政部不動產資訊平台", "偏空／購買力上限", "衡量房貸支出占家戶可支配所得比例，攀升代表追價空間受限。"),
    "M1B/M2 貨幣供給": ("中央銀行", "流動性觀察", "資金動能指標；M1B 年增高於 M2（黃金交叉）常伴隨股市與資產題材熱度。"),
    "核發建照／使照宅數": ("內政部／各縣市建管", "供給節奏觀察", "建照代表未來 2～4 年潛在供給，使照代表完工交屋量；兩者同看可評估餘屋與競品壓力。"),
    "房貸違約率": ("銀行局／聯徵中心", "基本面體質", "違約率維持低檔代表自住客還款能力尚穩；若上升則需留意法拍與信用緊縮風險。"),
    "購屋負擔率": ("內政部不動產資訊平台", "偏空／議價阻力", "反映房價所得比與利率綜合壓力，居高不下會拉長成交談判期。"),
}
MACRO_DEFAULT_SERIES = {
    "CPI（消費者物價指數）": [
        {"期間": "2026-06", "數值": 1.95, "單位": "年增%"},
        {"期間": "2026-07", "數值": 1.82, "單位": "年增%"},
        {"期間": "2026-08", "數值": 2.01, "單位": "年增%"},
        {"期間": "2026-09", "數值": 2.18, "單位": "年增%"},
        {"期間": "2026-10", "數值": 2.35, "單位": "年增%"},
        {"期間": "2026-11", "數值": 2.53, "單位": "年增%"},
    ],
    "CCI（消費者信心指數）": [
        {"期間": "2026-05", "數值": 62.08, "單位": "點"},
        {"期間": "2026-06", "數值": 65.05, "單位": "點"},
        {"期間": "2026-07", "數值": 64.10, "單位": "點"},
        {"期間": "2026-08", "數值": 65.01, "單位": "點"},
        {"期間": "2026-09", "數值": 68.77, "單位": "點"},
    ],
    "營造工程物價指數": [
        {"期間": "2026-06", "數值": 110.2, "單位": "指數"},
        {"期間": "2026-07", "數值": 110.5, "單位": "指數"},
        {"期間": "2026-08", "數值": 110.8, "單位": "指數"},
        {"期間": "2026-09", "數值": 111.1, "單位": "指數"},
        {"期間": "2026-10", "數值": 111.4, "單位": "指數"},
        {"期間": "2026-11", "數值": 111.6, "單位": "指數"},
    ],
    "家戶人口變化": [
        {"期間": "114Q1", "數值": 925.0, "單位": "萬戶"},
        {"期間": "114Q2", "數值": 929.5, "單位": "萬戶"},
        {"期間": "114Q3", "數值": 933.2, "單位": "萬戶"},
        {"期間": "114Q4", "數值": 937.8, "單位": "萬戶"},
        {"期間": "115Q1", "數值": 941.0, "單位": "萬戶"},
        {"期間": "115Q2", "數值": 945.4, "單位": "萬戶"},
    ],
    "戶量變化": [
        {"期間": "114Q1", "數值": 2.51, "單位": "人/戶"},
        {"期間": "114Q2", "數值": 2.50, "單位": "人/戶"},
        {"期間": "114Q3", "數值": 2.49, "單位": "人/戶"},
        {"期間": "114Q4", "數值": 2.48, "單位": "人/戶"},
        {"期間": "115Q1", "數值": 2.47, "單位": "人/戶"},
        {"期間": "115Q2", "數值": 2.46, "單位": "人/戶"},
    ],
    "CPI 房租指數": [
        {"期間": "2026-06", "數值": 108.4, "單位": "指數"},
        {"期間": "2026-07", "數值": 108.9, "單位": "指數"},
        {"期間": "2026-08", "數值": 109.3, "單位": "指數"},
        {"期間": "2026-09", "數值": 109.7, "單位": "指數"},
        {"期間": "2026-10", "數值": 110.0, "單位": "指數"},
        {"期間": "2026-11", "數值": 110.3, "單位": "指數"},
    ],
    "五大行庫房貸利率": [
        {"期間": "2026-06", "數值": 2.31, "單位": "利率%"},
        {"期間": "2026-07", "數值": 2.31, "單位": "利率%"},
        {"期間": "2026-08", "數值": 2.31, "單位": "利率%"},
        {"期間": "2026-09", "數值": 2.315, "單位": "利率%"},
        {"期間": "2026-10", "數值": 2.312, "單位": "利率%"},
    ],
    "貸款負擔率": [
        {"期間": "114Q4", "數值": 44.2, "單位": "%"},
        {"期間": "115Q1", "數值": 44.8, "單位": "%"},
        {"期間": "115Q2", "數值": 45.1, "單位": "%"},
    ],
    "M1B/M2 貨幣供給": [
        {"期間": "2026-06", "數值": 4.2, "單位": "年增%"},
        {"期間": "2026-07", "數值": 4.5, "單位": "年增%"},
        {"期間": "2026-08", "數值": 4.8, "單位": "年增%"},
        {"期間": "2026-09", "數值": 5.1, "單位": "年增%"},
    ],
    "核發建照／使照宅數": [
        {"期間": "114Q4", "數值": 3.2, "單位": "萬宅"},
        {"期間": "115Q1", "數值": 2.9, "單位": "萬宅"},
        {"期間": "115Q2", "數值": 3.1, "單位": "萬宅"},
    ],
    "房貸違約率": [
        {"期間": "114Q4", "數值": 0.07, "單位": "逾放%"},
        {"期間": "115Q1", "數值": 0.07, "單位": "逾放%"},
        {"期間": "115Q2", "數值": 0.08, "單位": "逾放%"},
    ],
    "購屋負擔率": [
        {"期間": "114Q4", "數值": 43.9, "單位": "%"},
        {"期間": "115Q1", "數值": 44.5, "單位": "%"},
        {"期間": "115Q2", "數值": 44.8, "單位": "%"},
    ],
}
MACRO_QUERIES = {
    "CPI（消費者物價指數）": "台灣 消費者物價指數 CPI 年增率 主計總處",
    "CCI（消費者信心指數）": "台灣 消費者信心指數 CCI 中央大學",
    "營造工程物價指數": "營造工程物價指數 主計總處 建材",
    "家戶人口變化": "台灣 戶數 人口 內政部",
    "戶量變化": "台灣 每戶人口數 戶量 內政部",
    "CPI 房租指數": "CPI 房租指數 租金 主計總處",
    "五大行庫房貸利率": "五大銀行 房貸利率 央行",
    "貸款負擔率": "貸款負擔率 內政部 房貸",
    "M1B/M2 貨幣供給": "M1B M2 貨幣供給 央行",
    "核發建照／使照宅數": "核發建照 使照 宅數 內政部",
    "房貸違約率": "房貸 逾放比 違約率 銀行",
    "購屋負擔率": "購屋負擔率 房價所得比 內政部",
}

AUTO_LOOKUP_COOLDOWN_SEC = 600
MOI_176351_ZIP_URL = "https://plvr.land.moi.gov.tw/opendata/lvr_buildcasecsv.zip"

NTPC_GEOVIEWER_URL = (
    "https://building-apply.publicwork.ntpc.gov.tw/geoViewer/geoViewAction.do?infopage=1&pas=I30"
)
NTPC_USE_LICENSE_CSV = (
    "https://data.ntpc.gov.tw/api/datasets/c1487d7b-fff1-43d3-a2ce-4716eab4d286/csv"
)
NTPC_ZONING_CSV = (
    "https://data.ntpc.gov.tw/api/datasets/3aa5fd0e-7595-484c-bd56-e13a1681d1c6/csv"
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
    ("內政部實價查詢網 ↗", "https://lvr.land.moi.gov.tw/"),
    ("158空間資訊網 ↗", "https://www.158.moi.gov.tw/"),
    ("內政部不動產資訊平台", "https://pip.moi.gov.tw/"),
    ("新北建物套繪圖台", NTPC_GEOVIEWER_URL),
    ("臺北市建管處", "https://dba.gov.taipei/"),
]

# 只列已釋出期別（115S4 尚未結季，等 116 年 Q1 上架後再補入）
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

DIST_CENTERS = {
    "台北市中正區": [25.0324, 121.5183],
    "台北市大同區": [25.0631, 121.5133],
    "台北市中山區": [25.0685, 121.5336],
    "台北市松山區": [25.0598, 121.5576],
    "台北市大安區": [25.0268, 121.5435],
    "台北市萬華區": [25.0285, 121.4979],
    "台北市信義區": [25.0306, 121.5716],
    "台北市士林區": [25.0951, 121.5246],
    "台北市北投區": [25.1324, 121.5015],
    "台北市內湖區": [25.0830, 121.5904],
    "台北市南港區": [25.0548, 121.6152],
    "台北市文山區": [24.9896, 121.5705],
    "新北市板橋區": [25.0124, 121.4637],
    "新北市新莊區": [25.0359, 121.4326],
    "新北市中和區": [24.9999, 121.4988],
    "新北市永和區": [25.0079, 121.5162],
    "新北市土城區": [24.9722, 121.4437],
    "新北市樹林區": [24.9908, 121.4206],
    "新北市三重區": [25.0615, 121.4883],
    "新北市蘆洲區": [25.0850, 121.4737],
    "新北市新店區": [24.9675, 121.5417],
    "新北市汐止區": [25.0682, 121.6431],
    "新北市淡水區": [25.1695, 121.4436],
    "新北市林口區": [25.0774, 121.3916],
    "新北市泰山區": [25.0589, 121.4307],
    "新北市五股區": [25.0825, 121.4383],
    "新北市三峽區": [24.9344, 121.3690],
    "新北市鶯歌區": [24.9554, 121.3547],
    "新北市八里區": [25.1456, 121.3982],
}

# --- Supabase REST & Storage 設定 ---
SUPABASE_REST_URL = st.secrets.get(
    "SUPABASE_REST_URL",
    "https://iosspxwozxchvpvjxyug.supabase.co/rest/v1",
).rstrip("/")
SUPABASE_PROJECT_URL = SUPABASE_REST_URL.replace("/rest/v1", "")
SUPABASE_KEY = st.secrets.get(
    "SUPABASE_KEY",
    "sb_publishable_8Hnn_pmeNpXOylbikCJHCQ_JzDmj7U1",
)
SUPABASE_SERVICE_ROLE_KEY = st.secrets.get("SUPABASE_SERVICE_ROLE_KEY", "")
SUPABASE_MEDIA_BUCKET = st.secrets.get("SUPABASE_MEDIA_BUCKET", "case-media")


def _sb_headers(prefer: str = "", content_type: str = "application/json"):
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
    }
    if content_type:
        headers["Content-Type"] = content_type
    if prefer:
        headers["Prefer"] = prefer
    return headers


def _sb_write_headers(prefer: str = "", content_type: str = "application/json"):
    write_key = SUPABASE_SERVICE_ROLE_KEY or SUPABASE_KEY
    headers = {
        "apikey": write_key,
        "Authorization": f"Bearer {write_key}",
    }
    if content_type:
        headers["Content-Type"] = content_type
    if prefer:
        headers["Prefer"] = prefer
    return headers


def sb_fetch_kv_map(table: str, key_col: str, val_col: str, is_json: bool = True) -> dict:
    if not SUPABASE_REST_URL or not SUPABASE_KEY:
        return {}
    try:
        resp = requests.get(
            f"{SUPABASE_REST_URL}/{table}",
            params={"select": f"{key_col},{val_col}"},
            headers=_sb_headers(),
            timeout=12,
        )
        if resp.status_code != 200:
            return {}
        out = {}
        for row in resp.json():
            k = row.get(key_col)
            if k:
                out[str(k)] = row.get(val_col, {} if is_json else "")
        return out
    except Exception:
        return {}


def sb_upsert_rows(table: str, rows: list, on_conflict: str) -> bool:
    if not SUPABASE_REST_URL or not (SUPABASE_SERVICE_ROLE_KEY or SUPABASE_KEY) or not rows:
        return False
    try:
        resp = requests.post(
            f"{SUPABASE_REST_URL}/{table}",
            params={"on_conflict": on_conflict},
            headers=_sb_write_headers("resolution=merge-duplicates,return=minimal"),
            json=rows,
            timeout=15,
        )
        return resp.status_code in (200, 201, 204)
    except Exception:
        return False


def sb_insert_row(table: str, row: dict) -> bool:
    if not SUPABASE_REST_URL or not (SUPABASE_SERVICE_ROLE_KEY or SUPABASE_KEY) or not row:
        return False
    try:
        resp = requests.post(
            f"{SUPABASE_REST_URL}/{table}",
            headers=_sb_write_headers("return=minimal"),
            json=row,
            timeout=15,
        )
        return resp.status_code in (200, 201, 204)
    except Exception:
        return False


# --- 3D 自主賞屋前台（viewer）設定 ---
DEFAULT_VIEWER_URL = "https://real-estate-ai-dashboard-theta.vercel.app"
VIEWER_BASE_URL = str(
    st.secrets.get("VIEWER_BASE_URL", os.environ.get("VIEWER_BASE_URL", DEFAULT_VIEWER_URL))
    or DEFAULT_VIEWER_URL
).rstrip("/")


def viewer_url_for_case(case_key: str) -> str:
    """回傳 3D 看屋前台的個案網址；未設定 VIEWER_BASE_URL 時回傳空字串。"""
    if not VIEWER_BASE_URL or not str(case_key).strip():
        return ""
    return f"{VIEWER_BASE_URL}/view/{urllib.parse.quote(str(case_key).strip())}"


def publish_case_to_viewer(
    case_key: str,
    display_name: str,
    case_df: pd.DataFrame,
    model_url: str = "",
    latitude=None,
    longitude=None,
) -> tuple:
    """把單一建案的棟別／戶別資料發布到 Supabase 的 project_models 與 project_units_3d。

    回傳 (ok: bool, message: str)。
    寫入一律使用 service_role key（若未設定則退回 publishable key，
    此時必須在 Supabase 為這兩張表開放寫入權限）。
    """
    write_key = SUPABASE_SERVICE_ROLE_KEY or SUPABASE_KEY
    if not SUPABASE_REST_URL or not write_key:
        return False, "尚未設定 Supabase 連線金鑰"
    if case_df is None or case_df.empty:
        return False, "此建案沒有可發布的戶別資料"

    rows, seen, max_floor = [], set(), 0
    for _, r in case_df.iterrows():
        unit_no = str(r.get("戶號") or "").strip()
        if not unit_no or unit_no.lower() == "nan":
            continue
        floor_no = parse_floor_num(r.get("樓層"))
        if not floor_no:
            continue
        building = get_building_group(unit_no) or "A"
        dedup_key = (building, int(floor_no), unit_no)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        net_ping = float(r.get("建坪") or 0) - float(r.get("車位坪") or 0)
        trade_ym = str(r.get("交易年月") or "").strip()
        rows.append({
            "case_key": case_key,
            "building": building,
            "floor": int(floor_no),
            "unit_no": unit_no,
            "unit_type": str(r.get("格局") or "").strip() or None,
            "area_ping": round(net_ping, 2) if net_ping > 0 else None,
            "total_price": float(r.get("總價(萬)") or 0) or None,
            "unit_price": float(r.get("扣車位單價") or 0) or None,
            # 實價登錄揭露代表已成交；預售未售戶可於 Supabase 手動改為 available
            "status": "sold" if trade_ym else "available",
            "object_name": f"{building}_{int(floor_no)}_{unit_no}",
        })
        max_floor = max(max_floor, int(floor_no))

    if not rows:
        return False, "沒有可辨識的戶號／樓層，請先確認此案資料"

    project_row = {
        "case_key": case_key,
        "display_name": display_name or case_key,
        "building_model_url": model_url or None,
        "latitude": latitude,
        "longitude": longitude,
        "max_floor": max_floor,
        "is_published": True,
    }

    try:
        resp = requests.post(
            f"{SUPABASE_REST_URL}/project_models",
            params={"on_conflict": "case_key"},
            headers=_sb_write_headers("resolution=merge-duplicates,return=minimal"),
            json=[project_row],
            timeout=20,
        )
        if resp.status_code not in (200, 201, 204):
            return False, f"寫入 project_models 失敗（HTTP {resp.status_code}）：{resp.text[:160]}"
    except Exception as exc:
        return False, f"寫入 project_models 失敗：{exc}"

    written = 0
    for start in range(0, len(rows), 300):
        chunk = rows[start:start + 300]
        try:
            resp = requests.post(
                f"{SUPABASE_REST_URL}/project_units_3d",
                params={"on_conflict": "case_key,building,floor,unit_no"},
                headers=_sb_write_headers("resolution=merge-duplicates,return=minimal"),
                json=chunk,
                timeout=30,
            )
        except Exception as exc:
            return False, f"寫入 project_units_3d 失敗：{exc}"
        if resp.status_code not in (200, 201, 204):
            hint = ""
            if resp.status_code in (401, 403):
                hint = "（請確認已設定 SUPABASE_SERVICE_ROLE_KEY，或已在 Supabase 建立寫入政策）"
            return False, f"寫入 project_units_3d 失敗（HTTP {resp.status_code}）：{resp.text[:160]}{hint}"
        written += len(chunk)

    return True, f"已發布「{display_name or case_key}」共 {written} 戶（最高 {max_floor}F）到 3D 看屋"


def trigger_supabase_dedup():
    """呼叫 Supabase RPC dedup_lvr_transactions() 清理重複 dedup_key。"""
    write_key = SUPABASE_SERVICE_ROLE_KEY or SUPABASE_KEY
    if not SUPABASE_REST_URL or not write_key:
        return None
    try:
        resp = requests.post(
            f"{SUPABASE_REST_URL}/rpc/dedup_lvr_transactions",
            headers=_sb_write_headers(),
            timeout=30,
        )
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return None


def sb_upload_media_bytes(case_key: str, slot: str, data_bytes: bytes, ext: str, mime: str):
    if not SUPABASE_PROJECT_URL or not (SUPABASE_SERVICE_ROLE_KEY or SUPABASE_KEY) or not data_bytes:
        return None
    safe_key = re.sub(r"[^\w\-]", "_", str(case_key).strip())
    if not safe_key.strip("_"):
        safe_key = f"case_{abs(hash(case_key)) % 10**8}"
    object_path = f"{safe_key}/{slot}{ext}"
    upload_url = f"{SUPABASE_PROJECT_URL}/storage/v1/object/{SUPABASE_MEDIA_BUCKET}/{object_path}"
    headers = _sb_write_headers(content_type=mime or "image/png")
    headers["x-upsert"] = "true"
    try:
        resp = requests.post(upload_url, headers=headers, data=data_bytes, timeout=25)
        if resp.status_code in (200, 201):
            return f"{SUPABASE_PROJECT_URL}/storage/v1/object/public/{SUPABASE_MEDIA_BUCKET}/{object_path}?t={int(time.time())}"
        return None
    except Exception:
        return None


def _ensure_local_media_file(url_or_path, case_key, slot):
    if not url_or_path:
        return None
    s = str(url_or_path).strip()
    if os.path.exists(s):
        return s
    if s.startswith("http"):
        safe_key = re.sub(r"[^\w\-一-鿥]", "_", str(case_key))
        ext = ".png"
        m = re.search(r"\.(png|jpg|jpeg|webp)", s.split("?")[0], flags=re.I)
        if m:
            ext = f".{m.group(1).lower()}"
        local_path = os.path.join(MEDIA_DIR, f"{safe_key}_{slot}_cloud{ext}")
        if os.path.exists(local_path) and os.path.getsize(local_path) > 0:
            return local_path
        try:
            r = requests.get(s, timeout=15)
            if r.status_code == 200 and len(r.content) > 200:
                with open(local_path, "wb") as f:
                    f.write(r.content)
                return local_path
        except Exception:
            return None
    return None


_FULL_TO_HALF = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ－",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-",
)


@st.cache_data(ttl=600)
def load_supabase_projects_map() -> dict:
    if not SUPABASE_REST_URL or not SUPABASE_KEY:
        return {}
    out = {}
    page_size = 1000
    offset = 0
    max_pages = 20
    try:
        for _ in range(max_pages):
            headers = _sb_headers()
            headers["Range-Unit"] = "items"
            headers["Range"] = f"{offset}-{offset + page_size - 1}"
            resp = requests.get(
                f"{SUPABASE_REST_URL}/projects",
                params={"select": "*", "order": "case_key.asc"},
                headers=headers,
                timeout=15,
            )
            if resp.status_code not in (200, 206):
                break
            rows = resp.json() or []
            if not rows:
                break
            for row in rows:
                ck = str(row.get("case_key") or row.get("name") or "").strip().translate(_FULL_TO_HALF)
                ck = re.sub(r"\s+", "", ck)
                if ck:
                    out[ck] = row
            if len(rows) < page_size:
                break
            offset += page_size
        return out
    except Exception:
        return out


# --- 總體指標快取與抓取函式 ---
def _macro_load_cache() -> dict:
    if os.path.exists(MACRO_CACHE_FILE):
        try:
            with open(MACRO_CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    cloud_m = sb_fetch_kv_map("macro_indicators_cache", "cache_key", "payload", is_json=True)
    if isinstance(cloud_m, dict) and isinstance(cloud_m.get("main"), dict):
        try:
            with open(MACRO_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(cloud_m["main"], f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        return cloud_m["main"]
    return {}


def _macro_save_cache(payload: dict) -> None:
    try:
        with open(MACRO_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    try:
        sb_upsert_rows(
            "macro_indicators_cache",
            [{"cache_key": "main", "payload": payload}],
            "cache_key",
        )
    except Exception:
        pass


@st.cache_data(ttl=300)
def load_cloud_geo_cache() -> dict:
    """從 Supabase case_geo_cache 載入全團隊共用的精準經緯度與地籍外框快取，並與本機快取合併。"""
    merged = {}
    if os.path.exists(GEO_CACHE_FILE):
        try:
            with open(GEO_CACHE_FILE, "r", encoding="utf-8") as f:
                raw_local = json.load(f)
            if isinstance(raw_local, dict):
                merged.update(raw_local)
        except Exception:
            pass
    if not SUPABASE_REST_URL or not SUPABASE_KEY:
        return merged
    try:
        offset, page_size = 0, 1000
        for _ in range(10):
            h = _sb_headers()
            h["Range-Unit"] = "items"
            h["Range"] = f"{offset}-{offset + page_size - 1}"
            r = requests.get(
                f"{SUPABASE_REST_URL}/case_geo_cache",
                params={"select": "case_key,district,lat,lon,bbox,source,query_text,is_manual"},
                headers=h,
                timeout=12,
            )
            if r.status_code not in (200, 206):
                break
            rows = r.json() or []
            if not rows:
                break
            for row in rows:
                ck = str(row.get("case_key") or "").strip()
                if ck and row.get("lat") is not None and row.get("lon") is not None:
                    merged[ck] = {
                        "lat": float(row["lat"]),
                        "lon": float(row["lon"]),
                        "bbox": row.get("bbox"),
                        "source": row.get("source") or "cache",
                        "query_text": row.get("query_text") or "",
                        "is_manual": bool(row.get("is_manual", False)),
                        "district": row.get("district") or "",
                    }
            if len(rows) < page_size:
                break
            offset += page_size
    except Exception:
        pass
    return merged


def save_cloud_geo_record(case_key: str, rec: dict) -> bool:
    """將單筆精準座標（含 176351 地號 bbox）同時寫入本機 geo_cache.json 與 Supabase case_geo_cache。"""
    if not case_key or not isinstance(rec, dict):
        return False
    local_map = load_json_cache(GEO_CACHE_FILE)
    if not isinstance(local_map, dict):
        local_map = {}
    local_map[case_key] = rec
    save_json_cache(GEO_CACHE_FILE, local_map)
    ok = sb_upsert_rows(
        "case_geo_cache",
        [{
            "case_key": case_key,
            "district": str(rec.get("district") or ""),
            "lat": float(rec["lat"]),
            "lon": float(rec["lon"]),
            "bbox": rec.get("bbox"),
            "source": str(rec.get("source") or "unknown"),
            "query_text": str(rec.get("query_text") or ""),
            "is_manual": bool(rec.get("is_manual", False)),
        }],
        "case_key",
    )
    try:
        load_cloud_geo_cache.clear()
    except Exception:
        pass
    return ok


def sync_licenses_df_to_supabase(df_lic: pd.DataFrame, city_code: str) -> tuple:
    """將新北／台北建照與使照快取同步寫入 Supabase licenses_cache（每批 300 筆）。"""
    if df_lic is None or df_lic.empty:
        return False, 0, "無資料"
    if not SUPABASE_REST_URL or not (SUPABASE_SERVICE_ROLE_KEY or SUPABASE_KEY):
        return False, 0, "未設定 Supabase 金鑰"
    rows = []
    for _, r in df_lic.head(3000).iterrows():
        payload = {}
        for c in df_lic.columns:
            v = r.get(c)
            if pd.notna(v) and str(v).strip() not in ("", "nan", "None"):
                payload[str(c)] = str(v).strip()
        lic_no = payload.get("執照號碼") or payload.get("建照號碼") or payload.get("使照號碼") or payload.get("license_no") or ""
        lic_type = payload.get("執照類型") or ("使照" if "使" in lic_no else ("建照" if "建" in lic_no else "mixed"))
        raw_key = f"{city_code}|{lic_type}|{lic_no}|{payload.get('行政區', '')}|{payload.get('起造人', '')}"
        lic_key = f"{city_code}_{hashlib.md5(raw_key.encode('utf-8')).hexdigest()[:16]}"
        rows.append({
            "lic_key": lic_key,
            "city": city_code,
            "lic_type": str(lic_type)[:20],
            "license_no": str(lic_no)[:80],
            "payload": payload,
        })
    written = 0
    for i in range(0, len(rows), 300):
        if sb_upsert_rows("licenses_cache", rows[i : i + 300], "lic_key"):
            written += len(rows[i : i + 300])
    return written > 0, written, f"已同步 {written} 筆 {city_code} 建/使照至 Supabase"


@st.cache_data(ttl=600)
def load_supabase_licenses_df(city_code: str) -> pd.DataFrame:
    if not SUPABASE_REST_URL or not SUPABASE_KEY:
        return pd.DataFrame()
    out_rows = []
    try:
        offset, page_size = 0, 1000
        for _ in range(5):
            h = _sb_headers()
            h["Range-Unit"] = "items"
            h["Range"] = f"{offset}-{offset + page_size - 1}"
            r = requests.get(
                f"{SUPABASE_REST_URL}/licenses_cache",
                params={"select": "payload", "city": f"eq.{city_code}"},
                headers=h,
                timeout=12,
            )
            if r.status_code not in (200, 206):
                break
            chunk = r.json() or []
            if not chunk:
                break
            for item in chunk:
                if isinstance(item.get("payload"), dict):
                    out_rows.append(item["payload"])
            if len(chunk) < page_size:
                break
            offset += page_size
    except Exception:
        pass
    return pd.DataFrame(out_rows) if out_rows else pd.DataFrame()


@st.cache_data(ttl=1800)
def _macro_fetch_rss(query: str, limit: int = 8) -> list:
    url = (
        f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}"
        "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    )
    try:
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=12)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        rows = []
        for item in root.findall("./channel/item")[:limit]:
            title = html.unescape((item.findtext("title") or "").strip())
            link = (item.findtext("link") or "").strip()
            pub = (item.findtext("pubDate") or "")[:16]
            src = html.unescape((item.findtext("source") or "Google 新聞").strip())
            if title and link.startswith("http"):
                rows.append({"title": title, "link": link, "pub": pub, "source": src})
        return rows
    except Exception:
        return []


def _macro_extract_value(page_name: str, headlines: list):
    joined = " | ".join(h["title"] for h in headlines)
    patterns = {
        "CPI（消費者物價指數）": r"(?:CPI|年增)[^\d]{0,8}(\d+\.\d+)\s*%",
        "CCI（消費者信心指數）": r"(?:CCI|總指數)[^\d]{0,8}(\d+\.\d+)\s*點?",
        "家戶人口／戶量變化": r"(?:戶量|每戶)[^\d]{0,8}(\d+\.\d+)\s*人",
        "租金／租房指數": r"(?:租金|房租)[^\d]{0,8}(\d+\.\d+)\s*%?",
        "房貸利率／貸款負擔率": r"(?:利率|負擔率)[^\d]{0,8}(\d+\.\d+)\s*%",
    }
    pat = patterns.get(page_name)
    if not pat:
        return None
    m = re.search(pat, joined, flags=re.I)
    if m:
        try:
            return float(m.group(1))
        except Exception:
            return None
    return None


def _macro_refresh_all(cache: dict) -> dict:
    series_map = cache.get("series") or {k: list(v) for k, v in MACRO_DEFAULT_SERIES.items()}
    news_map = cache.get("news") or {}
    status_map = {}
    stamp = now_tw().strftime("%Y-%m-%d %H:%M")

    for page in MACRO_PAGES:
        items = _macro_fetch_rss(MACRO_QUERIES[page], limit=8)
        if items:
            news_map[page] = items
            status_map[page] = True
            val = _macro_extract_value(page, items)
            if val is not None:
                ym = now_tw().strftime("%Y-%m")
                cur = list(series_map.get(page) or MACRO_DEFAULT_SERIES[page])
                unit = MACRO_DEFAULT_SERIES[page][-1]["單位"]
                if cur and cur[-1]["期間"] == ym:
                    cur[-1]["數值"] = val
                else:
                    cur.append({"期間": ym, "數值": val, "單位": unit})
                series_map[page] = cur[-12:]
        else:
            status_map[page] = False

    updated = {"updated_at": stamp, "series": series_map, "news": news_map, "status": status_map}
    _macro_save_cache(updated)
    return updated


def render_macro_tab():
    cache = _macro_load_cache()
    series_map = cache.get("series") or {k: list(v) for k, v in MACRO_DEFAULT_SERIES.items()}

    top_l, top_r = st.columns([3.2, 1.0])
    with top_l:
        st.markdown("#### 📊 總體與房市指標（每項獨立一頁）")
        st.caption(f"最近自動更新：{cache.get('updated_at', '尚未更新')}（台灣時間）｜切頁僅讀快取，按更新才抓 RSS")
    with top_r:
        if st.button("🔄 立即自動抓最新資料", key="macro_btn_refresh_all", use_container_width=True):
            _macro_fetch_rss.clear()
            cache = _macro_refresh_all(cache)
            st.session_state["last_macro_status"] = cache.get("status", {})
            st.rerun()

    selected_page = st.radio("選擇單一指標頁", MACRO_PAGES, horizontal=True, key="macro_single_page_radio")
    rows = series_map.get(selected_page) or MACRO_DEFAULT_SERIES.get(selected_page) or []
    df_m = pd.DataFrame(rows)
    src_name, stance, impact = MACRO_META.get(selected_page, ("官方公開資料", "中性", ""))

    latest = df_m["數值"].iloc[-1] if not df_m.empty else "-"
    prev = df_m["數值"].iloc[-2] if len(df_m) >= 2 else latest
    unit = df_m["單位"].iloc[-1] if (not df_m.empty and "單位" in df_m.columns) else ""
    delta_txt = (
        f"{float(latest) - float(prev):+g}"
        if isinstance(latest, (int, float)) and isinstance(prev, (int, float))
        else None
    )

    c1, c2, c3, c4 = st.columns([1.1, 0.9, 1.0, 1.6])
    c1.metric("最新數值", f"{latest} {unit}", delta_txt)
    c2.metric("統計期數", f"{len(df_m)} 期")
    c3.metric("最新期間", str(df_m["期間"].iloc[-1]) if not df_m.empty else "-")
    c4.markdown(
        f"<div style='white-space:normal;word-break:break-word;font-size:0.92rem;padding-top:10px;'>"
        f"<b>房市關聯研判：</b>{html.escape(stance)}</div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        f"<div class='insight-box' style='white-space:normal;word-break:break-word;'>"
        f"<div class='insight-title'>💡 指標小結與房市關聯性</div>"
        f"<div><b>資料來源：</b>{html.escape(src_name)}</div>"
        f"<div><b>對地產影響：</b>{html.escape(impact)}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    if not df_m.empty:
        fig_m = px.line(df_m, x="期間", y="數值", markers=True, text="數值", title=f"{selected_page} 走勢")
        fig_m.update_traces(
            line=dict(width=3, color="#1E3A5F"),
            marker=dict(size=8, color="#B89758"),
            textposition="top center",
            texttemplate="%{text}",
        )
        fig_m.update_layout(height=360, margin=dict(l=24, r=24, t=52, b=24))
        st.plotly_chart(fig_m, use_container_width=True, key=f"macro_chart_{selected_page}")

    with st.expander("📋 數值明細與手動補登", expanded=True):
        edited = st.data_editor(
            df_m,
            use_container_width=True,
            hide_index=True,
            num_rows="dynamic",
            column_config={
                "期間": st.column_config.TextColumn("期間", width="small"),
                "數值": st.column_config.NumberColumn("數值", format="%.3f"),
                "單位": st.column_config.TextColumn("單位", width="small"),
            },
            key=f"macro_editor_{selected_page}",
        )
        if st.button("💾 儲存此頁數值", key=f"macro_save_{selected_page}"):
            series_map[selected_page] = edited.to_dict("records")
            cache["series"] = series_map
            cache["updated_at"] = now_tw().strftime("%Y-%m-%d %H:%M")
            _macro_save_cache(cache)
            st.success("已儲存！")
            st.rerun()

    st.markdown("##### 📰 自動抓取的最新相關動態")
    news_items = cache.get("news", {}).get(selected_page) or []
    if news_items:
        for n in news_items:
            st.markdown(
                f'<div class="news-card"><a class="news-title" href="{n["link"]}" target="_blank">'
                f'{html.escape(n["title"])}</a><div class="news-meta">{html.escape(n["source"])} · {html.escape(n["pub"])}</div></div>',
                unsafe_allow_html=True,
            )
    else:
        st.caption("尚未抓取此項 RSS 新聞；按右上角「🔄 立即自動抓最新資料」即可更新。")


# --- 2 種簡報版型主題：原版白底極簡 + 精品雜誌刊物風 ---
THEMES = {
    "原版白底極簡": {
        "app_bg": "#FFFFFF",
        "card_bg": "#FFFFFF",
        "chip_bg": "#F8FAFC",
        "border": "#E2E8F0",
        "text": "#0F172A",
        "muted": "#64748B",
        "accent": "#B89758",
        "tag_bg": "#F1F5F9",
        "tag_fg": "#334155",
        "spec_title": "#1E3A5F",
        "spec_hl": "#B45309",
        "bar_color": "#2563EB",
        "line_color": "#E11D48",
        "grid_color": "#F1F5F9",
        "price_new": "#B91C1C",
        "price_old": "#0F172A",
        "header_sep": "#334155",
        "banner_bg": "",
        "banner_fg": "#0F172A",
        "radius": "10px",
        "shadow": "0 1px 4px rgba(15, 23, 42, 0.04)",
        "font_family": "'Noto Sans TC', 'Microsoft JhengHei', sans-serif",
        "boutique": False,
    },
    "精品雜誌刊物風": {
        "app_bg": "#FAF7F2",
        "card_bg": "#FFFFFF",
        "chip_bg": "#F5F0E8",
        "border": "#DDD4C4",
        "text": "#23201E",
        "muted": "#726A60",
        "accent": "#A68452",
        "tag_bg": "#EFE9DF",
        "tag_fg": "#6D5430",
        "spec_title": "#2B3A42",
        "spec_hl": "#9A6B32",
        "bar_color": "#2563EB",
        "line_color": "#E11D48",
        "grid_color": "#EDE6DA",
        "price_new": "#9A3412",
        "price_old": "#23201E",
        "header_sep": "#2B3A42",
        "banner_bg": "linear-gradient(135deg, #23201E 0%, #3A342E 100%)",
        "banner_fg": "#FAF7F2",
        "radius": "12px",
        "shadow": "0 6px 24px rgba(35, 32, 30, 0.06)",
        "font_family": "'Noto Serif TC', 'Noto Sans TC', 'Microsoft JhengHei', serif",
        "boutique": True,
    },
}

if "theme_name" not in st.session_state or st.session_state["theme_name"] not in THEMES:
    st.session_state["theme_name"] = "原版白底極簡"

T = THEMES[st.session_state["theme_name"]]
IS_BOUTIQUE = T.get("boutique", False)
banner_css = (
    f"background: {T['banner_bg']}; color: {T['banner_fg']}; padding: 12px 18px; "
    f"border-radius: {T['radius']}; margin-bottom: 4px; border-bottom: 2px solid {T['accent']};"
    if T["banner_bg"]
    else f"background: transparent; color: {T['text']}; padding: 0 0 4px 0; border-bottom: 2px solid {T['accent']};"
)

st.markdown(f"""
<style>
    .stApp {{ background-color: {T['app_bg']}; color: {T['text']}; font-family: {T['font_family']}; }}
    .block-container {{ padding: 3.6rem 1.8rem 1.8rem 1.8rem !important; max-width: 100% !important; }}
    div[data-testid="stVerticalBlock"] {{ gap: 0.65rem; }}

    .brand-banner {{ {banner_css} }}
    .brand-title {{ font-size: 1.32rem; font-weight: 800; letter-spacing: {'0.06em' if IS_BOUTIQUE else '0.02em'}; margin: 0; color: {T['banner_fg'] if T['banner_bg'] else T['text']}; }}
    .brand-sub {{ font-size: 0.68rem; font-weight: 600; color: {T['accent']}; letter-spacing: 0.16em; text-transform: uppercase; margin-top: 2px; }}

    .bento-card {{
        background: {T['card_bg']}; border: 1px solid {T['border']}; border-radius: {T['radius']};
        padding: {'28px 32px' if IS_BOUTIQUE else '24px 28px'}; box-shadow: {T['shadow']};
        height: 100%; min-height: 368px;
        display: flex; flex-direction: column; justify-content: space-between;
        {'border-top: 3px solid ' + T['accent'] + ';' if IS_BOUTIQUE else ''}
    }}
    .hero-head {{ display: flex; align-items: center; gap: 12px; margin-bottom: 14px; flex-wrap: wrap; }}
    .hero-title {{ font-size: 1.72rem; font-weight: 800; color: {T['text']}; letter-spacing: {'0.03em' if IS_BOUTIQUE else '0'}; }}
    .hero-tag {{
        background: {T['tag_bg']}; color: {T['tag_fg']}; font-size: 0.88rem; font-weight: 700;
        padding: 4px 12px; border-radius: 999px; border: 1px solid {T['border']};
    }}
    .hero-kpi-row {{ display: flex; justify-content: space-between; align-items: flex-end; margin-bottom: 18px; }}
    .hero-big-num {{ font-size: 4.15rem; font-weight: 800; color: {T['text']}; line-height: 1; letter-spacing: -0.02em; }}
    .hero-big-unit {{ font-size: 1.28rem; font-weight: 600; color: {T['muted']}; margin-left: 6px; }}
    .hero-sub-label {{ font-size: 0.98rem; color: {T['muted']}; margin-top: 8px; }}
    .hero-speed-num {{ font-size: 2.75rem; font-weight: 800; color: {T['spec_title']}; line-height: 1; font-variant-numeric: tabular-nums; }}
    .hero-speed-unit {{ font-size: 1.08rem; font-weight: 600; color: {T['muted']}; margin-left: 4px; }}

    .mini-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-top: 6px; }}
    .mini-chip {{
        background: {T['chip_bg']}; border: 1px solid {T['border']};
        border-radius: 10px; padding: 13px 15px; transition: border-color .18s ease, box-shadow .18s ease;
    }}
    .mini-chip:hover {{ border-color: {T['accent']}; box-shadow: 0 3px 10px rgba(15,23,42,0.06); }}
    .mini-label {{ font-size: 0.86rem; color: {T['muted']}; margin-bottom: 4px; }}
    .mini-val {{ font-size: 1.32rem; font-weight: 800; color: {T['text']}; font-variant-numeric: tabular-nums; }}
    .mini-unit {{ font-size: 0.84rem; font-weight: 500; color: {T['muted']}; margin-left: 3px; }}

    /* 精裝排行榜卡片（質感名次徽章 + 等寬對齊數字 + 視覺比例條） */
    .case-row-card {{
        display: flex; align-items: center; justify-content: space-between;
        padding: 13px 18px; border: 1px solid {T['border']}; border-radius: 12px;
        background: {T['card_bg']}; margin-bottom: 8px;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.035);
        transition: transform .16s ease, border-color .16s ease, box-shadow .16s ease;
    }}
    .case-row-card:hover {{
        border-color: {T['accent']};
        box-shadow: 0 6px 18px rgba(15, 23, 42, 0.08);
        transform: translateY(-1px);
    }}
    .case-row-left {{ display: flex; align-items: center; gap: 14px; min-width: 0; flex: 1; }}
    .rank-badge {{
        width: 34px; height: 34px; border-radius: 10px; flex-shrink: 0;
        display: inline-flex; align-items: center; justify-content: center;
        font-size: 0.92rem; font-weight: 900; font-variant-numeric: tabular-nums;
        letter-spacing: -0.02em;
    }}
    .rank-1 {{ background: linear-gradient(135deg, #D4AF37 0%, #9E7B23 100%); color: #FFFFFF; box-shadow: 0 3px 10px rgba(184,151,88,0.38); }}
    .rank-2 {{ background: linear-gradient(135deg, #94A3B8 0%, #64748B 100%); color: #FFFFFF; box-shadow: 0 3px 10px rgba(100,116,139,0.28); }}
    .rank-3 {{ background: linear-gradient(135deg, #C98A5B 0%, #9A5B2C 100%); color: #FFFFFF; box-shadow: 0 3px 10px rgba(154,91,44,0.28); }}
    .rank-n {{ background: {T['chip_bg']}; color: {T['spec_title']}; border: 1px solid {T['border']}; }}
    .case-info-col {{ min-width: 0; flex: 1; }}
    .case-name-line {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
    .case-name-txt {{ font-size: 1.04rem; font-weight: 800; color: {T['text']}; letter-spacing: 0.01em; }}
    .city-pill {{
        background: #EEF2FF; color: #1E3A8A; font-size: 0.72rem; font-weight: 700;
        padding: 2px 9px; border-radius: 999px; border: 1px solid #DBEAFE;
    }}
    .city-pill-tpe {{
        background: #FEF3C7; color: #92400E; font-size: 0.72rem; font-weight: 700;
        padding: 2px 9px; border-radius: 999px; border: 1px solid #FDE68A;
    }}
    .case-dist-line {{ font-size: 0.80rem; color: {T['muted']}; margin-top: 3px; display: flex; align-items: center; gap: 10px; }}
    .case-bar-track {{
        width: 120px; height: 6px; background: #E2E8F0; border-radius: 999px; overflow: hidden; display: inline-block; vertical-align: middle;
    }}
    .case-bar-fill {{
        height: 100%; background: linear-gradient(90deg, #1E3A5F 0%, #B89758 100%); border-radius: 999px;
    }}
    .case-metrics-right {{
        display: flex; align-items: center; gap: 18px; flex-shrink: 0; margin-left: 14px;
        font-variant-numeric: tabular-nums;
    }}
    .case-metric-box {{ text-align: right; min-width: 82px; }}
    .case-metric-lbl {{ font-size: 0.70rem; color: {T['muted']}; font-weight: 600; letter-spacing: 0.04em; }}
    .case-metric-price {{ font-size: 1.12rem; font-weight: 800; color: {T['spec_hl']}; line-height: 1.15; }}
    .case-metric-cnt {{ font-size: 1.12rem; font-weight: 800; color: {T['spec_title']}; line-height: 1.15; }}
    .case-metric-u {{ font-size: 0.74rem; font-weight: 600; color: {T['muted']}; margin-left: 2px; }}
    .hero-big-num {{ font-variant-numeric: tabular-nums; }}

    .spec-section-title {{
        font-size: 0.98rem; font-weight: 800; color: {T['spec_title']};
        margin: 10px 0 5px 0; display: flex; align-items: center; gap: 6px;
        letter-spacing: {'0.04em' if IS_BOUTIQUE else '0'};
        {'border-left: 3px solid ' + T['accent'] + '; padding-left: 8px;' if IS_BOUTIQUE else ''}
    }}
    .spec-list {{ font-size: 0.86rem; line-height: 1.72; margin: 0 0 8px 0; }}
    .spec-row {{ margin: 1px 0; color: {T['text']}; font-weight: 500; }}
    .spec-row.highlight {{ color: {T['spec_hl']}; font-weight: 700; }}
    .spec-feat-ul {{ margin: 4px 0 8px 18px; padding: 0; font-size: 0.84rem; line-height: 1.65; color: {T['text']}; }}

    .stTabs [data-baseweb="tab-list"] {{ gap: 22px; border-bottom: 1px solid {T['border']}; margin-bottom: 8px; }}
    .stTabs [data-baseweb="tab"] {{ font-size: 0.96rem; font-weight: 700; color: {T['muted']}; padding-bottom: 6px; }}
    .stTabs [aria-selected="true"] {{ color: {T['text']} !important; border-bottom: 2px solid {T['accent']} !important; }}

    .matrix-wrap {{ overflow-x: auto; border: 1px solid {T['border']}; border-radius: 10px; margin-top: 6px; background: {T['card_bg']}; }}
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
    .sub-metric-row td {{ background: #F8FAFC !important; font-size: 0.78rem; color: #475569 !important; font-weight: 600; }}
    .price-2026 {{ color: {T['price_new']} !important; font-weight: 700; }}
    .price-old {{ color: {T['price_old']} !important; font-weight: 600; }}

    .struct-card {{
        background: #FFFFFF; border: 1.5px solid {T['header_sep']}; border-radius: 6px;
        overflow: hidden; margin-top: 10px; color: #1E293B;
    }}
    .struct-title {{
        text-align: center; font-size: 1.02rem; font-weight: 800; color: #0F172A;
        padding: 12px 12px; background: {'#FAF7F2' if IS_BOUTIQUE else '#FFFFFF'}; border-bottom: 1px solid {T['border']};
    }}
    table.struct-table {{ width: 100%; border-collapse: collapse; font-size: 0.90rem; text-align: center; }}
    table.struct-table th {{
        background: {T['chip_bg']}; color: #334155; font-weight: 700; padding: 11px 10px;
        border: 1px solid #E2E8F0; line-height: 1.35;
    }}
    table.struct-table td {{
        padding: 11px 10px; border: 1px solid #E2E8F0; color: #0F172A; font-weight: 500;
    }}
    table.struct-table tr.total-row td {{
        background: {T['chip_bg']}; font-weight: 800; color: #0F172A; border-top: 1.5px solid #CBD5E1;
    }}
    .bar-track {{ width: 100%; display: flex; align-items: center; justify-content: flex-start; padding: 0 6px; }}
    .bar-fill {{ height: 14px; background: #1E3A5F; border-radius: 2px; min-width: 4px; }}

    .insight-box {{
        background: {T['chip_bg']}; border: 1px solid {T['border']}; border-left: 4px solid {T['accent']};
        border-radius: 8px; padding: 14px 18px; margin-top: 10px;
    }}
    .insight-title {{ font-size: 0.95rem; font-weight: 800; color: {T['spec_title']}; margin-bottom: 6px; }}
    .insight-ul {{ margin: 0 0 0 18px; padding: 0; font-size: 0.88rem; line-height: 1.72; color: {T['text']}; }}

    .news-card {{
        border: 1px solid {T['border']}; border-radius: 10px;
        padding: 12px 16px; margin-bottom: 8px; background: {T['card_bg']};
        {'border-left: 3px solid ' + T['accent'] + ';' if IS_BOUTIQUE else ''}
    }}
    .news-title {{ font-size: 0.96rem; font-weight: 700; color: {T['text']}; text-decoration: none; }}
    .news-title:hover {{ color: {T['accent']}; }}
    .news-meta {{ font-size: 0.76rem; color: {T['muted']}; margin-top: 3px; }}
</style>
""", unsafe_allow_html=True)

GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY", "")
client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

BLDG_PALETTE = ["#F4F5F7", "#F4F5F7", "#F4F5F7", "#F4F5F7", "#F4F5F7", "#F4F5F7"]

ROOM_BG_COLORS = {
    "套房": "#E8E0F2",
    "事務所": "#E2E8F0",
    "1房": "#F2C6C6",
    "2房": "#F9DEC9",
    "3房": "#DCE8F7",
    "4房": "#E2F0D9",
    "5房": "#E5E7EB",
}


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


def load_json_with_supabase(path, table, key_col, val_col, is_json=True):
    local_data = load_json_cache(path)
    remote_data = sb_fetch_kv_map(table, key_col, val_col, is_json=is_json)
    if remote_data:
        merged = dict(local_data)
        merged.update(remote_data)
        save_json_cache(path, merged)
        return merged
    return local_data


def save_json_with_supabase(path, data, table, key_col, val_col):
    save_json_cache(path, data)
    if not isinstance(data, dict) or not data:
        return
    rows = [{key_col: str(k), val_col: v} for k, v in data.items()]
    sb_upsert_rows(table, rows, key_col)


def _in_gemini_cooldown():
    until_ts = st.session_state.get("gemini_cooldown_until", 0.0)
    return time.time() < until_ts


def _set_gemini_cooldown(seconds=AUTO_LOOKUP_COOLDOWN_SEC):
    st.session_state["gemini_cooldown_until"] = time.time() + seconds


ALIAS_MAP = load_json_with_supabase(ALIAS_MAP_FILE, "case_alias_map", "alias_key", "canonical_name", is_json=False)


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


def strip_owner_name(raw_builder):
    """移除投資興建欄位中的『負責人：XXX』或括號內負責人資訊。"""
    s = str(raw_builder or "").strip()
    if not s or s == "待補齊":
        return s
    s = re.sub(r"[（(]\s*(?:負責人|代表人|董事長)\s*[:：]?[^）)]*[）)]", "", s)
    s = re.sub(r"(?:[,，、\s／/]+)?(?:負責人|代表人|董事長)\s*[:：]\s*[^\s,，、；;]+", "", s)
    s = re.sub(r"\s+", " ", s).strip(" ,，、；;/／")
    return s or str(raw_builder).strip()


def _room_sort_key(x):
    s = str(x or "")
    if s == "套房":
        return 0
    m = re.search(r"(\d+)", s)
    if m:
        return int(m.group(1))
    if s == "事務所":
        return 90
    return 99


def lookup_supabase_project(sb_map, norm_case_name, district="", addr=""):
    if not sb_map or not norm_case_name:
        return {}, "none"
    clean_k = re.sub(r"\s+", "", str(norm_case_name).translate(_FULL_TO_HALF))
    if clean_k in sb_map:
        return sb_map[clean_k], "exact"
    stripped = re.sub(r"[^\w一-鿥]", "", clean_k)
    for k, row in sb_map.items():
        ks = re.sub(r"[^\w一-鿥]", "", k)
        if ks and stripped and (ks == stripped or (len(stripped) >= 3 and (stripped in ks or ks in stripped))):
            return row, "fuzzy"
    dist_short = re.sub(r"^(台北市|臺北市|新北市)", "", str(district or "")).strip()
    m_road = re.search(r"([^\s市縣區鄉鎮]{2,6}(?:路|街|大道|段))", str(addr or ""))
    if dist_short and m_road:
        road_kw = m_road.group(1)
        for row in sb_map.values():
            r_dist = str(row.get("district") or row.get("行政區") or "")
            r_addr = str(row.get("address") or row.get("land_no") or "")
            if dist_short in r_dist and road_kw in r_addr:
                return row, "road"
    return {}, "miss"


def classify_room_label(layout_val, main_use_val=""):
    u = str(main_use_val or "").strip()
    s = str(layout_val or "").strip()
    if any(k in u for k in ("事務所", "辦公室", "商辦")) or any(k in s for k in ("事務所", "辦公室", "商辦")):
        return "事務所"
    if "套房" in s or re.match(r"^0\s*房", s):
        return "套房"
    m = re.search(r"(\d+)\s*房", s)
    if m:
        cnt = int(m.group(1))
        return "套房" if cnt == 0 else f"{cnt}房"
    return ""


def extract_room_label(layout_series, main_use_series=None):
    if main_use_series is not None:
        return pd.Series(
            [classify_room_label(l, u) for l, u in zip(layout_series, main_use_series)],
            index=layout_series.index,
        )
    return layout_series.apply(lambda x: classify_room_label(x, ""))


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
    if m:
        return f"{dist_short}-{m.group(1)}"
    return f"{dist_short}-其他門牌"


def extract_road_lane_key(addr, dist):
    clean_a = str(addr or "").strip().translate(_FULL_TO_HALF)
    dist_short = str(dist).replace("台北市", "").replace("新北市", "")
    m = re.search(r"([^\s市縣區鄉鎮]{2,8}(?:路|街|大道|段)(?:\d+巷)?)", clean_a)
    if m:
        return f"{dist_short}_{m.group(1)}"
    return extract_road_label(addr, dist)


def format_ym(raw_date_str):
    s = re.sub(r"\D", "", str(raw_date_str))
    if len(s) >= 5:
        roc_y = int(s[:3])
        m = s[3:5]
        return f"{roc_y + 1911}-{m}"
    return str(raw_date_str)[:7]


def format_ymd(raw_date_str):
    s = re.sub(r"\D", "", str(raw_date_str))
    if len(s) >= 7:
        roc_y = int(s[:3])
        m = int(s[3:5])
        d = int(s[5:7])
        try:
            return f"{roc_y + 1911:04d}-{m:02d}-{d:02d}"
        except Exception:
            pass
    if len(s) >= 5:
        roc_y = int(s[:3])
        m = int(s[3:5])
        return f"{roc_y + 1911:04d}-{m:02d}-01"
    return ""


def _clean_diag_ym(lbl_text: str) -> str:
    return re.sub(r"\((\d{4}-\d{2})\d+-\d+", r"(\1", str(lbl_text))


def calc_months_span(ym_series):
    valid = sorted(
        [y for y in ym_series.dropna().astype(str).unique() if re.match(r"^\d{4}-\d{2}$", y)]
    )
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


def create_styled_map(center, zoom):
    m = folium.Map(
        location=center,
        zoom_start=zoom,
        tiles="CartoDB positron",
        scrollWheelZoom=False,
        control_scale=True,
    )
    folium.TileLayer(
        tiles="https://wmts.nlsc.gov.tw/wmts/EMAP/default/GoogleMapsCompatible/{z}/{y}/{x}",
        attr="內政部國土測繪中心",
        name="國土測繪電子地圖",
        overlay=False,
    ).add_to(m)
    return m


def save_uploaded_media(case_key, slot, uploaded_file, media_meta_dict):
    if uploaded_file is None:
        return None
    ext = os.path.splitext(uploaded_file.name)[1].lower() or ".png"
    mime = uploaded_file.type or "image/png"
    raw_bytes = uploaded_file.getvalue()

    safe_key = re.sub(r"[^\w\-一-鿥]", "_", str(case_key))
    out_path = os.path.join(MEDIA_DIR, f"{safe_key}_{slot}{ext}")
    with open(out_path, "wb") as f:
        f.write(raw_bytes)

    cloud_url = sb_upload_media_bytes(case_key, slot, raw_bytes, ext, mime)
    saved_val = cloud_url or out_path
    media_meta_dict.setdefault(case_key, {})[slot] = saved_val
    save_json_with_supabase(MEDIA_META_FILE, media_meta_dict, "case_media_meta", "case_key", "payload")
    return saved_val


def get_unfiltered_case_df(
    df_raw,
    deal_mode,
    norm_case_name,
    is_area_view,
    selected_dists,
    exclude_bad=True,
    exclude_special=False,
):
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


def _get_tx_date_series(df):
    if "交易日" in df.columns:
        dt = pd.to_datetime(df["交易日"], errors="coerce")
        if dt.notna().any():
            return dt
    return pd.to_datetime(df["交易年月"].astype(str) + "-01", errors="coerce")


def analyze_period_windows(case_df, anchor_df=None):
    if case_df.empty or "交易年月" not in case_df.columns:
        return []
    src_anchor = anchor_df if (anchor_df is not None and not anchor_df.empty) else case_df

    tmp_cur = case_df.copy()
    tmp_cur["_tx_dt"] = _get_tx_date_series(tmp_cur)
    tmp_cur = tmp_cur.dropna(subset=["_tx_dt"]).sort_values("_tx_dt")
    if tmp_cur.empty:
        return []

    tmp_anc = src_anchor.copy()
    tmp_anc["_tx_dt"] = _get_tx_date_series(tmp_anc)
    tmp_anc = tmp_anc.dropna(subset=["_tx_dt"]).sort_values("_tx_dt")

    start_dt = tmp_anc["_tx_dt"].iloc[0] if not tmp_anc.empty else tmp_cur["_tx_dt"].iloc[0]
    latest_dt = tmp_cur["_tx_dt"].iloc[-1]
    start_label = f"{start_dt.month}/{start_dt.day}"

    rows = []
    for label, m_cnt in [("第一個月", 1), ("第三個月", 3), ("前半年", 6), ("一年", 12)]:
        end_dt = start_dt + relativedelta(months=m_cnt)
        range_str = f"{start_dt.month}/{start_dt.day}–{end_dt.month}/{end_dt.day}"
        sub = tmp_cur[(tmp_cur["_tx_dt"] >= start_dt) & (tmp_cur["_tx_dt"] < end_dt)]

        if latest_dt < start_dt:
            status = "尚未開始"
        elif latest_dt < end_dt:
            status = "進行中（未滿期）"
        else:
            status = "已達成"

        total_cnt = int(len(sub))
        if total_cnt == 0:
            rows.append({
                "期間": label,
                "起算年月": start_label,
                "區間": range_str,
                "狀態": status,
                "成交筆數": 0,
                "去化分析": "無成交",
                "平均樓層": "-",
                "房型分布": "無成交",
                "房型均坪": "-",
                "主力戶型": "-",
                "平均扣車位坪數": "-",
                "平均單價(萬/坪)": "-",
            })
            continue

        rooms = extract_room_label(sub["格局"], sub["主要用途"] if "主要用途" in sub.columns else None)
        sub_r = sub.copy()
        sub_r["_房型"] = rooms.replace("", "其他")
        sub_r["_純建坪"] = sub_r["建坪"] - sub_r.get("車位坪", 0)
        sub_r["_樓層數"] = sub_r["樓層"].apply(parse_floor_num)
        valid_f = sub_r[sub_r["_樓層數"] > 0]["_樓層數"]
        avg_floor_str = f"{valid_f.mean():.1f}F" if not valid_f.empty else "-"

        grp = (
            sub_r.groupby("_房型", as_index=False)
            .agg(筆數=("_房型", "count"), 平均坪數=("_純建坪", "mean"))
        )
        grp["_sort"] = grp["_房型"].apply(_room_sort_key)
        grp = grp.sort_values("_sort")

        analysis_parts, dist_parts, ping_parts = [], [], []
        for _, gr in grp.iterrows():
            rm = str(gr["_房型"])
            cnt = int(gr["筆數"])
            pct = cnt / total_cnt * 100
            dist_parts.append(f"{rm}{cnt}筆/{pct:.0f}%")
            if pd.notna(gr["平均坪數"]):
                ping_parts.append(f"{rm}{gr['平均坪數']:.1f}坪")
                analysis_parts.append(f"{rm}均{gr['平均坪數']:.1f}坪共{cnt}筆/{pct:.0f}%")
            else:
                analysis_parts.append(f"{rm}共{cnt}筆/{pct:.0f}%")

        top_room = str(grp.sort_values("筆數", ascending=False).iloc[0]["_房型"])
        net_ping = float(sub_r["_純建坪"].mean())
        sub_avg = float(sub["扣車位單價"].mean())

        rows.append({
            "期間": label,
            "起算年月": start_label,
            "區間": range_str,
            "狀態": status,
            "成交筆數": total_cnt,
            "去化分析": "、".join(analysis_parts),
            "平均樓層": avg_floor_str,
            "房型分布": "、".join(dist_parts),
            "房型均坪": "、".join(ping_parts),
            "主力戶型": top_room,
            "平均扣車位坪數": f"{net_ping:.1f} 坪",
            "平均單價(萬/坪)": f"{sub_avg:.1f} 萬",
        })
    return rows


def _sanitize_hex(hex_color, default="1E293B"):
    cleaned = re.sub(r"[^0-9A-Fa-f]", "", str(hex_color or ""))
    return cleaned if len(cleaned) == 6 else default


def _set_cell_bg(cell, hex_color):
    cell.fill.solid()
    cell.fill.fore_color.rgb = RGBColor.from_string(_sanitize_hex(hex_color, "FFFFFF"))


def _force_row_height_xml(row, height_emu):
    h_val = int(max(height_emu, Inches(0.08)))
    row.height = h_val
    row._tr.set("h", str(h_val))


def _style_cell(
    cell,
    text,
    size=10,
    bold=False,
    color="1E293B",
    bg=None,
    align=None,
    font_name="Microsoft JhengHei",
    pad_lr=0.05,
    pad_tb=0.03,
    line_spacing=1.2,
    min_pt=4.0,
):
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
        r.font.size = Pt(max(size if idx == 0 else max(size - 0.8, min_pt), min_pt))
        r.font.bold = bold if idx == 0 else False
        r.font.color.rgb = RGBColor.from_string(main_color if idx == 0 else "475569")
    if bg:
        _set_cell_bg(cell, bg)


def _set_cell_borders(
    cell,
    top=None,
    bottom=None,
    left=None,
    right=None,
    top_w=6350,
    bottom_w=6350,
    left_w=6350,
    right_w=6350,
):
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("lnL", "lnR", "lnT", "lnB"):
        existing = tcPr.find(f"{{http://schemas.openxmlformats.org/drawingml/2006/main}}{tag}")
        if existing is not None:
            tcPr.remove(existing)

    def _ln(tag, hex_c, width_emu):
        if hex_c:
            c = _sanitize_hex(hex_c, "CBD5E1")
            xml = (
                f'<a:{tag} xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                f'w="{int(width_emu)}" cap="flat" cmpd="sng">'
                f'<a:solidFill><a:srgbClr val="{c}"/></a:solidFill>'
                f"</a:{tag}>"
            )
        else:
            xml = (
                f'<a:{tag} xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" w="0">'
                f"<a:noFill/>"
                f"</a:{tag}>"
            )
        return parse_xml(xml)

    for tag, col, w in [
        ("lnL", left, left_w),
        ("lnR", right, right_w),
        ("lnT", top, top_w),
        ("lnB", bottom, bottom_w),
    ]:
        tcPr.append(_ln(tag, col, w))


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


def _add_picture_contain(slide, img_path, box_left, box_top, box_w, box_h):
    if not img_path or not os.path.exists(img_path):
        return False
    try:
        if PIL_AVAILABLE:
            with PILImage.open(img_path) as im:
                iw, ih = im.size
            if iw > 0 and ih > 0:
                scale = min(box_w / iw, box_h / ih)
                draw_w = int(iw * scale)
                draw_h = int(ih * scale)
                draw_x = int(box_left + (box_w - draw_w) / 2)
                draw_y = int(box_top + (box_h - draw_h) / 2)
                slide.shapes.add_picture(img_path, draw_x, draw_y, width=draw_w, height=draw_h)
                return True
        slide.shapes.add_picture(img_path, int(box_left), int(box_top), width=int(box_w), height=int(box_h))
        return True
    except Exception:
        return False


def append_case_slides_to_prs(
    prs,
    case_name,
    spec_lines,
    features_text,
    perspective_path,
    floorplan_path,
    struct_df,
    period_rows,
    matrix_df,
    unit_area_row=None,
    avg_price_row=None,
    total_cnt=0,
    avg_unit=0.0,
    latest_roc_yr=115,
    case_df=None,
    pacing_insights=None,
    fp_info=None,
):
    """將單一建案完整 4 頁（含平面圖則 5 頁）直接繪入共用 Presentation 物件，確保單案／多案匯出圖片與圖表關係零損壞。"""
    if not PPTX_AVAILABLE:
        return 0

    FONT_TITLE = "Noto Serif TC"
    FONT_CN = "Microsoft JhengHei"
    blank = prs.slide_layouts[6]
    start_slides = len(prs.slides)

    def paint_bg(slide, hex_color="FFFFFF"):
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor.from_string(_sanitize_hex(hex_color, "FFFFFF"))

    def add_header(slide, title_text, right_sub="EXECUTIVE REPORT"):
        paint_bg(slide, "FFFFFF")
        _add_rect_bar(slide, Inches(0.50), Inches(0.24), Inches(0.06), Inches(0.46), "B89758")

        bar = slide.shapes.add_textbox(Inches(0.68), Inches(0.18), Inches(8.60), Inches(0.56))
        tf = bar.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT
        r = p.add_run()
        r.text = str(title_text or "未命名建案")
        r.font.name = FONT_TITLE
        r.font.size = Pt(25)
        r.font.bold = True
        r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

        sub = slide.shapes.add_textbox(Inches(9.30), Inches(0.18), Inches(3.53), Inches(0.56))
        stf = sub.text_frame
        stf.vertical_anchor = MSO_ANCHOR.MIDDLE
        stf.margin_left = stf.margin_right = stf.margin_top = stf.margin_bottom = Inches(0)
        sp = stf.paragraphs[0]
        sp.alignment = PP_ALIGN.RIGHT
        sr = sp.add_run()
        sr.text = right_sub
        sr.font.name = FONT_CN
        sr.font.size = Pt(11)
        sr.font.bold = True
        sr.font.color.rgb = RGBColor(0xB8, 0x97, 0x58)

        _add_rect_bar(slide, Inches(0.50), Inches(0.78), Inches(12.33), Inches(0.014), "E2E8F0")

    # === 第 1 頁：專案基本資料 ===
    s1 = prs.slides.add_slide(blank)
    add_header(s1, case_name, "PROJECT OVERVIEW")

    text_x, text_w = Inches(6.58), Inches(6.25)
    p_hdr = s1.shapes.add_textbox(text_x, Inches(0.92), text_w, Inches(0.38))
    ph_tf = p_hdr.text_frame
    ph_tf.margin_left = ph_tf.margin_right = ph_tf.margin_top = ph_tf.margin_bottom = Inches(0)
    ph_p = ph_tf.paragraphs[0]
    rh_cn = ph_p.add_run()
    rh_cn.text = "基本資料"
    rh_cn.font.name = FONT_TITLE
    rh_cn.font.size = Pt(18.0)
    rh_cn.font.bold = True
    rh_cn.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)
    rh_en = ph_p.add_run()
    rh_en.text = "   PROJECT SPECIFICATIONS"
    rh_en.font.name = FONT_CN
    rh_en.font.size = Pt(9.5)
    rh_en.font.bold = True
    rh_en.font.color.rgb = RGBColor(0xB8, 0x97, 0x58)

    hl_keys = ("投資興建", "基地面積", "樓層規劃", "棟戶規劃", "坪數規劃", "成交價格", "推案時間")
    safe_specs = list(spec_lines) if spec_lines else ["建照/使照號碼：待補齊"]
    n_specs = len(safe_specs)
    spec_tbl_top = Inches(1.34)
    spec_tbl_h = Inches(4.46)
    spec_tbl = s1.shapes.add_table(n_specs, 2, text_x, spec_tbl_top, text_w, spec_tbl_h).table
    key_w = Inches(1.24)
    spec_tbl.columns[0].width = key_w
    spec_tbl.columns[1].width = text_w - key_w

    weights = []
    for line in safe_specs:
        v_part = line.split("：", 1)[1].strip() if "：" in line else line
        weights.append(1.5 if len(v_part) > 34 else (1.2 if len(v_part) > 22 else 1.0))
    w_sum = sum(weights) or 1.0
    for idx_l, line in enumerate(safe_specs):
        k_part, v_part = line.split("：", 1) if "：" in line else (line, "")
        is_hl = any(k_part.startswith(k) for k in hl_keys)
        row_h_1 = max(int(Inches(0.22)), int(spec_tbl_h * (weights[idx_l] / w_sum)))
        _force_row_height_xml(spec_tbl.rows[idx_l], row_h_1)

        row_bg = "F8FAFC" if idx_l % 2 == 0 else "FFFFFF"
        c_k, c_v = spec_tbl.cell(idx_l, 0), spec_tbl.cell(idx_l, 1)
        _style_cell(
            c_k, k_part.strip(), size=10.3, bold=True, color="334155", bg=row_bg,
            align=PP_ALIGN.LEFT, pad_lr=0.06, pad_tb=0.02, line_spacing=1.18, font_name=FONT_TITLE,
        )
        _style_cell(
            c_v, v_part.strip(), size=10.3, bold=is_hl,
            color="B45309" if is_hl else "0F172A", bg=row_bg,
            align=PP_ALIGN.LEFT, pad_lr=0.06, pad_tb=0.02, line_spacing=1.18, font_name=FONT_TITLE,
        )
        top_b = "1E3A5F" if idx_l == 0 else None
        bot_b = "CBD5E1" if idx_l == n_specs - 1 else "E8ECEF"
        _set_cell_borders(c_k, top=top_b, bottom=bot_b)
        _set_cell_borders(c_v, top=top_b, bottom=bot_b)

    feat_top = Inches(5.96)
    feat_h = Inches(1.28)
    feat_box = s1.shapes.add_textbox(text_x, feat_top, text_w, feat_h)
    ftf = feat_box.text_frame
    ftf.word_wrap = True
    ftf.margin_left = ftf.margin_right = ftf.margin_top = ftf.margin_bottom = Inches(0)
    fp = ftf.paragraphs[0]
    fp.space_after = Pt(6)
    rf_cn = fp.add_run()
    rf_cn.text = "個案特色"
    rf_cn.font.name = FONT_TITLE
    rf_cn.font.size = Pt(17.5)
    rf_cn.font.bold = True
    rf_cn.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)
    rf_en = fp.add_run()
    rf_en.text = "   HIGHLIGHTS"
    rf_en.font.name = FONT_CN
    rf_en.font.size = Pt(9.5)
    rf_en.font.bold = True
    rf_en.font.color.rgb = RGBColor(0xB8, 0x97, 0x58)

    feat_lines = [ln.strip() for ln in (features_text or "").splitlines() if ln.strip()]
    while len(feat_lines) < 2:
        feat_lines.append("待補齊")
    for line in feat_lines[:2]:
        p = ftf.add_paragraph()
        p.line_spacing = 1.35
        p.space_after = Pt(4)
        r = p.add_run()
        r.text = f"•  {line}"
        r.font.name = FONT_TITLE
        r.font.size = Pt(10.8)
        r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    img_x, img_w = Inches(0.50), Inches(5.78)
    persp_y = Inches(0.94)
    persp_h = Inches(6.30)
    _add_rect_bar(s1, img_x, persp_y, img_w, persp_h, "FFFFFF", line_hex="E2E8F0")
    ok_p = _add_picture_contain(
        s1,
        perspective_path,
        img_x + Inches(0.06),
        persp_y + Inches(0.06),
        max(int(img_w - Inches(0.12)), int(Inches(0.50))),
        max(int(persp_h - Inches(0.12)), int(Inches(0.50))),
    )
    if not ok_p:
        ph = s1.shapes.add_textbox(img_x, persp_y, img_w, persp_h)
        phtf = ph.text_frame
        phtf.vertical_anchor = MSO_ANCHOR.MIDDLE
        pp = phtf.paragraphs[0]
        pp.alignment = PP_ALIGN.CENTER
        pr = pp.add_run()
        pr.text = "［3D 外觀透視圖待插入］"
        pr.font.name = FONT_CN
        pr.font.size = Pt(13)
        pr.font.color.rgb = RGBColor(0x94, 0xA3, 0xB8)

    # === 選配第 2 頁：標準層平面圖 ===
    if floorplan_path and os.path.exists(floorplan_path):
        s_fp = prs.slides.add_slide(blank)
        add_header(s_fp, case_name, "FLOOR PLAN")
        fp_box_x, fp_box_y = Inches(0.50), Inches(0.96)
        fp_box_w, fp_box_h = Inches(12.33), Inches(6.24)
        _add_rect_bar(s_fp, fp_box_x, fp_box_y, fp_box_w, fp_box_h, "FFFFFF", line_hex="E2E8F0")
        _add_picture_contain(
            s_fp,
            floorplan_path,
            fp_box_x + Inches(0.10),
            fp_box_y + Inches(0.10),
            fp_box_w - Inches(0.20),
            fp_box_h - Inches(0.20),
        )

    # === 銷控矩陣頁（防超出頁面＋AB棟分棟粗線） ===
    s2 = prs.slides.add_slide(blank)
    add_header(s2, case_name, "SALES MATRIX")

    _add_rect_bar(s2, Inches(0.50), Inches(0.90), Inches(12.33), Inches(0.42), "1E3A5F")
    kpi_bar = s2.shapes.add_textbox(Inches(0.68), Inches(0.90), Inches(7.70), Inches(0.42))
    ktf = kpi_bar.text_frame
    ktf.vertical_anchor = MSO_ANCHOR.MIDDLE
    ktf.margin_left = ktf.margin_right = ktf.margin_top = ktf.margin_bottom = Inches(0)
    kp = ktf.paragraphs[0]
    kr = kp.add_run()
    kr.text = f"{latest_roc_yr}年實價登錄    |    成交戶數：{total_cnt} 戶    |    扣車位成交均價：{avg_unit:.1f} 萬/坪"
    kr.font.name = FONT_CN
    kr.font.size = Pt(12.0)
    kr.font.bold = True
    kr.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    leg_bar = s2.shapes.add_textbox(Inches(8.42), Inches(0.90), Inches(4.28), Inches(0.42))
    ltf2 = leg_bar.text_frame
    ltf2.vertical_anchor = MSO_ANCHOR.MIDDLE
    ltf2.margin_left = ltf2.margin_right = ltf2.margin_top = ltf2.margin_bottom = Inches(0)
    lp = ltf2.paragraphs[0]
    lp.alignment = PP_ALIGN.RIGHT
    lr_red = lp.add_run()
    lr_red.text = "紅字：115年成交"
    lr_red.font.name = FONT_CN
    lr_red.font.size = Pt(9.8)
    lr_red.font.bold = True
    lr_red.font.color.rgb = RGBColor(0xFE, 0xCA, 0xCA)
    lr_mid = lp.add_run()
    lr_mid.text = " ／ 黑字：114年成交"
    lr_mid.font.name = FONT_CN
    lr_mid.font.size = Pt(9.2)
    lr_mid.font.color.rgb = RGBColor(0xE2, 0xE8, 0xF0)

    if matrix_df is not None and not matrix_df.empty:
        disp_matrix = matrix_df.copy()
        unit_cols = list(disp_matrix.columns)
        bldg_groups_pptx = [get_building_group(u) for u in unit_cols]
        n_cols = len(unit_cols) + 1
        has_area = bool(unit_area_row)
        has_avg_p = bool(avg_price_row)
        n_rows = 1 + (1 if has_area else 0) + (1 if has_avg_p else 0) + len(disp_matrix)

        tbl_left, tbl_top = Inches(0.35), Inches(1.40)
        tbl_w = Inches(12.63)
        tbl_h = Inches(5.52) if fp_info else Inches(5.82)
        row_h_2 = max(int(Inches(0.085)), int(tbl_h / max(n_rows, 1)))
        actual_tbl_h = min(int(tbl_h), row_h_2 * n_rows)

        row_h_pt = (row_h_2 / 914400.0) * 72.0
        col_font_cap = 10.5 if n_cols <= 8 else (9.0 if n_cols <= 12 else (7.6 if n_cols <= 16 else (6.4 if n_cols <= 22 else 5.2)))
        row_font_cap = max(4.0, min(col_font_cap, row_h_pt * 0.56))
        f_hdr = min(col_font_cap, row_font_cap + 0.3)
        f_body = row_font_cap
        pad_tb = 0.0 if n_rows >= 18 else 0.006

        floor_w = int(Inches(0.68 if n_cols <= 14 else 0.54))
        unit_w = max(int((int(tbl_w) - floor_w) / max(len(unit_cols), 1)), int(Inches(0.18)))
        exact_tbl_w = floor_w + unit_w * len(unit_cols)

        tbl_shape = s2.shapes.add_table(n_rows, n_cols, tbl_left, tbl_top, exact_tbl_w, actual_tbl_h)
        tbl = tbl_shape.table
        tbl.columns[0].width = floor_w
        for ci in range(1, n_cols):
            tbl.columns[ci].width = unit_w
        for ri in range(n_rows):
            _force_row_height_xml(tbl.rows[ri], row_h_2)

        def _bldg_border_args(ci_idx):
            u_idx = ci_idx - 1
            is_sep = u_idx > 0 and bldg_groups_pptx[u_idx] != bldg_groups_pptx[u_idx - 1]
            return ("334155" if is_sep else "E2E8F0"), (19050 if is_sep else 6350)

        _style_cell(tbl.cell(0, 0), "樓層＼戶別", size=f_hdr, bold=True, color="0F172A", bg="F4F5F7", pad_lr=0.006, pad_tb=pad_tb, line_spacing=1.0, min_pt=4.0)
        _set_cell_borders(tbl.cell(0, 0), top="334155", bottom="334155", left="334155", right="334155", top_w=12700, bottom_w=12700, left_w=12700, right_w=19050)
        for ci, u in enumerate(unit_cols, start=1):
            lc, lw = _bldg_border_args(ci)
            rc = "334155" if ci == len(unit_cols) else "E2E8F0"
            rw = 12700 if ci == len(unit_cols) else 6350
            c = tbl.cell(0, ci)
            _style_cell(c, str(u), size=f_hdr, bold=True, color="0F172A", bg="F4F5F7", pad_lr=0.006, pad_tb=pad_tb, line_spacing=1.0, min_pt=4.0)
            _set_cell_borders(c, top="334155", bottom="334155", left=lc, right=rc, top_w=12700, bottom_w=12700, left_w=lw, right_w=rw)

        cur_r = 1
        if has_area:
            _style_cell(tbl.cell(cur_r, 0), "平均建坪", size=f_body, bold=True, color="475569", bg="F8FAFC", pad_lr=0.006, pad_tb=pad_tb, line_spacing=1.0, min_pt=4.0)
            _set_cell_borders(tbl.cell(cur_r, 0), top="E2E8F0", bottom="E2E8F0", left="334155", right="334155", left_w=12700, right_w=19050)
            for ci, u in enumerate(unit_cols, start=1):
                lc, lw = _bldg_border_args(ci)
                rc = "334155" if ci == len(unit_cols) else "E2E8F0"
                rw = 12700 if ci == len(unit_cols) else 6350
                c = tbl.cell(cur_r, ci)
                _style_cell(c, str(unit_area_row.get(u, "-")), size=f_body, color="64748B", bg="FFFFFF", pad_lr=0.005, pad_tb=pad_tb, line_spacing=1.0, min_pt=4.0)
                _set_cell_borders(c, top="E2E8F0", bottom="E2E8F0", left=lc, right=rc, left_w=lw, right_w=rw)
            cur_r += 1

        if has_avg_p:
            _style_cell(tbl.cell(cur_r, 0), "平均總價", size=f_body, bold=True, color="334155", bg="F4F5F7", pad_lr=0.006, pad_tb=pad_tb, line_spacing=1.0, min_pt=4.0)
            _set_cell_borders(tbl.cell(cur_r, 0), top="E2E8F0", bottom="334155", left="334155", right="334155", bottom_w=12700, left_w=12700, right_w=19050)
            for ci, u in enumerate(unit_cols, start=1):
                lc, lw = _bldg_border_args(ci)
                rc = "334155" if ci == len(unit_cols) else "E2E8F0"
                rw = 12700 if ci == len(unit_cols) else 6350
                c = tbl.cell(cur_r, ci)
                _style_cell(c, str(avg_price_row.get(u, "-")), size=max(f_body - 0.2, 4.0), color="475569", bg="FAFBFD", pad_lr=0.004, pad_tb=pad_tb, line_spacing=1.0, min_pt=4.0)
                _set_cell_borders(c, top="E2E8F0", bottom="334155", left=lc, right=rc, bottom_w=12700, left_w=lw, right_w=rw)
            cur_r += 1

        for r_idx, (idx_val, row_vals) in enumerate(disp_matrix.iterrows()):
            zebra_bg = "FFFFFF" if r_idx % 2 == 0 else "FCFCFD"
            is_last_r = r_idx == len(disp_matrix) - 1
            bot_c = "334155" if is_last_r else "E2E8F0"
            bot_w = 12700 if is_last_r else 6350
            cf = tbl.cell(cur_r, 0)
            _style_cell(cf, str(idx_val), size=f_body, bold=True, color="1E293B", bg="F8FAFC", pad_lr=0.006, pad_tb=pad_tb, line_spacing=1.0, min_pt=4.0)
            _set_cell_borders(cf, top="E2E8F0", bottom=bot_c, left="334155", right="334155", bottom_w=bot_w, left_w=12700, right_w=19050)
            for ci, v in enumerate(row_vals, start=1):
                lc, lw = _bldg_border_args(ci)
                rc = "334155" if ci == len(unit_cols) else "E2E8F0"
                rw = 12700 if ci == len(unit_cols) else 6350
                raw = "" if pd.isna(v) else str(v)
                is_new = raw.startswith("115*") or raw.startswith("2026*")
                clean_txt = raw.replace("115*", "").replace("2026*", "")
                cc = tbl.cell(cur_r, ci)
                _style_cell(cc, clean_txt, size=f_body, bold=bool(is_new and clean_txt), color="B91C1C" if is_new else "1E293B", bg=zebra_bg, pad_lr=0.003, pad_tb=pad_tb, line_spacing=1.0, min_pt=4.0)
                _set_cell_borders(cc, top="E2E8F0", bottom=bot_c, left=lc, right=rc, bottom_w=bot_w, left_w=lw, right_w=rw)
            cur_r += 1

        if fp_info:
            fp_box = s2.shapes.add_textbox(Inches(0.35), tbl_top + actual_tbl_h + Inches(0.06), tbl_w, Inches(0.28))
            fptf = fp_box.text_frame
            fptf.vertical_anchor = MSO_ANCHOR.MIDDLE
            fptf.margin_left = fptf.margin_right = fptf.margin_top = fptf.margin_bottom = Inches(0)
            fpp = fptf.paragraphs[0]
            fpp.alignment = PP_ALIGN.LEFT
            fpr = fpp.add_run()
            fpr.text = (
                f"📐 樓層價差分析：平均每升 1 層 {fp_info['slope']:+.2f} 萬/坪｜"
                f"高樓層均 {fp_info['high_avg']} 萬 vs 低樓層均 {fp_info['low_avg']} 萬（價差 {fp_info['spread_pct']:+.1f}%）"
            )
            fpr.font.name = FONT_CN
            fpr.font.size = Pt(8.8)
            fpr.font.color.rgb = RGBColor(0x94, 0xA3, 0xB8)

    # === 銷控表後面一頁：每月成交趨勢與單價走勢（雙軸原生圖表） ===
    if case_df is not None and not case_df.empty and "交易年月" in case_df.columns:
        monthly_df = (
            case_df.groupby("交易年月")
            .agg(交易筆數=("門牌", "count"), 平均單價=("扣車位單價", "mean"))
            .reset_index()
            .sort_values("交易年月")
        )
        if not monthly_df.empty:
            s_trend = prs.slides.add_slide(blank)
            add_header(s_trend, case_name, "MONTHLY TREND")

            t_sub = s_trend.shapes.add_textbox(Inches(0.50), Inches(0.92), Inches(8.60), Inches(0.38))
            ttf = t_sub.text_frame
            ttf.margin_left = ttf.margin_right = ttf.margin_top = ttf.margin_bottom = Inches(0)
            tp = ttf.paragraphs[0]
            tr_cn = tp.add_run()
            tr_cn.text = "每月成交趨勢與單價走勢"
            tr_cn.font.name = FONT_TITLE
            tr_cn.font.size = Pt(17.5)
            tr_cn.font.bold = True
            tr_cn.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)
            tr_en = tp.add_run()
            tr_en.text = f"   {monthly_df['交易年月'].iloc[0]} – {monthly_df['交易年月'].iloc[-1]}"
            tr_en.font.name = FONT_CN
            tr_en.font.size = Pt(10.0)
            tr_en.font.bold = True
            tr_en.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

            m_peak_row = monthly_df.sort_values("交易筆數", ascending=False).iloc[0]
            m_avg_cnt = monthly_df["交易筆數"].mean()
            kpi_cards = [
                ("統計月數", f"{len(monthly_df)} 個月", "1E3A5F"),
                ("單月高峰", f"{int(m_peak_row['交易筆數'])} 筆 ({m_peak_row['交易年月']})", "2563EB"),
                ("月均成交", f"{m_avg_cnt:.1f} 筆/月", "B45309"),
            ]
            card_w, card_gap, card_y, card_h = Inches(2.05), Inches(0.14), Inches(0.88), Inches(0.56)
            start_kx = Inches(12.83) - (card_w * 3 + card_gap * 2)
            for idx_k, (kl, kv, kc) in enumerate(kpi_cards):
                kx = start_kx + idx_k * (card_w + card_gap)
                _add_rect_bar(s_trend, kx, card_y, card_w, card_h, "F8FAFC", line_hex="E2E8F0")
                _add_rect_bar(s_trend, kx, card_y, Inches(0.05), card_h, kc)
                kb = s_trend.shapes.add_textbox(kx + Inches(0.12), card_y + Inches(0.04), card_w - Inches(0.16), card_h - Inches(0.08))
                kbtf = kb.text_frame
                kbtf.vertical_anchor = MSO_ANCHOR.MIDDLE
                kbtf.margin_left = kbtf.margin_right = kbtf.margin_top = kbtf.margin_bottom = Inches(0)
                kp0 = kbtf.paragraphs[0]
                rk0 = kp0.add_run()
                rk0.text = f"{kl}\n"
                rk0.font.name = FONT_CN
                rk0.font.size = Pt(8.2)
                rk0.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
                rk1 = kp0.add_run()
                rk1.text = kv
                rk1.font.name = FONT_CN
                rk1.font.size = Pt(11.0)
                rk1.font.bold = True
                rk1.font.color.rgb = RGBColor.from_string(kc)

            chart_bg_x, chart_bg_y, chart_bg_w, chart_bg_h = Inches(0.50), Inches(1.58), Inches(12.33), Inches(5.60)
            _add_rect_bar(s_trend, chart_bg_x, chart_bg_y, chart_bg_w, chart_bg_h, "FFFFFF", line_hex="E2E8F0")

            bar_data = CategoryChartData()
            bar_data.categories = monthly_df["交易年月"].astype(str).tolist()
            bar_data.add_series("交易筆數", monthly_df["交易筆數"].astype(int).tolist())
            chart_shape = s_trend.shapes.add_chart(
                XL_CHART_TYPE.COLUMN_CLUSTERED,
                chart_bg_x + Inches(0.20),
                chart_bg_y + Inches(0.18),
                chart_bg_w - Inches(0.40),
                chart_bg_h - Inches(0.32),
                bar_data,
            )
            chart = chart_shape.chart
            chart.has_title = False
            chart.has_legend = True
            chart.legend.position = XL_LEGEND_POSITION.TOP
            chart.legend.include_in_layout = False
            chart.legend.font.name = FONT_CN
            chart.legend.font.size = Pt(10.5)
            chart.legend.font.color.rgb = RGBColor(0x33, 0x41, 0x55)

            bar_plot = chart.plots[0]
            bar_plot.gap_width = 75
            s_bar = bar_plot.series[0]
            s_bar.format.fill.solid()
            s_bar.format.fill.fore_color.rgb = RGBColor(0x25, 0x63, 0xEB)
            s_bar.format.line.fill.background()
            s_bar.has_data_labels = True
            s_bar.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
            s_bar.data_labels.font.name = FONT_CN
            s_bar.data_labels.font.size = Pt(9.5)
            s_bar.data_labels.font.bold = True
            s_bar.data_labels.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

            cat_axis = chart.category_axis
            cat_axis.tick_labels.font.name = FONT_CN
            cat_axis.tick_labels.font.size = Pt(9.0)
            cat_axis.tick_labels.font.color.rgb = RGBColor(0x47, 0x55, 0x69)
            cat_axis.has_major_gridlines = False

            val_axis = chart.value_axis
            max_c = max(int(monthly_df["交易筆數"].max()), 5)
            val_axis.minimum_scale = 0
            val_axis.maximum_scale = float(int(max_c * 1.28) + 1)
            val_axis.has_major_gridlines = False
            val_axis.tick_labels.font.name = FONT_CN
            val_axis.tick_labels.font.size = Pt(9.0)
            val_axis.tick_labels.font.color.rgb = RGBColor(0x25, 0x63, 0xEB)

            price_vals = [round(float(v), 1) for v in monthly_df["平均單價"].tolist()]
            max_p = max(price_vals) if price_vals else 100.0
            min_p = min(price_vals) if price_vals else 0.0
            p_max_scale = round(max_p * 1.18, 1)
            p_min_scale = round(max(0.0, min_p * 0.72), 1)

            cats_xml = "".join(
                f'<c:pt idx="{i}"><c:v>{html.escape(str(ym))}</c:v></c:pt>'
                for i, ym in enumerate(monthly_df["交易年月"].astype(str).tolist())
            )
            vals_xml = "".join(
                f'<c:pt idx="{i}"><c:v>{v}</c:v></c:pt>'
                for i, v in enumerate(price_vals)
            )
            n_pts = len(price_vals)
            line_chart_xml = f"""
            <c:lineChart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"
                         xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
              <c:grouping val="standard"/>
              <c:varyColors val="0"/>
              <c:ser>
                <c:idx val="1"/>
                <c:order val="1"/>
                <c:tx><c:v>平均單價 (萬/坪)</c:v></c:tx>
                <c:spPr>
                  <a:ln w="31750" cap="rnd">
                    <a:solidFill><a:srgbClr val="E11D48"/></a:solidFill>
                  </a:ln>
                </c:spPr>
                <c:marker>
                  <c:symbol val="circle"/>
                  <c:size val="8"/>
                  <c:spPr>
                    <a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill>
                    <a:ln w="25400"><a:solidFill><a:srgbClr val="E11D48"/></a:solidFill></a:ln>
                  </c:spPr>
                </c:marker>
                <c:dLbls>
                  <c:numFmt formatCode="0.0" sourceLinked="0"/>
                  <c:txPr>
                    <a:bodyPr/><a:lstStyle/>
                    <a:p><a:pPr><a:defRPr sz="850" b="1"><a:solidFill><a:srgbClr val="E11D48"/></a:solidFill><a:ea typeface="Microsoft JhengHei"/></a:defRPr></a:pPr></a:p>
                  </c:txPr>
                  <c:dLblPos val="t"/>
                  <c:showLegendKey val="0"/><c:showVal val="1"/><c:showCatName val="0"/><c:showSerName val="0"/><c:showPercent val="0"/>
                </c:dLbls>
                <c:cat>
                  <c:strLit><c:ptCount val="{n_pts}"/>{cats_xml}</c:strLit>
                </c:cat>
                <c:val>
                  <c:numLit><c:formatCode>0.0</c:formatCode><c:ptCount val="{n_pts}"/>{vals_xml}</c:numLit>
                </c:val>
                <c:smooth val="1"/>
              </c:ser>
              <c:axId val="2001"/>
              <c:axId val="2002"/>
            </c:lineChart>
            """
            sec_cat_ax_xml = """
            <c:catAx xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"
                     xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
              <c:axId val="2001"/>
              <c:scaling><c:orientation val="minMax"/></c:scaling>
              <c:delete val="1"/>
              <c:axPos val="b"/>
              <c:crossAx val="2002"/>
              <c:crosses val="autoZero"/>
              <c:auto val="1"/>
              <c:lblAlgn val="ctr"/>
              <c:lblOffset val="100"/>
            </c:catAx>
            """
            sec_val_ax_xml = f"""
            <c:valAx xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"
                     xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
              <c:axId val="2002"/>
              <c:scaling>
                <c:orientation val="minMax"/>
                <c:max val="{p_max_scale}"/>
                <c:min val="{p_min_scale}"/>
              </c:scaling>
              <c:delete val="0"/>
              <c:axPos val="r"/>
              <c:numFmt formatCode="0.0" sourceLinked="0"/>
              <c:majorTickMark val="none"/>
              <c:tickLblPos val="nextTo"/>
              <c:txPr>
                <a:bodyPr/><a:lstStyle/>
                <a:p><a:pPr><a:defRPr sz="900"><a:solidFill><a:srgbClr val="E11D48"/></a:solidFill><a:ea typeface="Microsoft JhengHei"/></a:defRPr></a:pPr></a:p>
              </c:txPr>
              <c:crossAx val="2001"/>
              <c:crosses val="max"/>
              <c:crossBetween val="between"/>
            </c:valAx>
            """
            plot_area = chart._chartSpace.chart.plotArea
            plot_area.append(parse_xml(line_chart_xml))
            plot_area.append(parse_xml(sec_cat_ax_xml))
            plot_area.append(parse_xml(sec_val_ax_xml))

    # === 最後一頁：戶型結構與去化節奏 ===
    s3 = prs.slides.add_slide(blank)
    add_header(s3, case_name, "ABSORPTION & MIX")

    tbl_top, row_h, tbl_rows = Inches(1.48), Inches(0.45), 1
    if struct_df is not None and not struct_df.empty:
        sub_title = s3.shapes.add_textbox(Inches(0.50), Inches(1.06), Inches(12.33), Inches(0.36))
        stf3 = sub_title.text_frame
        stf3.vertical_anchor = MSO_ANCHOR.MIDDLE
        stf3.margin_left = stf3.margin_right = stf3.margin_top = stf3.margin_bottom = Inches(0)
        sp = stf3.paragraphs[0]
        sr = sp.add_run()
        sr.text = "戶型成交結構與均價總覽（單價不含車位｜總價含車位｜坪數扣車位）"
        sr.font.name = FONT_TITLE
        sr.font.size = Pt(15.0)
        sr.font.bold = True
        sr.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)

        n_data_rows = len(struct_df)
        has_total = case_df is not None and not case_df.empty
        tbl_rows = n_data_rows + 1 + (1 if has_total else 0)
        tbl_left = Inches(0.50)
        tbl_w = Inches(12.33)
        target_tbl_h = Inches(3.25)
        row_h = max(int(Inches(0.38)), min(int(Inches(0.68)), int(target_tbl_h / max(tbl_rows, 1))))
        tbl_s = s3.shapes.add_table(tbl_rows, 7, tbl_left, tbl_top, tbl_w, row_h * tbl_rows).table

        col_widths = [1.55, 2.50, 1.90, 1.90, 1.80, 1.34, 1.34]
        for idx_w, cw in enumerate(col_widths):
            tbl_s.columns[idx_w].width = Inches(cw)
        for ri in range(tbl_rows):
            _force_row_height_xml(tbl_s.rows[ri], row_h)

        headers = ["戶型分類", "佔比進度條", "平均單價\n(不含車位)", "平均總價\n(含車位)", "平均坪數\n(扣車位)", "成交筆數", "成交佔比"]
        for c_i, h_txt in enumerate(headers):
            _style_cell(tbl_s.cell(0, c_i), h_txt, size=10.8, bold=True, color="334155", bg="F8FAFC", pad_tb=0.025)
            _set_cell_borders(tbl_s.cell(0, c_i), top="CBD5E1", bottom="CBD5E1")

        max_pct = max(float(struct_df["佔比(%)"].max()), 1.0)
        bar_col_x = tbl_left + Inches(col_widths[0] + 0.16)
        bar_max_w = col_widths[1] - 0.32

        for r_i, (_, r) in enumerate(struct_df.iterrows(), start=1):
            rm = str(r["房型"])
            pct = float(r["佔比(%)"])
            row_bg = "FFFFFF" if r_i % 2 == 1 else "FCFCFD"
            vals = [
                (rm, True, "0F172A"),
                ("", False, "0F172A"),
                (f"{r['平均單價']:.1f} 萬/坪", True, "0F172A"),
                (f"{r['平均總價']:,.0f} 萬", False, "0F172A"),
                (f"{r['平均純建坪']:.1f} 坪", False, "0F172A"),
                (f"{int(r['成交戶數'])} 筆", False, "0F172A"),
                (f"{pct:.1f}%", True, "1E3A5F"),
            ]
            for ci, (txt, bld, clr) in enumerate(vals):
                _style_cell(tbl_s.cell(r_i, ci), txt, size=11.2, bold=bld, color=clr, bg=row_bg, pad_tb=0.02)
                _set_cell_borders(tbl_s.cell(r_i, ci), bottom="E2E8F0")

            bar_w = max(bar_max_w * (pct / max_pct), 0.10)
            bar_y = tbl_top + row_h * r_i + (row_h - Inches(0.16)) / 2
            _add_rect_bar(s3, bar_col_x, bar_y, Inches(bar_max_w), Inches(0.16), "F1F5F9")
            _add_rect_bar(s3, bar_col_x, bar_y, Inches(bar_w), Inches(0.16), "1E3A5F")

        if has_total:
            tr = n_data_rows + 1
            all_u = case_df["扣車位單價"].mean()
            all_t = case_df["總價(萬)"].mean()
            all_a = (case_df["建坪"] - case_df.get("車位坪", 0)).mean()
            tot_vals = [
                ("全案合計", "0F172A"),
                ("總平均", "475569"),
                (f"{all_u:.1f} 萬/坪", "B45309"),
                (f"{all_t:,.0f} 萬", "0F172A"),
                (f"{all_a:.1f} 坪", "0F172A"),
                (f"{len(case_df)} 筆", "0F172A"),
                ("100.0%", "0F172A"),
            ]
            for ci, (txt, clr) in enumerate(tot_vals):
                _style_cell(tbl_s.cell(tr, ci), txt, size=11.2, bold=True, color=clr, bg="F8FAFC", pad_tb=0.02)
                _set_cell_borders(tbl_s.cell(tr, ci), top="CBD5E1", bottom="CBD5E1")

    bottom_top = tbl_top + row_h * tbl_rows + Inches(0.16)
    bottom_h = Inches(7.28) - bottom_top

    left_x, left_w = Inches(0.50), Inches(5.35)
    sec_l = s3.shapes.add_textbox(left_x, bottom_top, left_w, Inches(0.32))
    ltf = sec_l.text_frame
    ltf.vertical_anchor = MSO_ANCHOR.MIDDLE
    ltf.margin_left = ltf.margin_right = ltf.margin_top = ltf.margin_bottom = Inches(0)
    lr = ltf.paragraphs[0].add_run()
    lr.text = "銷售節奏與去化洞察"
    lr.font.name = FONT_TITLE
    lr.font.size = Pt(13.0)
    lr.font.bold = True
    lr.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)

    _add_rect_bar(s3, left_x, bottom_top + Inches(0.34), left_w, bottom_h - Inches(0.34), "FFFFFF", line_hex="E2E8F0")
    _add_rect_bar(s3, left_x, bottom_top + Inches(0.34), left_w, Inches(0.05), "B89758")

    ibox = s3.shapes.add_textbox(left_x + Inches(0.20), bottom_top + Inches(0.46), left_w - Inches(0.40), bottom_h - Inches(0.56))
    itf = ibox.text_frame
    itf.word_wrap = True
    itf.vertical_anchor = MSO_ANCHOR.MIDDLE
    itf.margin_left = itf.margin_right = itf.margin_top = itf.margin_bottom = Inches(0)

    clean_insights = [
        re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(x))).strip()
        for x in (pacing_insights or [])
        if str(x).strip()
    ]
    ordered_items = []
    for kw in ("主力去化戶型", "單價梯度表現"):
        hit = next((x for x in clean_insights if kw in x), None)
        if hit:
            ordered_items.append(hit)

    for idx_i, txt in enumerate(ordered_items):
        p = itf.paragraphs[0] if idx_i == 0 else itf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        p.line_spacing = 1.38
        p.space_after = Pt(10)
        if "：" in txt:
            k_part, v_part = txt.split("：", 1)
            rk = p.add_run()
            rk.text = f"• {k_part}  "
            rk.font.name = FONT_CN
            rk.font.size = Pt(12.0)
            rk.font.bold = True
            rk.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)
            rv = p.add_run()
            rv.text = v_part
            rv.font.name = FONT_CN
            rv.font.size = Pt(10.8)
            rv.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)
        else:
            r = p.add_run()
            r.text = f"• {txt}"
            r.font.name = FONT_CN
            r.font.size = Pt(10.8)
            r.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

    right_x, right_w = Inches(6.05), Inches(6.78)
    sec_r = s3.shapes.add_textbox(right_x, bottom_top, right_w, Inches(0.32))
    rtf = sec_r.text_frame
    rtf.vertical_anchor = MSO_ANCHOR.MIDDLE
    rtf.margin_left = rtf.margin_right = rtf.margin_top = rtf.margin_bottom = Inches(0)
    rp_hdr = rtf.paragraphs[0]
    rr = rp_hdr.add_run()
    rr.text = "開案前 12 個月節奏"
    rr.font.name = FONT_TITLE
    rr.font.size = Pt(13.0)
    rr.font.bold = True
    rr.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)

    anchor_tag = period_rows[0].get("起算年月", "") if period_rows else ""
    if anchor_tag:
        rr_sub = rp_hdr.add_run()
        rr_sub.text = f"    自 {anchor_tag} 首筆實登起算"
        rr_sub.font.name = FONT_CN
        rr_sub.font.size = Pt(9.2)
        rr_sub.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    if period_rows:
        cw = (right_w - Inches(0.16)) / 2
        ch = (bottom_h - Inches(0.42)) / 2
        accent_colors = ["B89758", "1E3A5F", "334155", "0F172A"]
        for i, pr in enumerate(period_rows[:4]):
            col_i, row_i = i % 2, i // 2
            cx = right_x + col_i * (cw + Inches(0.16))
            cy = bottom_top + Inches(0.34) + row_i * (ch + Inches(0.08))
            _add_rect_bar(s3, cx, cy, cw, ch, "FFFFFF", line_hex="E2E8F0")
            _add_rect_bar(s3, cx, cy, Inches(0.055), ch, accent_colors[i % len(accent_colors)])

            box = s3.shapes.add_textbox(cx + Inches(0.16), cy + Inches(0.06), cw - Inches(0.24), ch - Inches(0.12))
            tf = box.text_frame
            tf.word_wrap = True
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)

            p0 = tf.paragraphs[0]
            p0.space_after = Pt(2)
            r0 = p0.add_run()
            r0.text = f"{pr.get('期間', '')}  "
            r0.font.name = FONT_CN
            r0.font.size = Pt(11.0)
            r0.font.bold = True
            r0.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)
            r0s = p0.add_run()
            r0s.text = str(pr.get("平均單價(萬/坪)", "-"))
            r0s.font.name = FONT_CN
            r0s.font.size = Pt(13.5)
            r0s.font.bold = True
            r0s.font.color.rgb = RGBColor(0xB4, 0x53, 0x09)
            if pr.get("區間"):
                r0d = p0.add_run()
                r0d.text = f"  ({pr.get('區間')})"
                r0d.font.name = FONT_CN
                r0d.font.size = Pt(8.2)
                r0d.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

            p1 = tf.add_paragraph()
            p1.line_spacing = 1.24
            r1 = p1.add_run()
            r1.text = (
                f"{pr.get('狀態', '-')}｜成交 {pr.get('成交筆數', '-')} 筆\n"
                f"去化分析：{pr.get('去化分析', '-')}\n"
                f"平均樓層：{pr.get('平均樓層', '-')}"
            )
            r1.font.name = FONT_CN
            r1.font.size = Pt(8.0)
            r1.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    return len(prs.slides) - start_slides


def export_3slide_pptx(
    case_name,
    spec_lines,
    features_text,
    perspective_path,
    floorplan_path,
    struct_df,
    period_rows,
    matrix_df,
    unit_area_row=None,
    avg_price_row=None,
    total_cnt=0,
    avg_unit=0.0,
    latest_roc_yr=115,
    case_df=None,
    pacing_insights=None,
    fp_info=None,
):
    if not PPTX_AVAILABLE:
        return None
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    append_case_slides_to_prs(
        prs,
        case_name,
        spec_lines,
        features_text,
        perspective_path,
        floorplan_path,
        struct_df,
        period_rows,
        matrix_df,
        unit_area_row=unit_area_row,
        avg_price_row=avg_price_row,
        total_cnt=total_cnt,
        avg_unit=avg_unit,
        latest_roc_yr=latest_roc_yr,
        case_df=case_df,
        pacing_insights=pacing_insights,
        fp_info=fp_info,
    )
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def build_unit_type_summary(case_df):
    if case_df.empty or "格局" not in case_df.columns:
        return pd.DataFrame()
    tmp = case_df.copy()
    tmp["房型"] = extract_room_label(tmp["格局"], tmp["主要用途"] if "主要用途" in tmp.columns else None)
    tmp = tmp[tmp["房型"] != ""].copy()
    if tmp.empty:
        return pd.DataFrame()
    tmp["純建坪"] = tmp["建坪"] - tmp.get("車位坪", 0)
    total_cnt = len(tmp)
    grp = tmp.groupby("房型", as_index=False).agg(
        成交戶數=("門牌", "count"),
        平均純建坪=("純建坪", "mean"),
        平均單價=("扣車位單價", "mean"),
        平均總價=("總價(萬)", "mean"),
    )

    grp["_sort"] = grp["房型"].apply(_room_sort_key)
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
        rows_html.append(
            f"<tr>"
            f'<td style="background:{bg};font-weight:800;width:13%;">{rm}</td>'
            f'<td style="width:20%;"><div class="bar-track"><div class="bar-fill" style="width:{bar_w:.1f}%;"></div></div></td>'
            f'<td style="width:15%;">{r["平均單價"]:.1f} 萬/坪</td>'
            f'<td style="width:15%;">{r["平均總價"]:,.0f} 萬</td>'
            f'<td style="width:15%;">{r["平均純建坪"]:.1f} 坪</td>'
            f'<td style="width:11%;">{int(r["成交戶數"])} 筆</td>'
            f'<td style="width:11%;color:#475569;font-weight:700;">{pct:.1f}%</td>'
            f"</tr>"
        )
    rows_html.append(
        f'<tr class="total-row">'
        f'<td colspan="2">全案合計 / 總平均</td>'
        f"<td>{all_avg_u:.1f} 萬/坪</td>"
        f"<td>{all_avg_t:,.0f} 萬</td>"
        f"<td>{all_net_a:.1f} 坪</td>"
        f"<td>{total_cnt} 筆</td>"
        f"<td>100.0%</td>"
        f"</tr>"
    )
    return (
        '<div class="struct-card">'
        '<div class="struct-title">戶型成交結構與均價總覽（平均單價不含車位｜平均總價含車位｜平均坪數扣車位）</div>'
        '<table class="struct-table"><thead><tr>'
        "<th>戶型分類</th><th>佔比進度條</th><th>平均單價<br>(不含車位)</th>"
        "<th>平均總價<br>(含車位)</th><th>平均坪數<br>(扣車位)</th><th>成交筆數</th><th>成交佔比</th>"
        "</tr></thead><tbody>"
        + "".join(rows_html)
        + "</tbody></table></div>"
    )


def analyze_sales_pacing(case_df, unit_summary_df):
    """僅保留：主力去化戶型、單價梯度表現。"""
    if case_df.empty or len(case_df) < 3:
        return []
    insights = []
    if not unit_summary_df.empty:
        top_row = unit_summary_df.sort_values("成交戶數", ascending=False).iloc[0]
        insights.append(
            f"<b>主力去化戶型</b>：以 <b>{top_row['房型']}</b>（均 {top_row['平均純建坪']:.1f} 坪、總價均 {top_row['平均總價']:,.0f} 萬）為主力，"
            f"佔全案成交 <b>{top_row['佔比(%)']:.1f}%</b>（{int(top_row['成交戶數'])} 筆）。"
        )
    if len(unit_summary_df) >= 2:
        hi_u = unit_summary_df.sort_values("平均單價", ascending=False).iloc[0]
        lo_u = unit_summary_df.sort_values("平均單價", ascending=True).iloc[0]
        diff_u = hi_u["平均單價"] - lo_u["平均單價"]
        if diff_u >= 1.0:
            insights.append(
                f"<b>單價梯度表現</b>：<b>{hi_u['房型']}</b> 單價最高（均 {hi_u['平均單價']:.1f} 萬/坪），"
                f"較 <b>{lo_u['房型']}</b>（均 {lo_u['平均單價']:.1f} 萬/坪）高出 <b>{diff_u:.1f} 萬/坪</b>。"
            )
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
    x_mean = sum(xs) / len(xs)
    y_mean = sum(ys) / len(ys)
    denom = sum((x - x_mean) ** 2 for x in xs)
    slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys)) / denom if denom > 0 else 0.0
    q25, q75 = tmp["樓層數"].quantile([0.25, 0.75]).tolist()
    low_avg = tmp[tmp["樓層數"] <= q25]["扣車位單價"].mean()
    high_avg = tmp[tmp["樓層數"] >= q75]["扣車位單價"].mean()
    spread_pct = ((high_avg / low_avg - 1) * 100) if (pd.notna(low_avg) and low_avg > 0) else 0.0
    return {
        "slope": round(slope, 2),
        "low_avg": round(low_avg, 2) if pd.notna(low_avg) else 0.0,
        "high_avg": round(high_avg, 2) if pd.notna(high_avg) else 0.0,
        "spread_pct": round(spread_pct, 1),
        "low_floor": int(q25),
        "high_floor": int(q75),
    }


def calc_absorption(case_df, backup_spec):
    out = {}
    if backup_spec and backup_spec.get("棟戶規劃"):
        m = re.search(r"(\d+)", str(backup_spec["棟戶規劃"]))
        if m:
            total_u = int(m.group(1))
            if total_u > 0:
                disclosed = len(case_df)
                out["total_units"] = total_u
                out["absorption_rate"] = min(round(disclosed / total_u * 100, 1), 100.0)
                out["remaining_units"] = max(total_u - disclosed, 0)
    return out


def save_and_diff_snapshot(combined_df):
    prev = load_json_cache(SNAPSHOT_FILE)
    cur_cases = sorted(combined_df["建案名稱"].dropna().unique().tolist())
    cur = {
        "updated_at": now_tw().strftime("%Y-%m-%d %H:%M"),
        "total_rows": int(len(combined_df)),
        "presale_rows": int((combined_df["交易類型"] == "預售").sum()),
        "resale_rows": int((combined_df["交易類型"] == "成屋").sum()),
        "case_count": len(cur_cases),
        "cases": cur_cases,
    }
    diff_msg = ""
    if prev and "total_rows" in prev:
        d_rows = cur["total_rows"] - int(prev.get("total_rows", 0))
        d_pre = cur["presale_rows"] - int(prev.get("presale_rows", 0))
        d_res = cur["resale_rows"] - int(prev.get("resale_rows", 0))
        new_cases = sorted(list(set(cur_cases) - set(prev.get("cases", []))))
        diff_msg = (
            f"較前次同步（{prev.get('updated_at', '-')}）：總筆數 {d_rows:+d}（預售 {d_pre:+d} / 成屋 {d_res:+d}），"
            f"新增建案 {len(new_cases)} 個"
        )
        if new_cases:
            diff_msg += f"（例：{'、'.join(new_cases[:5])}）"
    save_json_cache(SNAPSHOT_FILE, cur)
    sb_insert_row("sync_snapshots", {"snapshot": cur})
    return diff_msg


def auto_fill_spec_with_search(case_name, dist, lic_no="", builder="", base_loc=""):
    """三層自動補齊：新北市/北市建照直查 -> 聯網搜尋公開規格 -> Gemini/OpenAI/零Key正則結構化萃取。"""
    try:
        _gk = st.secrets.get("GEMINI_API_KEY", "")
        if _gk and not os.environ.get("GEMINI_API_KEY"):
            os.environ["GEMINI_API_KEY"] = str(_gk)
    except Exception:
        pass
    spec_found, src_note = enrich_case_basic_info(
        case_name=case_name,
        district=dist,
        license_no=lic_no,
        builder=builder,
        land_no=base_loc,
    )
    if spec_found:
        return spec_found, None
    if client:
        try:
            prompt = (
                f"請查詢台灣建案「{case_name}」（位於 {dist}，建照線索：{lic_no}，建商：{builder}）的公開規格，"
                "只回傳合法 JSON 物件（查不到填空字串）："
                '{"建照/使照號碼":"","投資興建":"","基地位置":"","使用分區":"","基地面積":"","建築設計":"","營造公司":"","房屋結構":"","樓層規劃":"","棟戶規劃":"","坪數規劃":"","公設比":"","完工日期":"","個案特色":""}'
            )
            res = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config=types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())]),
            )
            raw = re.sub(r"^```json\s*|\s*```$", "", res.text.strip(), flags=re.MULTILINE).strip()
            return json.loads(raw), None
        except Exception as e:
            return None, str(e)
    return None, f"聯網查詢未找到新增公開資料（{src_note}）。"


def ensure_case_enriched_for_export(
    norm_case_key, clean_case_query, district, spec_overrides, force=False,
    lic_no="", builder="", base_loc="",
):
    if not norm_case_key:
        return spec_overrides, []

    session_seen = st.session_state.setdefault("auto_enriched_cases", set())
    messages = []
    cur_ov = dict(spec_overrides.get(norm_case_key, {}))
    need_spec = force or (
        norm_case_key not in session_seen
        and not any(str(cur_ov.get(k, "")).strip() for k in ("使用分區", "基地面積", "建築設計", "營造公司", "個案特色"))
    )
    if not need_spec:
        return spec_overrides, messages

    if _in_gemini_cooldown() and not force:
        remain = int(st.session_state["gemini_cooldown_until"] - time.time())
        messages.append(f"Gemini 額度冷卻中（約剩 {remain} 秒），已先以現有實登／建照／快取輸出。")
        return spec_overrides, messages

    session_seen.add(norm_case_key)
    found, err = auto_fill_spec_with_search(clean_case_query, district, lic_no=lic_no, builder=builder, base_loc=base_loc)
    if err:
        if "429" in err or "RESOURCE_EXHAUSTED" in err:
            _set_gemini_cooldown()
            messages.append("Gemini 免費額度達上限（429），已暫停自動補齊並改用既有資料輸出。")
        else:
            messages.append(f"自動補齊規格略過：{err}")
    elif found:
        for k, v in found.items():
            if v and (force or not str(cur_ov.get(k, "")).strip()):
                cur_ov[k] = str(v).strip()
        spec_overrides[norm_case_key] = cur_ov
        save_json_with_supabase(SPEC_OVERRIDE_FILE, spec_overrides, "case_spec_overrides", "case_key", "payload")
        persist_enriched_spec_to_supabase(SUPABASE_PROJECT_URL, SUPABASE_SERVICE_KEY or SUPABASE_ANON_KEY, norm_case_key, cur_ov)
        messages.append("已透過建照直查＋聯網 AI 補齊建案基本資料並永久同步至 Supabase！")
    return spec_overrides, messages


def clean_land_no_for_geo(raw_land: str) -> str:
    s = str(raw_land or "").strip().translate(_FULL_TO_HALF)
    s = re.sub(r"[（(].*?[）)]", "", s)
    s = s.split("、")[0].split(",")[0].split("；")[0].strip()
    s = re.sub(r"地號$", "", s).strip()
    return s


def _normalize_addr_for_geo(addr):
    s = str(addr).strip().translate(_FULL_TO_HALF)
    s = re.sub(r"\d+\s*[樓Ff層].*$", "", s)
    s = re.sub(r"之\d+", "", s)
    s = re.sub(r"\(.*?\)|（.*?）", "", s).strip()
    if "與" in s and ("路" in s or "街" in s or "大道" in s):
        s = s.split("與")[0].strip()
    return s


def _in_taipei_bounds(lat, lon):
    return (24.65 <= lat <= 25.32) and (121.25 <= lon <= 122.05)


def _geocode_arcgis_tw(query):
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
                loc = cands[0].get("location") or {}
                lat, lon = float(loc.get("y", 0)), float(loc.get("x", 0))
                if _in_taipei_bounds(lat, lon):
                    return [lat, lon]
    except Exception:
        pass
    return None


def geocode_address(addr, dist, geo_map, fallback_case_name="", land_no="", force_refresh=False):
    """四層精準定位：手動釘選 → 國土測繪中心 176351 地號 → 實登門牌（NLSC/ArcGIS/Nominatim）→ 案名保底，並雙向同步 Supabase case_geo_cache。"""
    norm_case = normalize_case_name(fallback_case_name)
    rec = resolve_case_location(
        case_key=norm_case or str(addr or ""),
        district=str(dist or ""),
        land_no=str(land_no or ""),
        doorplate=str(addr or ""),
        geo_cache=geo_map,
        dist_centers=DIST_CENTERS,
        on_save=save_cloud_geo_record,
        force_refresh=force_refresh,
    )
    if rec and _geo_in_taipei_bounds(rec.get("lat", 0), rec.get("lon", 0)):
        return [rec["lat"], rec["lon"]], rec.get("source", "unknown")
    return None, "miss"


def get_price_color(price, q1, q2, q3):
    if price >= q3:
        return "#DC2626"
    if price >= q2:
        return "#D97706"
    if price >= q1:
        return "#2563EB"
    return "#16A34A"


def fetch_presale_backup_176351():
    try:
        resp = requests.get(MOI_176351_ZIP_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
        if resp.status_code != 200 or len(resp.content) < 500 or resp.content[:2] != b"PK":
            return pd.DataFrame(), f"HTTP {resp.status_code}/非ZIP"
        z = zipfile.ZipFile(io.BytesIO(resp.content))
        csv_names = [n for n in z.namelist() if n.lower().endswith(".csv")]
        frames = []
        for name in csv_names:
            with z.open(name) as f:
                raw = f.read()
            for enc in ("utf-8-sig", "cp950", "big5"):
                try:
                    tmp = pd.read_csv(io.BytesIO(raw), encoding=enc, engine="python", on_bad_lines="skip")
                    if not tmp.empty and len(tmp.columns) >= 2:
                        tmp["來源檔"] = name
                        frames.append(tmp)
                        break
                except Exception:
                    continue
        if not frames:
            return pd.DataFrame(), "ZIP 內無可解析 CSV"
        merged = pd.concat(frames, ignore_index=True)

        # 不再硬鎖雙北縣市欄，保留完整備查資料避免因欄名差異變成 0 筆
        try:
            merged.to_pickle(PRESALE_BACKUP_CACHE)
        except Exception:
            pass
        return merged, f"OK ({len(csv_names)} 檔, 共 {len(merged)} 筆)"
    except Exception as e:
        return pd.DataFrame(), f"{type(e).__name__}: {str(e)[:50]}"


def _build_176351_case_key(city, district, case_name, land_no=""):
    raw = f"{(city or '').strip()}|{(district or '').strip()}|{re.sub(r'\s+', '', case_name or '')}|{(land_no or '').strip()}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def sync_176351_df_to_supabase(backup_df: pd.DataFrame, batch_size: int = 300):
    """分批 upsert 176351 預售建案備查資料至 Supabase presale_backup_176351。"""
    write_key = SUPABASE_SERVICE_ROLE_KEY or SUPABASE_KEY
    if backup_df is None or backup_df.empty or not SUPABASE_REST_URL or not write_key:
        return False, 0, "缺少資料或 Supabase 寫入金鑰"

    name_col = next((c for c in backup_df.columns if any(k in str(c) for k in ("建案名稱", "案名", "名稱"))), None)
    if not name_col:
        return False, 0, "找不到建案名稱欄位"

    def _pick_val(row, *kws, exclude=()):
        for c in backup_df.columns:
            cs = str(c)
            if any(ex in cs for ex in exclude):
                continue
            if any(k in cs for k in kws):
                v = row.get(c, "")
                if pd.notna(v):
                    vs = str(v).strip()
                    if vs and vs.lower() != "nan":
                        return vs
        return ""

    total_raw = len(backup_df)
    valid_name_cnt = 0
    empty_key_parts = 0
    records_by_key = {}

    for _, r in backup_df.iterrows():
        case_name = str(r.get(name_col, "") or "").strip()
        if not case_name or case_name.lower() == "nan":
            continue
        valid_name_cnt += 1

        city = _pick_val(r, "縣市", "直轄市").replace("臺", "台")
        dist = _pick_val(r, "鄉鎮市區", "行政區")
        land_no = _pick_val(r, "坐落基地", "基地坐落", "座落基地", "地號")
        if not city or not dist or not land_no:
            empty_key_parts += 1

        ck = _build_176351_case_key(city, dist, case_name, land_no)
        records_by_key[ck] = {
            "case_key": ck,
            "city": city,
            "district": dist,
            "case_name": case_name,
            "land_no": land_no,
            "license_no": format_license_no(_pick_val(r, "建造執照", "使用執照", "執照號碼", exclude=("日期", "核發", "核准", "領照"))),
            "builder": strip_owner_name(_pick_val(r, "起造人", "投資興建", "建設")),
            "contractor": _pick_val(r, "承造人", "營造公司", "營造"),
            "architect": _pick_val(r, "設計人", "建築設計", "建築師"),
            "site_area": format_site_area_ping(_pick_val(r, "基地面積", "面積")),
            "floors": _pick_val(r, "地上層數", "樓層", exclude=("日期",)),
            "total_units": _pick_val(r, "層棟戶數", "棟戶數", "戶數", "棟戶"),
            "structure": _pick_val(r, "主要建材", "構造種類", "房屋結構"),
            "zoning": _pick_val(r, "使用分區", "都市計畫", "分區"),
            "source_updated_at": _pick_val(r, "更新日期", "備查日期", "申報日期"),
            "raw_payload": {str(k): (None if pd.isna(v) else str(v)) for k, v in r.to_dict().items()},
        }

    records = list(records_by_key.values())
    st.caption(
        f"🔎 176351 流失追蹤：原始 {total_raw:,} 筆 → 有案名 {valid_name_cnt:,} 筆"
        f"（缺縣市/區/地號 {empty_key_parts:,} 筆）→ case_key 去重後 {len(records):,} 筆"
    )
    if not records:
        return False, 0, "沒有可同步的 176351 資料"

    pushed = 0
    url = f"{SUPABASE_REST_URL}/presale_backup_176351?on_conflict=case_key"
    headers = _sb_write_headers("resolution=merge-duplicates,return=minimal")
    for i in range(0, len(records), batch_size):
        chunk = records[i : i + batch_size]
        resp = requests.post(url, headers=headers, json=chunk, timeout=30)
        if resp.status_code not in (200, 201, 204):
            return False, pushed, f"HTTP {resp.status_code}: {resp.text[:200]}"
        pushed += len(chunk)
    return True, pushed, f"已同步 {pushed} 筆至 presale_backup_176351"


@st.cache_data(ttl=900, show_spinner=False)
def load_supabase_176351_df(max_pages: int = 30) -> pd.DataFrame:
    """從 Supabase presale_backup_176351 讀取備查資料，失敗時退回本機快取。"""
    if SUPABASE_REST_URL and SUPABASE_KEY:
        all_rows, offset, limit = [], 0, 1000
        try:
            for _ in range(max_pages):
                headers = _sb_headers()
                headers["Range-Unit"] = "items"
                headers["Range"] = f"{offset}-{offset + limit - 1}"
                resp = requests.get(
                    f"{SUPABASE_REST_URL}/presale_backup_176351",
                    params={
                        "select": "case_key,city,district,case_name,land_no,license_no,builder,contractor,architect,site_area,floors,total_units,structure,zoning,source_updated_at,updated_at",
                        "order": "case_key.asc",
                    },
                    headers=headers,
                    timeout=20,
                )
                if resp.status_code not in (200, 206):
                    break
                batch = resp.json() or []
                if not batch:
                    break
                all_rows.extend(batch)
                if len(batch) < limit:
                    break
                offset += limit
            if all_rows:
                df_sb = pd.DataFrame(all_rows).rename(
                    columns={
                        "city": "縣市",
                        "district": "鄉鎮市區",
                        "case_name": "建案名稱",
                        "land_no": "坐落基地",
                        "license_no": "建造執照",
                        "builder": "起造人",
                        "contractor": "承造人",
                        "architect": "設計人",
                        "site_area": "基地面積",
                        "floors": "地上層數",
                        "total_units": "層棟戶數",
                        "structure": "主要建材",
                        "zoning": "使用分區",
                        "source_updated_at": "更新日期",
                    }
                )
                try:
                    df_sb.to_pickle(PRESALE_BACKUP_CACHE)
                except Exception:
                    pass
                return df_sb
        except Exception:
            pass

    if os.path.exists(PRESALE_BACKUP_CACHE):
        try:
            return pd.read_pickle(PRESALE_BACKUP_CACHE)
        except Exception:
            pass
    return pd.DataFrame()


def lookup_176351_spec(backup_df, case_name, dist):
    if backup_df is None or backup_df.empty:
        return {}
    name_cols = [c for c in backup_df.columns if any(k in str(c) for k in ("建案名稱", "案名", "名稱"))]
    if not name_cols:
        return {}
    nc = name_cols[0]
    norm_target = normalize_case_name(case_name)
    series_norm = backup_df[nc].astype(str).apply(normalize_case_name)
    hits = backup_df[series_norm == norm_target]
    if hits.empty:
        hits = backup_df[series_norm.str.contains(re.escape(norm_target), na=False)]
    if hits.empty:
        return {}
    if dist:
        dist_short = str(dist).replace("台北市", "").replace("臺北市", "").replace("新北市", "").strip()
        dist_cols = [c for c in backup_df.columns if any(k in str(c) for k in ("鄉鎮市區", "行政區", "縣市"))]
        if dist_short and dist_cols:
            sub = hits[hits[dist_cols[0]].astype(str).str.contains(dist_short, na=False)]
            if not sub.empty:
                hits = sub
    row = hits.iloc[0]

    def pick(*kws, exclude=()):
        for c in backup_df.columns:
            cs = str(c)
            if any(ex in cs for ex in exclude):
                continue
            if any(k in cs for k in kws):
                v = str(row.get(c, "")).strip()
                if v and v.lower() != "nan":
                    return v
        return ""

    lic_raw = pick("建造執照", "使用執照", "執照號碼", exclude=("日期", "核發", "核准", "領照"))
    units_raw = pick("層棟戶數", "棟戶數", "戶數", "棟戶")
    if units_raw and (re.fullmatch(r"\d+", units_raw) or ("戶" not in units_raw and re.search(r"\d+", units_raw))):
        units_raw = f"{units_raw}戶"
    struct_raw = pick("主要建材", "構造種類", "房屋結構")
    town_raw = pick("鄉鎮市區", "行政區")
    land_raw = pick("坐落基地", "基地坐落", "座落基地", "地號")
    city_prefix = "台北市" if ("台北" in str(dist) or "臺北" in str(dist)) else "新北市"
    full_dist = (
        town_raw
        if ("市" in town_raw and ("北" in town_raw or "臺北" in town_raw))
        else f"{city_prefix}{town_raw}".strip()
    )
    base_loc = f"{full_dist} {land_raw}".strip() if (full_dist or land_raw) else town_raw

    out = {
        "建照/使照號碼": format_license_no(lic_raw),
        "投資興建": strip_owner_name(pick("起造人", "投資興建", "建設")),
        "行政區": full_dist,
        "地號": land_raw,
        "基地位置": base_loc,
        "棟戶規劃": units_raw,
        "房屋結構": struct_raw,
        "樓層規劃": format_floor_plan(pick("地上層數", "樓層", exclude=("日期",)), pick("地下層數")),
        "使用分區": pick("使用分區", "都市計畫", "分區"),
        "基地面積": format_site_area_ping(pick("基地面積", "面積")),
        "建築設計": pick("建築設計", "設計人", "建築師"),
        "營造公司": pick("營造公司", "承造人", "營造"),
    }
    return {k: v for k, v in out.items() if v}


def _normalize_license_row(rec, force_kind=""):
    usage_lic = format_license_no(
        rec.get("usage_license_number") or rec.get("使照號碼") or rec.get("使用執照號碼") or rec.get("use_license_no") or ""
    )
    build_lic = format_license_no(
        rec.get("license_number") or rec.get("執照號碼") or rec.get("建照號碼") or rec.get("建造執照號碼") or rec.get("build_license_no") or ""
    )
    lic_no = usage_lic or build_lic
    if not lic_no:
        return None

    m_yr = re.match(r"^(\d{2,3})", lic_no)
    if m_yr and int(m_yr.group(1)) < 110:
        return None

    if force_kind in ("建照", "使照"):
        lic_type = force_kind
    elif "使" in lic_no or usage_lic:
        lic_type = "使照"
    elif "建" in lic_no:
        lic_type = "建照"
    else:
        lic_type = "執照"

    above_f = rec.get("number_of_stories") or rec.get("地上層數") or rec.get("層數") or rec.get("樓層概要") or ""
    below_f = rec.get("地下層數") or rec.get("地下層數_層") or rec.get("basement_floors") or ""
    raw_area = (
        rec.get("site_area") or rec.get("基地面積") or rec.get("基地面積平方公尺") or rec.get("area") or ""
    )
    orig_build_lic = format_license_no(
        rec.get("原建造執照號碼") or rec.get("建造執照號碼") or rec.get("建照號碼") or ""
    )
    return {
        "license_number": lic_no,
        "orig_build_license": orig_build_lic,
        "lic_type": lic_type,
        "issue_date": rec.get("completion_date") or rec.get("date_licensing") or rec.get("發照日期") or rec.get("竣工日期") or rec.get("領照日期") or "",
        "proprietor": strip_owner_name(rec.get("proprietor") or rec.get("起造人") or rec.get("起造人名稱") or ""),
        "architect": rec.get("architect") or rec.get("建築師") or rec.get("設計人") or rec.get("建築師事務所") or "",
        "contractor": rec.get("contractor") or rec.get("營造公司") or rec.get("承造人") or rec.get("營造廠") or "",
        "structure": rec.get("structure") or rec.get("構造種類") or rec.get("房屋結構") or "",
        "land_use_zoning": rec.get("land_use_zoning") or rec.get("使用分區") or rec.get("都市計畫使用分區") or "",
        "site_area": format_site_area_ping(raw_area),
        "unit_count": rec.get("unit_count") or rec.get("戶數") or rec.get("住宅戶數") or "",
        "building_site": rec.get("building_site") or rec.get("建築地點") or rec.get("門牌") or rec.get("基地坐落") or "",
        "completion_date": rec.get("completion_date") or rec.get("竣工日期") or rec.get("領照日期") or (rec.get("date_licensing") if lic_type == "使照" else "") or "",
        "number_of_stories": above_f,
        "floor_plan": format_floor_plan(above_f, below_f),
        "height": rec.get("height") or rec.get("建築物高度") or "",
        "floor_area": rec.get("floor_area") or rec.get("總樓地板面積") or "",
        "coverage_far": rec.get("coverage_far") or rec.get("建蔽率/容積率") or "",
        "parking_count": rec.get("parking_count") or rec.get("停車位數") or "",
        "cost": rec.get("cost") or rec.get("工程造價") or "",
    }


def _fetch_ntpc_csv_pages(base_url, page_size=1000, max_pages=15):
    frames = []
    with requests.Session() as s:
        s.headers.update({"User-Agent": "Mozilla/5.0"})
        for page in range(max_pages):
            try:
                resp = s.get(f"{base_url}?page={page}&size={page_size}", timeout=30)
                if resp.status_code != 200 or not resp.text.strip():
                    break
                df_p = pd.read_csv(io.StringIO(resp.text))
                if df_p.empty:
                    break
                frames.append(df_p)
                if len(df_p) < page_size:
                    break
            except Exception:
                break
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def fetch_ntpc_licenses(existing_df=None):
    rows_by_lic = {}
    if existing_df is not None and not existing_df.empty and "license_number" in existing_df.columns:
        for _, r in existing_df.iterrows():
            k = str(r.get("license_number", "")).strip()
            if k:
                rows_by_lic[k] = r.to_dict()

    df_stub = _fetch_ntpc_csv_pages(NTPC_USE_LICENSE_CSV, page_size=1000, max_pages=15)
    df_zone = _fetch_ntpc_csv_pages(NTPC_ZONING_CSV, page_size=1000, max_pages=8)

    zone_map = {}
    if not df_zone.empty:
        df_zone.columns = [str(c).strip() for c in df_zone.columns]
        z_lic_col = next((c for c in df_zone.columns if "執照" in c or "license" in c.lower()), None)
        z_col = next((c for c in df_zone.columns if "分區" in c or "zoning" in c.lower()), None)
        if z_lic_col and z_col:
            for _, zr in df_zone.iterrows():
                lk = format_license_no(zr.get(z_lic_col, ""))
                zv = str(zr.get(z_col, "")).strip()
                if lk and zv and zv.lower() != "nan":
                    zone_map[lk] = zv

    if not df_stub.empty:
        df_stub.columns = [str(c).strip() for c in df_stub.columns]
        for _, r in df_stub.iterrows():
            norm = _normalize_license_row(r.to_dict())
            if norm:
                if not norm.get("land_use_zoning") and norm["license_number"] in zone_map:
                    norm["land_use_zoning"] = zone_map[norm["license_number"]]
                rows_by_lic[norm["license_number"]] = norm

    df_lic = pd.DataFrame(list(rows_by_lic.values()))
    if not df_lic.empty:
        df_lic = df_lic.drop_duplicates(subset=["license_number"])
        try:
            df_lic.to_pickle(NTPC_LIC_CACHE)
        except Exception:
            pass
    return df_lic


def fetch_tpe_licenses(existing_df=None):
    rows_by_lic = {}
    if existing_df is not None and not existing_df.empty and "license_number" in existing_df.columns:
        for _, r in existing_df.iterrows():
            k = str(r.get("license_number", "")).strip()
            if k:
                rows_by_lic[k] = r.to_dict()

    headers = {"User-Agent": "Mozilla/5.0"}
    for _label, url in TPE_LIC_URLS:
        try:
            resp = requests.get(url, headers=headers, timeout=45)
            if resp.status_code != 200 or len(resp.content) < 500:
                continue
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
        df_tpe = df_tpe.drop_duplicates(subset=["license_number"])
        try:
            df_tpe.to_pickle(TPE_LIC_CACHE)
        except Exception:
            pass
    return df_tpe


def split_build_use_dfs(lic_df):
    if lic_df is None or lic_df.empty or "lic_type" not in lic_df.columns:
        return pd.DataFrame(), pd.DataFrame()
    build_df = lic_df[lic_df["lic_type"] == "建照"].copy()
    use_df = lic_df[lic_df["lic_type"] == "使照"].copy()
    return build_df, use_df


def match_license(case_name, district, addr, target_floor, lic_df, lic_map, manual_meta=None, deal_mode="預售"):
    norm_case = normalize_case_name(case_name)
    saved_no = lic_map.get(norm_case) or lic_map.get(case_name)

    build_df, use_df = split_build_use_dfs(lic_df)
    preferred_df = build_df if deal_mode == "預售" else use_df
    search_pool = [d for d in (preferred_df, lic_df) if d is not None and not d.empty]

    if saved_no:
        for pool in search_pool:
            exact = pool[pool["license_number"].astype(str) == str(saved_no)]
            if len(exact) > 0:
                return exact.iloc[0].to_dict(), exact, "locked"
            if "orig_build_license" in pool.columns:
                orig_hit = pool[pool["orig_build_license"].astype(str) == str(saved_no)]
                if len(orig_hit) > 0:
                    return orig_hit.iloc[0].to_dict(), orig_hit, "orig_locked"

    if manual_meta and norm_case in manual_meta:
        m_rec = dict(manual_meta[norm_case])
        if m_rec.get("license_number"):
            return m_rec, pd.DataFrame([m_rec]), "manual_locked"

    if lic_df is None or lic_df.empty:
        return None, pd.DataFrame(), "no_data"
    if not addr:
        return None, pd.DataFrame(), "no_addr"

    dist_short = re.sub(r"^(新北市|台北市|臺北市)", "", str(district or "")).strip()
    m_road = re.search(r"([^\s市縣區鄉鎮]{2,8}(?:路|街|大道|段|重劃區))", str(addr))
    if not m_road:
        return None, pd.DataFrame(), "no_keyword"
    kw = m_road.group(1)

    base_pool = preferred_df if not preferred_df.empty else lic_df
    cand = base_pool[base_pool["building_site"].astype(str).str.contains(re.escape(kw), na=False)]
    if dist_short:
        cand_dist = cand[cand["building_site"].astype(str).str.contains(re.escape(dist_short), na=False)]
        if not cand_dist.empty:
            cand = cand_dist
    if cand.empty:
        return None, pd.DataFrame(), "not_found"

    if target_floor > 0 and "number_of_stories" in cand.columns:
        cand_f = cand[cand["number_of_stories"].apply(parse_floor_num) == target_floor]
        if len(cand_f) == 1:
            return cand_f.iloc[0].to_dict(), cand_f, "auto_exact"
        if len(cand_f) > 1:
            return cand_f.iloc[0].to_dict(), cand_f, "multi"

    if len(cand) == 1:
        return cand.iloc[0].to_dict(), cand, "auto_road"

    return cand.iloc[0].to_dict(), cand.head(15), "multi"


@st.cache_data(ttl=600)
def fetch_real_estate_news(query, max_items=15):
    if not query or not str(query).strip():
        return []
    url = (
        f"https://news.google.com/rss/search?q={urllib.parse.quote(str(query).strip())}"
        "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    )
    try:
        resp = requests.get(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept-Language": "zh-TW,zh;q=0.9",
            },
            timeout=15,
        )
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        items = []
        for item in root.findall("./channel/item")[:max_items]:
            title = html.unescape((item.findtext("title") or "").strip())
            link = (item.findtext("link") or "").strip()
            if not title or not link.startswith("http"):
                continue
            items.append({
                "title": title,
                "link": link,
                "pub_date": (item.findtext("pubDate") or "")[:16],
                "source": html.unescape((item.findtext("source") or "Google 新聞").strip()),
            })
        return items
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
    public_ratio_str = "實登反推待確認"
    if "公設比(%)" in case_df.columns:
        pr = pd.to_numeric(case_df["公設比(%)"], errors="coerce")
        pr = pr[(pr > 15) & (pr < 55)]
        if len(pr) > 0:
            public_ratio_str = f"{pr.median():.1f}%"
    max_total_floor = (
        int(case_df["總樓層"].apply(parse_floor_num).max()) if "總樓層" in case_df.columns else 0
    )
    if max_total_floor == 0:
        max_total_floor = int(case_df["樓層"].apply(parse_floor_num).max())
    return {
        "基地位置": base_loc,
        "行政區": district,
        "推案時間": f"{first_ym} ～ {latest_ym}",
        "樓層規劃": f"{max_total_floor}F" if max_total_floor > 0 else "依實登最高樓",
        "棟戶規劃": f"實登已揭露 {len(case_df)} 戶",
        "坪數規劃": area_plan,
        "實測公設比": public_ratio_str,
    }, max_total_floor


def run_data_audit(case_df, backup_spec, matched_lic, max_tf):
    issues = []
    audit_df = case_df.copy()
    if audit_df.empty:
        return audit_df, issues
    park_mismatch = ((audit_df["車位價(萬)"] > 0) & (audit_df["車位坪"] <= 0)) | (
        (audit_df["車位價(萬)"] <= 0) & (audit_df["車位坪"] > 0)
    )
    med_u = audit_df["扣車位單價"].median()
    if pd.notna(med_u) and med_u > 0:
        is_outlier = (audit_df["扣車位單價"] < med_u * 0.6) | (audit_df["扣車位單價"] > med_u * 1.5)
    else:
        is_outlier = pd.Series(False, index=audit_df.index)
    audit_df["稽核旗標"] = [
        ";".join([f for f, cond in [("車位異常", bool(park_mismatch.loc[i])), ("單價離群", bool(is_outlier.loc[i]))] if cond])
        for i in audit_df.index
    ]
    if int(park_mismatch.sum()) > 0:
        issues.append(f"車位價／坪數不匹配：{int(park_mismatch.sum())} 筆")
    if int(is_outlier.sum()) > 0:
        issues.append(f"單價離群（偏離中位數 >40%）：{int(is_outlier.sum())} 筆")
    if matched_lic and matched_lic.get("number_of_stories"):
        lic_f = parse_floor_num(matched_lic.get("number_of_stories"))
        if lic_f > 0 and max_tf > 0 and abs(lic_f - max_tf) > 1:
            issues.append(f"樓層差異：實登最高 {max_tf}F vs 執照 {lic_f}F")
    if backup_spec and backup_spec.get("棟戶規劃"):
        m_cnt = re.search(r"(\d+)", str(backup_spec["棟戶規劃"]))
        if m_cnt and int(m_cnt.group(1)) > 0 and len(audit_df) > int(m_cnt.group(1)):
            issues.append(f"戶數異常：實登 {len(audit_df)} 筆大於備查 {m_cnt.group(1)} 戶")
    return audit_df, issues


def build_styled_excel(
    case_name, pivot_src, units, bldg_groups, bldg_color_map, max_f, case_df,
    audit_issues=None, unit_summary_df=None
):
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
    title_cell = ws.cell(
        row=1,
        column=1,
        value=f"{case_name}｜樓層戶別銷控矩陣（紅字：115年成交 / 黑字：114年成交）",
    )
    title_cell.font = Font(name="Microsoft JhengHei", size=12, bold=True, color="1E293B")
    title_cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 28
    for r_idx, label, fnt, h in [
        (2, "樓層＼戶別", font_header, 24),
        (3, "平均建坪", font_sub, 20),
        (4, "平均總價", font_sub, 20),
    ]:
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
        fill_bldg = PatternFill("solid", fgColor=_sanitize_hex(bldg_color_map[bldg_groups[idx]], "F4F5F7"))
        is_sep = idx > 0 and bldg_groups[idx] != bldg_groups[idx - 1]
        is_last = idx == len(units) - 1
        sub_u = pivot_src[pivot_src["橫軸戶別"] == u]
        avg_a = (sub_u["建坪"] - sub_u.get("車位坪", 0)).mean() if not sub_u.empty else float("nan")
        t_avg = sub_u["總價(萬)"].mean() if not sub_u.empty else float("nan")
        t_avg_str = f"{t_avg:,.0f}萬" if pd.notna(t_avg) else "-"
        for offset, val in enumerate([u, f"{avg_a:.1f}坪" if pd.notna(avg_a) else "-", t_avg_str]):
            cell = ws.cell(row=2 + offset, column=col, value=val)
            cell.font = font_header if offset == 0 else font_sub
            cell.fill, cell.alignment = fill_bldg, center_align
            cell.border = Border(
                left=med_dark if is_sep else thin_side,
                right=med_dark if is_last else thin_side,
                top=med_dark if offset == 0 else thin_side,
                bottom=med_dark if offset == 2 else thin_side,
            )
    cur_row = 5
    for f in range(max_f, 0, -1):
        ws.row_dimensions[cur_row].height = 20
        cf = ws.cell(row=cur_row, column=1, value=f"{f}F")
        cf.font, cf.fill, cf.alignment = font_floor, fill_left, center_align
        cf.border = Border(left=med_dark, right=med_dark, top=thin_side, bottom=med_dark if f == 1 else thin_side)
        for idx, u in enumerate(units):
            col = idx + 2
            is_sep = idx > 0 and bldg_groups[idx] != bldg_groups[idx - 1]
            is_last = idx == len(units) - 1
            sub = pivot_src[(pivot_src["樓層數"] == f) & (pivot_src["橫軸戶別"] == u)].sort_values("交易年月", ascending=False)
            cell = ws.cell(row=cur_row, column=col)
            if len(sub) > 0:
                row = sub.iloc[0]
                note = str(row.get("備註", "")) if pd.notna(row.get("備註")) else ""
                tags = [f"({t})" for t in ["露", "特", "裝"] if t in note]
                if len(sub) > 1:
                    tags.append("(重)")
                cell.value = f"{row['扣車位單價']:.2f}萬{''.join(tags[:2])}"
                ym = str(row["交易年月"])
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

    if unit_summary_df is not None and not unit_summary_df.empty:
        ws_u = wb.create_sheet("戶型佔比總覽")
        u_cols = list(unit_summary_df.columns)
        for c_idx, c_name in enumerate(u_cols, start=1):
            hc = ws_u.cell(row=1, column=c_idx, value=c_name)
            hc.font = Font(name="Microsoft JhengHei", size=10, bold=True, color="FFFFFF")
            hc.fill = PatternFill("solid", fgColor="1E3A5F")
            hc.alignment = center_align
        for r_idx, row_vals in enumerate(unit_summary_df.itertuples(index=False), start=2):
            for c_idx, v in enumerate(row_vals, start=1):
                c = ws_u.cell(row=r_idx, column=c_idx, value=v)
                c.font = Font(name="Microsoft JhengHei", size=10)
                c.alignment = center_align
        ws_u.conditional_formatting.add(
            f"C2:C{len(unit_summary_df) + 1}",
            DataBarRule(start_type="num", start_value=0, end_type="num", end_value=100, color="1D56E8", showValue=True),
        )
        for c_idx in range(1, len(u_cols) + 1):
            ws_u.column_dimensions[get_column_letter(c_idx)].width = 15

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

    ws3 = wb.create_sheet("稽核與來源紀錄")
    park_series = case_df[case_df["車位價(萬)"] > 0]["車位價(萬)"] if len(case_df) > 0 else pd.Series(dtype=float)
    audit_rows = [
        ("匯出時間", now_tw().strftime("%Y-%m-%d %H:%M:%S")),
        ("建案／模式", case_name),
        ("有效筆數", len(case_df)),
        ("平均單價（扣車位）", f"{case_df['扣車位單價'].mean():.2f} 萬/坪" if len(case_df) > 0 else "-"),
        ("車位均價", f"{park_series.mean():.1f} 萬" if len(park_series) > 0 else "-"),
        ("三向對帳結果", "；".join(audit_issues) if audit_issues else "通過（無異常）"),
        ("資料來源", "內政部實價登錄 + Supabase 手動補齊 + 176351 預售建案備查 + 雙北建照/使照"),
    ]
    for idx, (k, v) in enumerate(audit_rows, start=1):
        ws3.cell(row=idx, column=1, value=k).font = Font(name="Microsoft JhengHei", size=10, bold=True)
        ws3.cell(row=idx, column=2, value=v).font = Font(name="Microsoft JhengHei", size=10)
    ws3.column_dimensions["A"].width = 22
    ws3.column_dimensions["B"].width = 88

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def parse_moi_zip(content_bytes):
    if not content_bytes or content_bytes[:2] != b"PK":
        return pd.DataFrame(), 0, "非ZIP/HTML"
    try:
        z = zipfile.ZipFile(io.BytesIO(content_bytes))
    except zipfile.BadZipFile:
        return pd.DataFrame(), 0, "BadZip"

    cleaned_rows = []
    skipped_rows = 0
    names_lower = {n.lower(): n for n in z.namelist()}

    for prefix, city_name in [("a", "台北市"), ("f", "新北市")]:
        for target_file, deal_type in [(f"{prefix}_lvr_land_b.csv", "預售"), (f"{prefix}_lvr_land_a.csv", "成屋")]:
            matched_name = names_lower.get(target_file) or next(
                (orig for low, orig in names_lower.items() if low.endswith(target_file)), None
            )
            if not matched_name:
                continue
            with z.open(matched_name) as f:
                raw_bytes = f.read()

            raw_df = None
            for enc in ("utf-8-sig", "cp950", "big5"):
                try:
                    raw_df = pd.read_csv(
                        io.BytesIO(raw_bytes), skiprows=[1], engine="python", on_bad_lines="skip", encoding=enc
                    )
                    if not raw_df.empty:
                        break
                except Exception:
                    raw_df = None
            if raw_df is None or raw_df.empty:
                continue

            for _, row in raw_df.iterrows():
                try:
                    raw_tx_date = row.get("交易年月日", "")
                    ym_str = format_ym(raw_tx_date)
                    ymd_str = format_ymd(raw_tx_date)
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

                    if (
                        (net_area <= 0.5)
                        or (net_unit <= 0)
                        or (total_price > 0 and park_price >= total_price * 0.95)
                    ):
                        continue

                    main_sqm = pd.to_numeric(row.get("主建物面積", 0), errors="coerce") or 0
                    sub_sqm = pd.to_numeric(row.get("附屬建物面積", 0), errors="coerce") or 0
                    public_ratio = (
                        round((1 - (main_sqm + sub_sqm) / net_area_sqm) * 100, 1)
                        if (net_area_sqm > 0 and (main_sqm + sub_sqm) > 0)
                        else None
                    )
                    note = str(row.get("備註", "")) if pd.notna(row.get("備註")) else ""
                    tags = [t for t, k in [("露", "露"), ("裝", "裝"), ("特", "特殊")] if k in note]
                    if "親友" in note and "特" not in tags:
                        tags.append("特")
                    main_use = str(row.get("主要用途", ""))
                    floor = str(row.get("移轉層次", ""))
                    is_excluded = "是" if (
                        "解約" in note
                        or ("商業" in main_use and "一層" in floor)
                        or floor == "一層"
                    ) else "否"
                    raw_dong = str(row.get("棟及號", "")).strip() if pd.notna(row.get("棟及號")) else ""
                    dist_full = f"{city_name}{str(row.get('鄉鎮市區', ''))}"
                    addr = str(row.get("土地位置建物門牌", ""))
                    if deal_type == "預售":
                        raw_case = str(row.get("建案名稱", row.get("鄉鎮市區", "未命名")))
                        norm_case = normalize_case_name(raw_case)
                    else:
                        raw_case = str(row.get("建案名稱", "")).strip()
                        norm_case = normalize_case_name(raw_case) if (raw_case and raw_case.lower() != "nan") else extract_road_label(addr, dist_full)
                    rm_cnt = row.get("建物現況格局-房", 0)
                    hall_cnt = row.get("建物現況格局-廳", 0)
                    if any(k in main_use for k in ("事務所", "辦公室", "商辦")):
                        layout_str = "事務所"
                    elif str(rm_cnt).strip() in ("0", "0.0"):
                        layout_str = "套房"
                    else:
                        layout_str = f"{rm_cnt}房{hall_cnt}廳"
                    cleaned_rows.append({
                        "交易類型": deal_type,
                        "建案名稱": norm_case,
                        "原始建案名稱": raw_case.strip(),
                        "行政區": dist_full,
                        "交易年月": ym_str,
                        "交易日": ymd_str,
                        "門牌": addr,
                        "原始棟及號": raw_dong,
                        "戶號": clean_unit_no(raw_dong),
                        "樓層": floor,
                        "總樓層": str(row.get("總樓層數", "")),
                        "主要用途": main_use,
                        "總價(萬)": round(total_price, 1),
                        "建坪": round(total_area, 2),
                        "車位價(萬)": round(park_price, 1),
                        "車位坪": round(park_area, 2),
                        "扣車位單價": round(net_unit, 2),
                        "公設比(%)": public_ratio,
                        "格局": layout_str,
                        "備註": "+".join(tags) if tags else note[:20],
                        "是否排除": is_excluded,
                    })
                except Exception:
                    skipped_rows += 1
    return pd.DataFrame(cleaned_rows), skipped_rows, "OK"


def match_resale_to_presale_case(combined_df):
    pre = combined_df[combined_df["交易類型"] == "預售"].copy()
    if pre.empty:
        return combined_df, 0
    pre["路巷鍵"] = pre.apply(lambda r: extract_road_lane_key(r["門牌"], r["行政區"]), axis=1)
    key_to_case = pre.groupby("路巷鍵")["建案名稱"].agg(lambda s: s.mode().iloc[0] if len(s.mode()) > 0 else s.iloc[0]).to_dict()
    mask = (combined_df["交易類型"] == "成屋") & (combined_df["建案名稱"].str.contains("-", na=False))
    matched_cnt = 0
    for idx in combined_df[mask].index:
        r = combined_df.loc[idx]
        rk = extract_road_lane_key(r["門牌"], r["行政區"])
        if rk in key_to_case:
            combined_df.loc[idx, "建案名稱"] = normalize_case_name(key_to_case[rk])
            matched_cnt += 1
    return combined_df, matched_cnt


def discover_moi_previous_urls(session):
    found = []
    seen = set()
    try:
        resp = session.get(MOI_OPENDATA_PAGE_URL, timeout=25)
        if resp.status_code != 200:
            return []
        html_text = resp.text
        for m in re.finditer(
            r'href=["\']([^"\']*DownloadHistory\?[^"\']*fileName=(\d{8})[^"\']*)["\']',
            html_text,
            flags=re.I,
        ):
            raw_href, ymd = m.group(1), m.group(2)
            full_url = urllib.parse.urljoin("https://plvr.land.moi.gov.tw/", html.unescape(raw_href))
            if ymd not in seen:
                seen.add(ymd)
                found.append((f"前期-{ymd}", full_url))

        if not found:
            for m in re.finditer(
                r'href=["\']([^"\']*(?:DownloadHistory|Download)[^"\']*(\d{8})[^"\']*)["\']',
                html_text,
                flags=re.I,
            ):
                raw_href, ymd = m.group(1), m.group(2)
                if "xml" in raw_href.lower():
                    continue
                full_url = urllib.parse.urljoin("https://plvr.land.moi.gov.tw/", html.unescape(raw_href))
                if ymd not in seen:
                    seen.add(ymd)
                    found.append((f"前期-{ymd}", full_url))

        found.sort(key=lambda x: x[0])
    except Exception:
        return []
    return found


def fetch_moi_opendata(existing_df=None):
    dfs, ok_list, fail_list = [], [], []
    total_skipped = 0
    synced_prev = load_json_cache(PREV_BATCHES_FILE)
    if not isinstance(synced_prev, dict):
        synced_prev = {}

    with requests.Session() as sess:
        sess.headers.update({"User-Agent": "Mozilla/5.0"})

        prev_urls = discover_moi_previous_urls(sess)
        new_prev_urls = [(lbl, u) for lbl, u in prev_urls if not synced_prev.get(lbl)]

        season_urls = [(lbl, u) for lbl, u in MOI_URLS if lbl != "當期"]
        current_urls = [(lbl, u) for lbl, u in MOI_URLS if lbl == "當期"]
        target_urls = season_urls + new_prev_urls + current_urls

        if prev_urls:
            st.caption(
                f"🔍 自動偵測到前期下載共 {len(prev_urls)} 包（本次新增待抓 {len(new_prev_urls)} 包，"
                f"先前已抓 {len(prev_urls) - len(new_prev_urls)} 包）"
            )
        else:
            st.caption("ℹ️ 未從下載頁解析到前期下載連結，將先同步歷季與當期。")

        for label, u in target_urls:
            success, last_err = False, ""
            for _attempt in range(2):
                try:
                    resp = sess.get(u, timeout=45)
                    if resp.status_code == 200 and len(resp.content) > 1000:
                        part, skipped, status = parse_moi_zip(resp.content)
                        total_skipped += skipped
                        if status != "OK":
                            ctype = resp.headers.get("Content-Type", "").split(";")[0]
                            last_err = f"HTTP 200/{status}({ctype or 'unknown'})"
                            break
                        if not part.empty:
                            dfs.append(part)
                            n_pre = int((part["交易類型"] == "預售").sum())
                            n_res = int((part["交易類型"] == "成屋").sum())
                            ym_min, ym_max = part["交易年月"].min(), part["交易年月"].max()
                            ok_list.append(f"{label}({ym_min}~{ym_max}, 預{n_pre}/成{n_res})")
                            if label.startswith("前期-"):
                                synced_prev[label] = now_tw().strftime("%Y-%m-%d %H:%M")
                            success = True
                            break
                        last_err = f"無資料(略過{skipped})"
                    else:
                        last_err = f"HTTP {resp.status_code}"
                except Exception as e:
                    last_err = f"{type(e).__name__}: {str(e)[:40]}"
                time.sleep(1.0)
            if not success:
                fail_list.append(f"{label}({last_err})")
            time.sleep(0.4)

    save_json_cache(PREV_BATCHES_FILE, synced_prev)

    st.session_state["last_sync_diag"] = {
        "time": now_tw().strftime("%Y-%m-%d %H:%M"),
        "ok": ok_list,
        "fail": fail_list,
    }
    if ok_list or fail_list:
        with st.container(border=True):
            st.markdown("**📥 內政部期別下載狀態**")
            for item in ok_list:
                st.markdown(f"✅ {_clean_diag_ym(item)}")
            for item in fail_list:
                st.markdown(f"❌ {_clean_diag_ym(item)}")

    if not dfs:
        return existing_df if (existing_df is not None and not existing_df.empty) else pd.DataFrame()
    if existing_df is not None and not existing_df.empty:
        dfs.insert(0, existing_df)

    combined = pd.concat(dfs, ignore_index=True)

    _na = pd.to_numeric(combined.get("建坪", 0), errors="coerce").fillna(0) - pd.to_numeric(combined.get("車位坪", 0), errors="coerce").fillna(0)
    _nu = pd.to_numeric(combined.get("扣車位單價", 0), errors="coerce").fillna(0)
    _tp = pd.to_numeric(combined.get("總價(萬)", 0), errors="coerce").fillna(0)
    _pp = pd.to_numeric(combined.get("車位價(萬)", 0), errors="coerce").fillna(0)
    combined = combined[(_na > 0.5) & (_nu > 0) & ~((_tp > 0) & (_pp >= _tp * 0.95))].copy()

    combined, resale_matched = match_resale_to_presale_case(combined)
    before_cnt = len(combined)

    dedup_key = combined.apply(
        lambda r: (
            str(r.get("交易類型", "")).strip(),
            str(r.get("建案名稱", "")).strip(),
            str(r.get("門牌", "")).strip(),
            str(r.get("原始棟及號", "")).strip(),
            str(r.get("樓層", "")).strip(),
            str(r.get("交易日", "") or r.get("交易年月", "")).strip(),
            f"{float(r.get('總價(萬)', 0) or 0):.1f}",
            f"{float(r.get('建坪', 0) or 0):.2f}",
            f"{float(r.get('車位價(萬)', 0) or 0):.1f}",
            "解約" if "解約" in str(r.get("備註", "")) else "",
        ),
        axis=1,
    )
    dup_mask = dedup_key.duplicated(keep="last")
    if dup_mask.any():
        try:
            combined[dup_mask].to_csv(DEDUP_AUDIT_CSV, index=False, encoding="utf-8-sig")
        except Exception:
            pass
    combined = combined[~dup_mask].copy()
    after_cnt = len(combined)

    st.caption(
        f"對帳摘要：略過 {total_skipped} 列｜成屋歸戶 {resale_matched} 筆｜去重 {before_cnt} → {after_cnt} 筆（明細存 {DEDUP_AUDIT_CSV}）"
    )
    diff_msg = save_and_diff_snapshot(combined)
    if diff_msg:
        st.success(f"📈 同步變更追蹤：{diff_msg}")
    try:
        combined.to_pickle(CACHE_FILE)
    except Exception:
        pass
    return combined


# --- Supabase lvr_transactions 讀寫與去重 ---
def _build_dedup_key_series(df_in: pd.DataFrame) -> pd.Series:
    return df_in.apply(
        lambda r: "|".join([
            str(r.get("交易類型", "")).strip(),
            str(r.get("建案名稱", "")).strip(),
            str(r.get("門牌", "")).strip(),
            str(r.get("原始棟及號", "")).strip(),
            str(r.get("樓層", "")).strip(),
            str(r.get("交易日", "") or r.get("交易年月", "")).strip(),
            f"{float(pd.to_numeric(r.get('總價(萬)', 0), errors='coerce') or 0):.1f}",
            f"{float(pd.to_numeric(r.get('建坪', 0), errors='coerce') or 0):.2f}",
            f"{float(pd.to_numeric(r.get('車位價(萬)', 0), errors='coerce') or 0):.1f}",
            "解約" if "解約" in str(r.get("備註", "")) else "",
        ]),
        axis=1,
    )


def _normalize_transactions_df(df_in: pd.DataFrame) -> pd.DataFrame:
    if df_in is None or df_in.empty:
        return pd.DataFrame()
    col_map = {
        "deal_type": "交易類型",
        "case_name": "建案名稱",
        "raw_case_name": "原始建案名稱",
        "district": "行政區",
        "ym": "交易年月",
        "tx_date": "交易日",
        "address": "門牌",
        "raw_dong": "原始棟及號",
        "unit_no": "戶號",
        "floor": "樓層",
        "total_floors": "總樓層",
        "main_use": "主要用途",
        "total_price_wan": "總價(萬)",
        "building_area_ping": "建坪",
        "parking_price_wan": "車位價(萬)",
        "parking_area_ping": "車位坪",
        "net_unit_price": "扣車位單價",
        "layout": "格局",
        "note": "備註",
        "is_excluded": "是否排除",
    }
    out = df_in.rename(columns={k: v for k, v in col_map.items() if k in df_in.columns}).copy()

    for c in ["總價(萬)", "建坪", "車位價(萬)", "車位坪", "扣車位單價"]:
        if c in out.columns:
            out[c] = (
                out[c].astype(str)
                .str.replace(",", "", regex=False)
                .str.replace("萬", "", regex=False)
                .str.replace("坪", "", regex=False)
                .str.strip()
            )
            out[c] = pd.to_numeric(out[c], errors="coerce").fillna(0.0)
        else:
            out[c] = 0.0

    for c in [
        "交易類型", "建案名稱", "原始建案名稱", "行政區", "交易年月", "交易日",
        "門牌", "原始棟及號", "戶號", "樓層", "總樓層", "主要用途", "格局", "備註", "是否排除",
    ]:
        if c not in out.columns:
            out[c] = ""
        out[c] = out[c].fillna("").astype(str).str.strip()

    out["建案名稱"] = out["建案名稱"].apply(normalize_case_name)
    net_area = out["建坪"] - out["車位坪"]
    out = out[
        (net_area > 0.5)
        & (out["扣車位單價"] > 0)
        & ~((out["總價(萬)"] > 0) & (out["車位價(萬)"] >= out["總價(萬)"] * 0.95))
    ].copy()

    out["dedup_key"] = _build_dedup_key_series(out)
    out = out[out["dedup_key"] != ""].drop_duplicates(subset=["dedup_key"], keep="last").copy()
    return out


def sync_df_to_supabase_transactions(df_src: pd.DataFrame, batch_size: int = 500):
    write_key = SUPABASE_SERVICE_ROLE_KEY or SUPABASE_KEY
    if not SUPABASE_REST_URL or not write_key:
        return False, 0, "尚未設定 Supabase 連線金鑰"

    norm_df = _normalize_transactions_df(df_src)
    if norm_df.empty:
        return False, 0, "沒有可寫入的有效成交資料"

    records = [
        {
            "dedup_key": r["dedup_key"],
            "deal_type": r["交易類型"],
            "case_name": r["建案名稱"],
            "raw_case_name": r["原始建案名稱"],
            "district": r["行政區"],
            "ym": r["交易年月"],
            "tx_date": r["交易日"],
            "address": r["門牌"],
            "raw_dong": r["原始棟及號"],
            "unit_no": r["戶號"],
            "floor": r["樓層"],
            "total_floors": r["總樓層"],
            "main_use": r["主要用途"],
            "total_price_wan": float(r["總價(萬)"]),
            "building_area_ping": float(r["建坪"]),
            "parking_price_wan": float(r["車位價(萬)"]),
            "parking_area_ping": float(r["車位坪"]),
            "net_unit_price": float(r["扣車位單價"]),
            "layout": r["格局"],
            "note": r["備註"],
            "is_excluded": r["是否排除"] or "否",
        }
        for _, r in norm_df.iterrows()
    ]

    pushed = 0
    for i in range(0, len(records), batch_size):
        chunk = records[i : i + batch_size]
        resp = requests.post(
            f"{SUPABASE_REST_URL}/lvr_transactions",
            params={"on_conflict": "dedup_key"},
            headers=_sb_write_headers("resolution=merge-duplicates,return=minimal"),
            json=chunk,
            timeout=30,
        )
        if resp.status_code not in (200, 201, 204):
            return False, pushed, f"HTTP {resp.status_code}: {resp.text[:200]}"
        pushed += len(chunk)
    return True, pushed, f"已同步 {pushed} 筆至 public.lvr_transactions"


@st.cache_data(ttl=300)
def load_supabase_transactions(max_pages: int = 120) -> pd.DataFrame:
    if not SUPABASE_REST_URL or not SUPABASE_KEY:
        return pd.DataFrame()
    page_size, offset, all_rows = 1000, 0, []
    try:
        for _ in range(max_pages):
            headers = _sb_headers()
            headers["Range-Unit"] = "items"
            headers["Range"] = f"{offset}-{offset + page_size - 1}"
            resp = requests.get(
                f"{SUPABASE_REST_URL}/lvr_transactions",
                params={"select": "*", "order": "id.asc"},
                headers=headers,
                timeout=20,
            )
            if resp.status_code not in (200, 206):
                break
            rows = resp.json() or []
            if not rows:
                break
            all_rows.extend(rows)
            if len(rows) < page_size:
                break
            offset += page_size
    except Exception:
        return pd.DataFrame()
    return _normalize_transactions_df(pd.DataFrame(all_rows)) if all_rows else pd.DataFrame()


def get_supabase_tx_fingerprint():
    """極輕量查詢：只拿總筆數與最新一筆 id，不拉整包資料。"""
    if not SUPABASE_REST_URL or not SUPABASE_KEY:
        return None
    try:
        headers = _sb_headers("count=exact")
        headers["Range-Unit"] = "items"
        headers["Range"] = "0-0"
        resp = requests.get(
            f"{SUPABASE_REST_URL}/lvr_transactions",
            params={"select": "id", "order": "id.desc", "limit": "1"},
            headers=headers,
            timeout=6,
        )
        if resp.status_code not in (200, 206):
            return None
        content_range = resp.headers.get("Content-Range", "")
        total = (
            int(content_range.split("/")[-1])
            if "/" in content_range and content_range.split("/")[-1].isdigit()
            else -1
        )
        rows = resp.json() or []
        max_id = int(rows[0]["id"]) if rows and rows[0].get("id") is not None else 0
        return {"count": total, "max_id": max_id}
    except Exception:
        return None


def smart_load_live_df(force_check: bool = False):
    """每次開啟網站只比對一次 Supabase 總筆數與最大 id；沒新增就直接吃本機快取。"""
    if (
        not force_check
        and st.session_state.get("sb_checked_this_session")
        and isinstance(st.session_state.get("live_df"), pd.DataFrame)
        and not st.session_state["live_df"].empty
    ):
        return st.session_state["live_df"], "session_hit"

    local_df = st.session_state.get("live_df", pd.DataFrame())
    if (local_df is None or local_df.empty) and os.path.exists(CACHE_FILE):
        try:
            local_df = pd.read_pickle(CACHE_FILE)
        except Exception:
            local_df = pd.DataFrame()

    local_meta = load_json_cache(SB_META_FILE)
    remote_fp = get_supabase_tx_fingerprint()
    st.session_state["sb_checked_this_session"] = True

    if (remote_fp is None or remote_fp == local_meta) and not local_df.empty:
        st.session_state["live_df"] = local_df
        return local_df, "local_hit"

    sb_df = load_supabase_transactions()
    if not sb_df.empty:
        merged = _normalize_transactions_df(pd.concat([local_df, sb_df], ignore_index=True))
        if not merged.empty:
            st.session_state["live_df"] = merged
            try:
                merged.to_pickle(CACHE_FILE)
            except Exception:
                pass
            if remote_fp is not None:
                save_json_cache(SB_META_FILE, remote_fp)
            return merged, "supabase_updated"

    if not local_df.empty:
        st.session_state["live_df"] = local_df
    return local_df, "local_fallback"


def _parse_uploaded_lvr_file(uploaded_file) -> pd.DataFrame:
    name, raw_bytes = uploaded_file.name.lower(), uploaded_file.getvalue()
    if name.endswith(".zip"):
        parsed, _, _ = parse_moi_zip(raw_bytes)
        return _normalize_transactions_df(parsed)
    if name.endswith(".pkl"):
        return _normalize_transactions_df(pd.read_pickle(io.BytesIO(raw_bytes)))
    for enc in ("utf-8-sig", "cp950", "big5"):
        try:
            df_csv = pd.read_csv(io.BytesIO(raw_bytes), encoding=enc, low_memory=False)
            if not df_csv.empty:
                return _normalize_transactions_df(df_csv)
        except Exception:
            continue
    return pd.DataFrame()


def run_full_sync(current_roc):
    with st.spinner("同步雙北預售＋成屋實登（內政部＋Supabase 雙向合併）、176351 預售建案備查與使照中..."):
        # 1. 先抓內政部最新開放資料
        moi_live = fetch_moi_opendata(existing_df=st.session_state.get("live_df"))

        # 2. 再拉 Supabase 全部既有資料（完整保留手動上傳過、內政部沒有的筆數）
        load_supabase_transactions.clear()
        sb_existing_df = load_supabase_transactions()

        frames_to_merge = [d for d in (sb_existing_df, moi_live) if isinstance(d, pd.DataFrame) and not d.empty]
        if frames_to_merge:
            merged_live = _normalize_transactions_df(pd.concat(frames_to_merge, ignore_index=True))
            st.session_state["live_df"] = merged_live
            try:
                merged_live.to_pickle(CACHE_FILE)
            except Exception:
                pass
            st.success(
                f"實登雙向合併完成：共 {len(merged_live):,} 筆"
                f"（Supabase 原有 {len(sb_existing_df):,} 筆 ＋ 內政部 {len(moi_live):,} 筆，已去重並保留所有手動上傳資料）"
            )
            ok_tx, _cnt_tx, msg_tx = sync_df_to_supabase_transactions(merged_live)
            if ok_tx:
                removed = trigger_supabase_dedup()
                load_supabase_transactions.clear()
                fp = get_supabase_tx_fingerprint()
                if fp is not None:
                    save_json_cache(SB_META_FILE, fp)
                dedup_note = f"（RPC 自動去重移除 {removed} 筆）" if removed is not None else ""
                st.success(f"🗄️ Supabase 實登同步：{msg_tx}{dedup_note}")
            else:
                st.warning(f"※ Supabase 實登寫入略過（{msg_tx}）")
        else:
            st.warning("內政部與 Supabase 皆未回傳有效資料。")

        # 3. 176351 預售建案備查：不硬鎖雙北，抓不到時保留既有 Supabase／本機快取
        backup_df, backup_msg = fetch_presale_backup_176351()
        if not backup_df.empty:
            st.session_state["presale_backup_df"] = backup_df
            st.success(f"176351 預售建案備查更新：{backup_msg}")
            ok_b, _cnt_b, msg_b = sync_176351_df_to_supabase(backup_df)
            if ok_b:
                load_supabase_176351_df.clear()
                st.success(f"🗄️ Supabase 176351 同步：{msg_b}")
            else:
                st.warning(f"※ Supabase 176351 寫入略過（{msg_b}）")
        else:
            sb_176351_fallback = load_supabase_176351_df()
            if not sb_176351_fallback.empty:
                st.session_state["presale_backup_df"] = sb_176351_fallback
                st.info(f"ℹ️ 內政部 176351 暫無法下載（{backup_msg}），已保留 Supabase 備查 {len(sb_176351_fallback):,} 筆。")
            else:
                st.warning(f"⚠️ 176351 預售建案備查暫無法下載（{backup_msg}），目前亦無雲端備份。")

        ntpc_df = fetch_ntpc_licenses(existing_df=st.session_state.get("ntpc_lic_df"))
        if not ntpc_df.empty:
            st.session_state["ntpc_lic_df"] = ntpc_df
            nb_build, nb_use = split_build_use_dfs(ntpc_df)
            st.session_state["ntpc_build_lic_df"] = nb_build
            st.session_state["ntpc_use_lic_df"] = nb_use
            st.success(f"新北使照存根＋分區快取累積：共 {len(ntpc_df)} 筆（建照 {len(nb_build)} / 使照 {len(nb_use)}）")
            ok_nl, _, msg_nl = sync_licenses_df_to_supabase(ntpc_df, "新北市")
            if ok_nl:
                load_supabase_licenses_df.clear()
                st.caption(f"☁️ {msg_nl}")
        else:
            st.warning("新北使照 API 暫無回傳資料，保留既有快取。")

        tpe_df = fetch_tpe_licenses(existing_df=st.session_state.get("tpe_lic_df"))
        if not tpe_df.empty:
            st.session_state["tpe_lic_df"] = tpe_df
            tb_build, tb_use = split_build_use_dfs(tpe_df)
            st.session_state["tpe_build_lic_df"] = tb_build
            st.session_state["tpe_use_lic_df"] = tb_use
            st.success(f"台北使照/建照快取累積：共 {len(tpe_df)} 筆（建照 {len(tb_build)} / 使照 {len(tb_use)}）")
            ok_tl, _, msg_tl = sync_licenses_df_to_supabase(tpe_df, "台北市")
            if ok_tl:
                load_supabase_licenses_df.clear()
                st.caption(f"☁️ {msg_tl}")
        else:
            st.caption("※ 台北使照/建照 XML 目前無回傳（沿用既有快取／Supabase）。")

        _macro_fetch_rss.clear()
        macro_updated = _macro_refresh_all(_macro_load_cache())
        _macro_save_cache(macro_updated)
        st.session_state["last_macro_status"] = macro_updated.get("status", {})
        ok_cnt = sum(1 for v in macro_updated.get("status", {}).values() if v)
        st.success(f"✅ 總體與房市指標同步完成並已上雲（{ok_cnt}/{len(MACRO_PAGES)} 項已更新）")

for key, path in [
    ("live_df", CACHE_FILE),
    ("ntpc_lic_df", NTPC_LIC_CACHE),
    ("tpe_lic_df", TPE_LIC_CACHE),
    ("presale_backup_df", PRESALE_BACKUP_CACHE),
]:
    if key not in st.session_state and os.path.exists(path):
        try:
            st.session_state[key] = pd.read_pickle(path)
        except Exception:
            pass

# 若本機 176351 預售建案備查快取為空，自動從 Supabase presale_backup_176351 拉回
if not isinstance(st.session_state.get("presale_backup_df"), pd.DataFrame) or st.session_state["presale_backup_df"].empty:
    sb_176351_df = load_supabase_176351_df()
    if not sb_176351_df.empty:
        st.session_state["presale_backup_df"] = sb_176351_df

# 若本機新北／台北使照快取為空，自動從 Supabase licenses_cache 拉回
for _sk_lic, _city_lic in [("ntpc_lic_df", "新北市"), ("tpe_lic_df", "台北市")]:
    if not isinstance(st.session_state.get(_sk_lic), pd.DataFrame) or st.session_state[_sk_lic].empty:
        _sb_lic_df = load_supabase_licenses_df(_city_lic)
        if not _sb_lic_df.empty:
            st.session_state[_sk_lic] = _sb_lic_df

for base_key, b_key, u_key in [
    ("ntpc_lic_df", "ntpc_build_lic_df", "ntpc_use_lic_df"),
    ("tpe_lic_df", "tpe_build_lic_df", "tpe_use_lic_df"),
]:
    base_df = st.session_state.get(base_key, pd.DataFrame())
    if isinstance(base_df, pd.DataFrame) and not base_df.empty:
        b_df, u_df = split_build_use_dfs(base_df)
        st.session_state.setdefault(b_key, b_df)
        st.session_state.setdefault(u_key, u_df)

lic_map = load_json_with_supabase(LIC_MAP_FILE, "license_map", "case_key", "license_no", is_json=False)
manual_lic_meta = load_json_with_supabase(MANUAL_LIC_META_FILE, "manual_license_meta", "case_key", "payload", is_json=True)
spec_overrides = load_json_with_supabase(SPEC_OVERRIDE_FILE, "case_spec_overrides", "case_key", "payload", is_json=True)
media_meta = load_json_with_supabase(MEDIA_META_FILE, "case_media_meta", "case_key", "payload", is_json=True)
current_roc = now_tw().year - 1911


def _render_source_preview_5(label, df_src, exp_key):
    if isinstance(df_src, pd.DataFrame) and not df_src.empty:
        with st.expander(f"🔍 預覽資料（{label}｜共 {len(df_src):,} 筆）", key=exp_key):
            st.caption(
                f"為保持秒開，此處僅預覽前 100 筆（共 {len(df_src):,} 筆）｜欄位："
                + "、".join([str(c) for c in df_src.columns[:12]])
            )
            st.dataframe(df_src.head(100), use_container_width=True, hide_index=True)
    else:
        st.caption(f"🔍 {label}：目前無資料")


# --- 側邊欄 ---
with st.sidebar:
    st.markdown("### 🎨 版型切換")
    chosen_theme = st.selectbox(
        "選擇視覺風格",
        list(THEMES.keys()),
        index=list(THEMES.keys()).index(st.session_state["theme_name"]),
        label_visibility="collapsed",
    )
    if chosen_theme != st.session_state["theme_name"]:
        st.session_state["theme_name"] = chosen_theme
        st.rerun()

    st.divider()
    st.markdown("### 資料管理")
    st.caption("📄 PPT 匯出：動態 4／5 頁版（按需產生，不拖慢切案）")
    sb_projects_map = load_supabase_projects_map()
    st.caption(
        f"🗄️ Supabase 閉環：{'已連線' if SUPABASE_REST_URL and SUPABASE_KEY else '未設定'}"
        + (f"（projects：{len(sb_projects_map)} 案）" if sb_projects_map else "（projects 未連線）")
    )
    if sb_projects_map:
        sb_preview_df = pd.DataFrame(list(sb_projects_map.values()))
        _render_source_preview_5("Supabase projects", sb_preview_df, "exp_sb_projects")

    for label, path, sk in [
        ("⚡ 實登快取", CACHE_FILE, "live_df"),
        ("📋 176351 預售建案備查", PRESALE_BACKUP_CACHE, "presale_backup_df"),
        ("🏛️ 新北使照快取", NTPC_LIC_CACHE, "ntpc_lic_df"),
        ("🏛️ 台北使照快取", TPE_LIC_CACHE, "tpe_lic_df"),
    ]:
        if os.path.exists(path):
            ts = fmt_tw_from_ts(os.path.getmtime(path))
            df_c = st.session_state.get(sk, pd.DataFrame())
            cnt_txt = f"（{len(df_c)} 筆）" if (isinstance(df_c, pd.DataFrame) and not df_c.empty) else ""
            st.caption(f"{label}：{ts}{cnt_txt}（台灣時間）")
        else:
            df_c = st.session_state.get(sk, pd.DataFrame())
            st.caption(f"{label}：尚未建立快取")
        _render_source_preview_5(label, df_c, f"exp_{sk}")

    with st.expander("📦 雙北建照／使照分流檢視（全部）", key="exp_lic_split"):
        _render_source_preview_5("新北建照", st.session_state.get("ntpc_build_lic_df"), "exp_nb_b")
        _render_source_preview_5("新北使照", st.session_state.get("ntpc_use_lic_df"), "exp_nb_u")
        _render_source_preview_5("台北建照", st.session_state.get("tpe_build_lic_df"), "exp_tb_b")
        _render_source_preview_5("台北使照", st.session_state.get("tpe_use_lic_df"), "exp_tb_u")

    last_diag = st.session_state.get("last_sync_diag")
    if last_diag:
        st.caption(
            f"📡 最近同步（{last_diag.get('time')} 台灣時間）：成功 {len(last_diag.get('ok', []))} 期 / 失敗 {len(last_diag.get('fail', []))} 期"
        )

    if st.button(f"🔄 一鍵同步雙北實登＋176351＋使照 (114–{current_roc}年)", use_container_width=True):
        run_full_sync(current_roc)
        st.rerun()

    if st.button("☁️ 推送目前設定至 Supabase", use_container_width=True):
        ok1 = sb_upsert_rows("case_spec_overrides", [{"case_key": k, "payload": v} for k, v in spec_overrides.items()], "case_key") if spec_overrides else True
        ok2 = sb_upsert_rows("license_map", [{"case_key": k, "license_no": v} for k, v in lic_map.items()], "case_key") if lic_map else True
        ok3 = sb_upsert_rows("manual_license_meta", [{"case_key": k, "payload": v} for k, v in manual_lic_meta.items()], "case_key") if manual_lic_meta else True
        ok4 = sb_upsert_rows("case_media_meta", [{"case_key": k, "payload": v} for k, v in media_meta.items()], "case_key") if media_meta else True
        ok5 = True
        if isinstance(st.session_state.get("ntpc_lic_df"), pd.DataFrame) and not st.session_state["ntpc_lic_df"].empty:
            ok5, _, _ = sync_licenses_df_to_supabase(st.session_state["ntpc_lic_df"], "新北市")
        ok6 = True
        if isinstance(st.session_state.get("tpe_lic_df"), pd.DataFrame) and not st.session_state["tpe_lic_df"].empty:
            ok6, _, _ = sync_licenses_df_to_supabase(st.session_state["tpe_lic_df"], "台北市")
        _m_now = _macro_load_cache()
        if _m_now:
            _macro_save_cache(_m_now)
        if ok1 and ok2 and ok3 and ok4 and ok5 and ok6:
            st.success("已全數同步至 Supabase（規格／執照／媒體／總經）！")
        else:
            st.warning("部分資料表未同步，請確認 SQL 建表與 RLS 權限。")

    with st.expander("☁️ Supabase 全資料源整合盤點", expanded=False):
        _geo_cloud_n = len(load_cloud_geo_cache())
        st.markdown(
            f"- **實價登錄** → `lvr_transactions`（{len(st.session_state.get('live_df', pd.DataFrame())):,} 筆）✅\n"
            f"- **176351 預售備查** → `presale_backup_176351` & `projects`（{len(st.session_state.get('presale_backup_df', pd.DataFrame())):,} 筆）✅\n"
            f"- **雙北建/使照** → `licenses_cache`（新北 {len(st.session_state.get('ntpc_lic_df', pd.DataFrame())):,} / 台北 {len(st.session_state.get('tpe_lic_df', pd.DataFrame())):,}）✅\n"
            f"- **精準地號座標** → `case_geo_cache`（已緩存 {_geo_cloud_n} 案）✅\n"
            f"- **媒體/3D 模型** → `case_media_meta` + Storage `case-media` ✅\n"
            f"- **總經指標** → `macro_indicators_cache` ✅\n"
            f"- **銷售電子表板** → `sales_boards` ✅"
        )

    if st.button("🧹 清除舊地圖座標快取", use_container_width=True):
        if os.path.exists(GEO_CACHE_FILE):
            os.remove(GEO_CACHE_FILE)
        load_cloud_geo_cache.clear()
        st.success("已清除本機座標快取並重新載入雲端精準定位！")

    with st.expander("📤 手動更新實登", expanded=False):
        manual_lvr_file = st.file_uploader(
            "上傳實價登錄檔案（ZIP / CSV / PKL）",
            type=["zip", "csv", "pkl"],
            key="manual_lvr_uploader",
        )
        if st.button("⬆️ 寫入 Supabase 並合併快取", key="btn_manual_lvr_sync", use_container_width=True):
            if manual_lvr_file is None:
                st.warning("請先選擇要上傳的實價登錄檔案。")
            else:
                with st.spinner("解析並同步至 Supabase..."):
                    up_df = _parse_uploaded_lvr_file(manual_lvr_file)
                    ok, cnt, msg = sync_df_to_supabase_transactions(up_df)
                    if ok:
                        trigger_supabase_dedup()
                        load_supabase_transactions.clear()
                        sb_tx_df = load_supabase_transactions()
                        base_df = st.session_state.get("live_df", pd.DataFrame())
                        merged_df = _normalize_transactions_df(pd.concat([base_df, sb_tx_df, up_df], ignore_index=True))
                        st.session_state["live_df"] = merged_df
                        merged_df.to_pickle(CACHE_FILE)
                        fp = get_supabase_tx_fingerprint()
                        if fp is not None:
                            save_json_cache(SB_META_FILE, fp)
                        st.success(f"{msg}；目前快取共 {len(merged_df)} 筆。")
                        st.rerun()
                    else:
                        st.error(f"更新失敗：{msg}")

    st.divider()
    auto_enrich_on_output = st.checkbox("輸出／檢視前自動補齊缺漏規格", value=False)
    exclude_bad = st.checkbox("排除一樓店面與解約戶", value=True)
    exclude_special = st.checkbox("排除特殊戶（露/特/裝）", value=False)

    st.divider()
    st.markdown("### 官方資料來源")
    src_cols = st.columns(2)
    for idx, (label, url) in enumerate(EXTERNAL_SOURCES[:5]):
        src_cols[idx % 2].link_button(label, url, use_container_width=True)

# 輕量指紋檢查：每次開啟網站只比對一次 Supabase 總筆數與最新 ID
smart_load_live_df()

df_raw = st.session_state.get("live_df", pd.DataFrame())
ntpc_lic_df = st.session_state.get("ntpc_lic_df", pd.DataFrame())
tpe_lic_df = st.session_state.get("tpe_lic_df", pd.DataFrame())
presale_backup_df = st.session_state.get("presale_backup_df", pd.DataFrame())

if df_raw.empty:
    st.info(f"請展開左側欄（或直接點下方按鈕）執行「🔄 一鍵同步雙北實登＋176351＋使照 (114–{current_roc}年)」載入資料。")
    if st.button(f"🔄 立即同步雙北實登＋176351＋使照 (114–{current_roc}年)", type="primary"):
        run_full_sync(current_roc)
        st.rerun()
    st.stop()

if "交易類型" not in df_raw.columns:
    df_raw["交易類型"] = "預售"

h_left, h_mode, h_mid, h_right = st.columns([2.0, 1.0, 2.0, 1.1])
with h_left:
    st.markdown(
        '<div class="brand-banner"><div class="brand-title">甲桂林報告用｜雙北實登</div>'
        '<div class="brand-sub">EXECUTIVE PROPERTY BI DASHBOARD</div></div>',
        unsafe_allow_html=True,
    )
with h_mode:
    deal_mode = st.radio(
        "資料分流", ["預售", "成屋"], horizontal=True, label_visibility="collapsed", key="deal_mode_radio"
    )

df = df_raw[df_raw["交易類型"] == deal_mode].copy()
if df.empty:
    st.warning(f"目前快取中沒有「{deal_mode}」資料，請按左側「🔄 一鍵同步雙北實登＋176351＋使照」重新下載。")
    st.stop()

df["建案名稱"] = df["建案名稱"].apply(normalize_case_name)
if "格局" in df.columns:
    df["格局"] = extract_room_label(df["格局"], df["主要用途"] if "主要用途" in df.columns else None)
for col in ["總價(萬)", "建坪", "扣車位單價", "車位價(萬)", "車位坪"]:
    if col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

_df_net_area = df.get("建坪", 0).fillna(0) - df.get("車位坪", 0).fillna(0)
df = df[
    (df["扣車位單價"] > 0)
    & (_df_net_area > 0.5)
    & ~((df["總價(萬)"] > 0) & (df["車位價(萬)"].fillna(0) >= df["總價(萬)"] * 0.95))
].copy()

df["交易年月"] = df["交易年月"].astype(str)
df["西元年"] = df["交易年月"].str[:4]
if df["西元年"].str.isdigit().any():
    df = df[~(df["西元年"].str.isdigit() & (df["西元年"].astype(int, errors="ignore") < 2025))].copy()
df["民國年"] = df["西元年"].apply(lambda x: f"{int(x)-1911}年" if x.isdigit() else "其他")
df["月份"] = df["交易年月"].str[5:7].apply(lambda x: f"{int(x)}月" if x.isdigit() else "其他")
df["季別"] = df["交易年月"].apply(
    lambda ym: f"Q{(int(ym[5:7])-1)//3+1}" if len(ym) >= 7 and ym[5:7].isdigit() else "其他"
)

with st.sidebar:
    st.divider()
    st.markdown("### 區域與時間篩選")
    _ALL_TPE_OPT = "🏙️ 台北市（全區）"
    _ALL_NTPC_OPT = "🌆 新北市（全區）"
    all_dists = sorted(df["行政區"].dropna().unique().tolist())
    tpe_dists = [d for d in all_dists if ("台北" in str(d) or "臺北" in str(d))]
    ntpc_dists = [d for d in all_dists if "新北" in str(d)]
    dist_options = []
    if tpe_dists:
        dist_options.append(_ALL_TPE_OPT)
    if ntpc_dists:
        dist_options.append(_ALL_NTPC_OPT)
    dist_options.extend(all_dists)

    selected_dist_raw = st.multiselect("行政區（雙北）", dist_options, placeholder="全部雙北行政區")
    selected_dists = []
    for _item in selected_dist_raw:
        if _item == _ALL_TPE_OPT:
            selected_dists.extend(tpe_dists)
        elif _item == _ALL_NTPC_OPT:
            selected_dists.extend(ntpc_dists)
        else:
            selected_dists.append(_item)
    selected_dists = list(dict.fromkeys(selected_dists))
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
    months = sorted(
        df["月份"].dropna().unique().tolist(),
        key=lambda x: int(x.replace("月", "")) if x.replace("月", "").isdigit() else 99,
    )
    sel_months = st.multiselect("月份", months, placeholder="全部月份")
    if sel_months:
        df = df[df["月份"].isin(sel_months)]

case_stats_df = (
    df.groupby("建案名稱", as_index=False)
    .agg(行政區=("行政區", "first"), 筆數=("建案名稱", "count"), 平均單價=("扣車位單價", "mean"))
    .sort_values(["筆數", "建案名稱"], ascending=[False, True])
)
case_label_map = {}
default_area_opt = f"📊 【{deal_mode}全區總覽 / 競品PK】"
label_to_case = {default_area_opt: default_area_opt}
for _, cr in case_stats_df.iterrows():
    cn = str(cr["建案名稱"])
    raw_d = str(cr["行政區"] or "")
    city_short = "新北" if "新北" in raw_d else ("台北" if ("台北" in raw_d or "臺北" in raw_d) else "")
    dist_short = re.sub(r"^(台北市|臺北市|新北市)", "", raw_d).strip()
    opt_label = f"🏢 {cn}｜{city_short} {dist_short}（{int(cr['筆數'])} 筆）"
    case_label_map[cn] = opt_label
    label_to_case[opt_label] = cn

all_opt_labels = [default_area_opt] + list(case_label_map.values())
if st.session_state.get("selected_opt_label") not in all_opt_labels:
    st.session_state["selected_opt_label"] = default_area_opt

with h_mid:
    selected_opt_label = st.selectbox(
        "選擇建案或區域",
        all_opt_labels,
        key="selected_opt_label",
        label_visibility="collapsed",
    )
    selected_case = label_to_case.get(selected_opt_label, default_area_opt)
with h_right:
    dist_badge = "、".join(selected_dist_raw) if selected_dist_raw else "台北市 / 新北市"
    st.markdown(
        f'<div style="text-align:right; padding-top:4px;"><span class="hero-tag">{deal_mode}｜{dist_badge}</span></div>',
        unsafe_allow_html=True,
    )

# 版型切換已統一保留於左側邊欄

is_area_view = selected_case == default_area_opt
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

dist_label = "、".join(selected_dist_raw) if selected_dist_raw else "雙北全區"
display_title = f"{dist_label}｜{deal_mode}全區總覽" if is_area_view else selected_case
district = dist_label if is_area_view else (case_all["行政區"].iloc[0] if len(case_all) > 0 else "")

unfiltered_case_df = get_unfiltered_case_df(
    df_raw=df_raw,
    deal_mode=deal_mode,
    norm_case_name=norm_selected_case,
    is_area_view=is_area_view,
    selected_dists=selected_dists,
    exclude_bad=exclude_bad,
    exclude_special=exclude_special,
)
unfiltered_yms = (
    sorted([y for y in unfiltered_case_df["交易年月"].dropna().unique() if "-" in y])
    if not unfiltered_case_df.empty
    else []
)
launch_first_ym = unfiltered_yms[0] if unfiltered_yms else first_ym

unit_summary_df = build_unit_type_summary(case_df)
fp_info = calc_floor_premium(case_df)
pacing_insights = analyze_sales_pacing(case_df, unit_summary_df)
period_rows = analyze_period_windows(case_df, anchor_df=unfiltered_case_df)

spec, max_tf = build_spec_from_moi(case_df, district, first_ym, latest_ym) if not is_area_view else ({}, 0)
backup_spec = lookup_176351_spec(presale_backup_df, norm_selected_case, district) if not is_area_view else {}

lic_map_for_match = dict(lic_map)
if not is_area_view and backup_spec.get("建照/使照號碼") and not lic_map_for_match.get(norm_selected_case):
    lic_map_for_match[norm_selected_case] = format_license_no(backup_spec["建照/使照號碼"])

is_tpe = "台北" in district or "臺北" in district
matched_lic, cand_df, match_status = (
    match_license(
        norm_selected_case, district, spec.get("基地位置", ""), max_tf,
        tpe_lic_df if is_tpe else ntpc_lic_df, lic_map_for_match,
        manual_meta=manual_lic_meta, deal_mode=deal_mode,
    )
    if not is_area_view
    else (None, pd.DataFrame(), "area")
)
audit_df, audit_issues = run_data_audit(case_df, backup_spec, matched_lic, max_tf) if not is_area_view else (case_df.copy(), [])

abs_info = calc_absorption(case_df, backup_spec) if not is_area_view else {}
ov = spec_overrides.get(norm_selected_case) or spec_overrides.get(selected_case, {})

case_media = media_meta.get(norm_selected_case, {}) if not is_area_view else {}
persp_ref = case_media.get("perspective", "")
floorplan_ref = case_media.get("floorplan", "")

persp_local_for_pptx = _ensure_local_media_file(persp_ref, norm_selected_case, "perspective") if not is_area_view else None
floorplan_local_for_pptx = _ensure_local_media_file(floorplan_ref, norm_selected_case, "floorplan") if not is_area_view else None

sb_proj, sb_hit_mode = (
    lookup_supabase_project(sb_projects_map, norm_selected_case, district, spec.get("基地位置", ""))
    if not is_area_view
    else ({}, "area")
)
if not is_area_view:
    with st.sidebar:
        st.caption(f"🔎 projects 命中：`{sb_hit_mode}`｜執照比對：`{match_status}`")

sb_lic_no = format_license_no(sb_proj.get("license_no") or sb_proj.get("建照號碼") or "")
sb_builder = strip_owner_name(str(sb_proj.get("builder") or sb_proj.get("投資興建") or "").strip())
sb_land_no = str(sb_proj.get("land_no") or sb_proj.get("address") or "").strip()
sb_floors = str(sb_proj.get("floors") or sb_proj.get("樓層規劃") or "").strip()
sb_units = str(sb_proj.get("total_units") or sb_proj.get("棟戶規劃") or "").strip()
sb_area = format_site_area_ping(sb_proj.get("site_area_ping") or sb_proj.get("site_area") or sb_proj.get("基地面積") or "")
sb_arch = str(sb_proj.get("architect") or sb_proj.get("建築設計") or "").strip()
sb_build = str(sb_proj.get("contractor") or sb_proj.get("營造公司") or "").strip()
sb_zone = str(sb_proj.get("zoning") or sb_proj.get("使用分區") or "").strip()

lic_no = format_license_no(
    (matched_lic.get("license_number", "") if matched_lic else "")
    or backup_spec.get("建照/使照號碼", "")
    or ov.get("建照/使照號碼", "")
    or sb_lic_no
)
lic_prop = strip_owner_name(
    (matched_lic.get("proprietor", "") if matched_lic else "")
    or backup_spec.get("投資興建", "")
    or ov.get("投資興建", "")
    or sb_builder
    or "待補齊"
)
lic_zone = (
    (matched_lic.get("land_use_zoning", "") if matched_lic else "")
    or ov.get("使用分區", "")
    or backup_spec.get("使用分區", "")
    or sb_zone
    or "待補齊"
)
lic_area = (
    format_site_area_ping(
        (matched_lic.get("site_area", "") if matched_lic else "")
        or ov.get("基地面積", "")
        or backup_spec.get("基地面積", "")
        or sb_area
    )
    or "待補齊"
)
lic_arch = (
    (matched_lic.get("architect", "") if matched_lic else "")
    or ov.get("建築設計", "")
    or backup_spec.get("建築設計", "")
    or sb_arch
    or "待補齊"
)
lic_build = (
    (matched_lic.get("contractor", "") if matched_lic else "")
    or ov.get("營造公司", "")
    or backup_spec.get("營造公司", "")
    or sb_build
    or "待補齊"
)
lic_struct = (
    (matched_lic.get("structure", "") if matched_lic else "")
    or backup_spec.get("房屋結構", "")
    or ov.get("房屋結構", "")
    or "RC"
)
raw_units = backup_spec.get("棟戶規劃") or (
    f"{matched_lic.get('unit_count')}戶" if matched_lic and matched_lic.get("unit_count") else ""
) or sb_units
raw_units_str = str(raw_units or "").strip()
if raw_units_str and (re.fullmatch(r"\d+", raw_units_str) or ("戶" not in raw_units_str and re.search(r"\d+", raw_units_str))):
    raw_units_str = f"{raw_units_str}戶"
lic_units = ov.get("棟戶規劃") or (f"{raw_units_str}（實登已揭露 {n_filtered} 戶）" if raw_units_str else spec.get("棟戶規劃", "待補齊"))
lic_floors = (
    ov.get("樓層規劃")
    or (matched_lic.get("floor_plan", "") if matched_lic else "")
    or spec.get("樓層規劃", "")
    or sb_floors
    or backup_spec.get("樓層規劃")
    or "待補齊"
)
lic_done = ov.get("完工日期") or (
    (matched_lic.get("completion_date", "") if matched_lic and matched_lic.get("lic_type") == "使照" else "")
    or "施工中 / 未核使"
)
_launch_base = f"{launch_first_ym.replace('-', '年')}月" if "-" in launch_first_ym else "待補齊"
_sales_rate_str = f"，銷售率{abs_info['absorption_rate']:.1f}%" if abs_info.get("absorption_rate") is not None else ""
lic_launch = ov.get("推案時間") or (f"{_launch_base}{_sales_rate_str}" if _launch_base != "待補齊" else "待補齊")
lic_ratio = ov.get("公設比") or spec.get("實測公設比", "待補齊")

# 基本資料「基地位置」優先對應實價登錄的門牌（spec.get("基地位置")），地號保留給地圖定位用
base_loc_val = ov.get("基地位置") or spec.get("基地位置") or backup_spec.get("基地位置") or "待補齊"
if base_loc_val == "待補齊" and sb_land_no:
    base_loc_val = sb_land_no

auto_msgs = []
if not is_area_view and auto_enrich_on_output:
    spec_overrides, auto_msgs = ensure_case_enriched_for_export(
        norm_selected_case, clean_case_query, district, spec_overrides,
        lic_no=lic_no, builder=lic_prop, base_loc=base_loc_val,
    )
    ov = spec_overrides.get(norm_selected_case) or spec_overrides.get(selected_case, {})

area_by_room = []
if n_filtered > 0 and "格局" in case_df.columns:
    tmp_rm = case_df.copy()
    tmp_rm["房數"] = extract_room_label(tmp_rm["格局"], tmp_rm["主要用途"] if "主要用途" in tmp_rm.columns else None)
    tmp_rm["純建坪"] = tmp_rm["建坪"] - tmp_rm.get("車位坪", 0)
    unique_rms = sorted([rm for rm in tmp_rm["房數"].dropna().unique() if rm], key=_room_sort_key)
    for rm in unique_rms:
        grp = tmp_rm[tmp_rm["房數"] == rm]
        a_min, a_max = grp["純建坪"].min(), grp["純建坪"].max()
        if pd.notna(a_min) and a_max > 0:
            area_by_room.append(
                f"{rm}：{a_min:.0f}–{a_max:.0f}坪" if abs(a_max - a_min) >= 1 else f"{rm}：{a_min:.0f}坪"
            )
auto_area_plan = "，".join(area_by_room) if area_by_room else spec.get("坪數規劃", "待補齊")
latest_roc_yr = int(latest_ym[:4]) - 1911 if latest_ym[:4].isdigit() else 115
park_part = f"，車位均{park_avg:.0f}萬" if park_avg > 0 else ""

spec_items = [
    ("建照/使照號碼", lic_no or "未綁定", False),
    ("投資興建", lic_prop, True),
    ("基地位置", base_loc_val, False),
    ("使用分區", lic_zone, False),
    ("基地面積", lic_area, True),
    ("建築設計", lic_arch, False),
    ("營造公司", lic_build, False),
    ("房屋結構", lic_struct, False),
    ("樓層規劃", lic_floors, True),
    ("棟戶規劃", lic_units, True),
    ("坪數規劃", ov.get("坪數規劃") or auto_area_plan, True),
    ("成交價格", ov.get("成交價格") or f"{latest_roc_yr}年實登{n_filtered}筆均{avg_unit:.1f}萬{park_part}", True),
    ("公設比", lic_ratio, False),
    ("完工日期", lic_done, False),
    ("推案時間", lic_launch, True),
]

matrix_export_df = pd.DataFrame()
unit_area_row_pptx = {}
avg_price_row_pptx = {}
pivot_src = pd.DataFrame()
units_list, bldg_groups, bldg_color_map, max_f_val = [], [], {}, 15
if not is_area_view and n_filtered > 0:
    pivot_src = case_df.copy()
    pivot_src["樓層數"] = pivot_src["樓層"].apply(parse_floor_num)
    pivot_src["橫軸戶別"] = (
        pivot_src["戶號"].astype(str).str.strip()
        if pivot_src["戶號"].astype(str).str.strip().replace("nan", "").ne("").any()
        else pivot_src.apply(
            lambda r: f"{str(r.get('格局','')).replace('0廳','')} ({r['建坪']:.0f}坪)"
            if pd.notna(r["建坪"])
            else "一般戶",
            axis=1,
        )
    )
    units_list = sorted(pivot_src["橫軸戶別"].dropna().unique().tolist(), key=natural_sort_key)
    bldg_groups = [get_building_group(u) for u in units_list]
    bldg_color_map = {
        b: BLDG_PALETTE[i % len(BLDG_PALETTE)] for i, b in enumerate(dict.fromkeys(bldg_groups))
    }
    max_f_val = int(pivot_src["樓層數"].max()) if pivot_src["樓層數"].max() > 0 else 15
    grid = {}
    for u in units_list:
        sub_u = pivot_src[pivot_src["橫軸戶別"] == u]
        avg_ping = (sub_u["建坪"] - sub_u.get("車位坪", 0)).mean()
        unit_area_row_pptx[u] = f"{avg_ping:.1f}坪" if pd.notna(avg_ping) else "-"
        t_avg = sub_u["總價(萬)"].mean()
        avg_price_row_pptx[u] = f"{t_avg:,.0f}萬" if pd.notna(t_avg) else "-"
        col_vals = []
        for f in range(max_f_val, 0, -1):
            sub = pivot_src[(pivot_src["樓層數"] == f) & (pivot_src["橫軸戶別"] == u)].sort_values("交易年月", ascending=False)
            if len(sub) > 0:
                ym = str(sub.iloc[0]["交易年月"])
                prefix_flag = "115*" if ("2026" in ym or "115" in ym) else ""
                col_vals.append(f"{prefix_flag}{sub.iloc[0]['扣車位單價']:.2f}萬")
            else:
                col_vals.append("")
        grid[u] = col_vals
    matrix_export_df = pd.DataFrame(grid, index=[f"{f}F" for f in range(max_f_val, 0, -1)])

if is_area_view:
    tab1, tab_3d, tab_matrix, tab_appt, tab2, tab3, tab_macro = st.tabs([
        "戰情總覽",
        "🏠 3D 自主賞屋",
        "銷控表與銷售分析",
        "📅 VIP 預約名單",
        "交易明細",
        "新聞動態",
        "總體與房市指標",
    ])
    tab_board = None
else:
    tab1, tab_3d, tab_board, tab_matrix, tab_appt, tab2, tab3, tab_macro = st.tabs([
        "戰情總覽",
        "🏠 3D 自主賞屋",
        "🖼️ 銷售電子表板",
        "銷控表與銷售分析",
        "📅 VIP 預約名單",
        "交易明細",
        "新聞動態",
        "總體與房市指標",
    ])


def _jump_to_case(opt_label: str):
    st.session_state["selected_opt_label"] = opt_label


# === TAB 1：戰情總覽 ===
with tab1:
    if auto_msgs:
        st.caption(" / ".join(auto_msgs))

    row1_left, row1_right = st.columns([1.05, 1.05], gap="small")
    with row1_left:
        st.markdown(
            f"""
            <div class="bento-card">
                <div>
                    <div class="hero-head">
                        <span class="hero-title">{display_title}</span>
                        <span class="hero-tag">{deal_mode}・{district}</span>
                    </div>
                    <div class="hero-kpi-row">
                        <div>
                            <span class="hero-big-num">{avg_unit:.1f}</span><span class="hero-big-unit">萬/坪</span>
                            <div class="hero-sub-label">平均成交單價（扣車位）</div>
                        </div>
                        <div style="text-align:right;">
                            <span class="hero-speed-num">{avg_monthly_sales:.1f}</span><span class="hero-speed-unit">戶/月</span>
                            <div class="hero-sub-label">平均月去化戶數</div>
                        </div>
                    </div>
                </div>
                <div class="mini-grid">
                    <div class="mini-chip"><div class="mini-label">單價區間</div><div class="mini-val">{min_unit:.1f}–{max_unit:.1f}<span class="mini-unit">萬</span></div></div>
                    <div class="mini-chip"><div class="mini-label">平均總價</div><div class="mini-val">{avg_total:,.0f}<span class="mini-unit">萬</span></div></div>
                    <div class="mini-chip"><div class="mini-label">車位均價</div><div class="mini-val">{park_chip}<span class="mini-unit">萬</span></div></div>
                    <div class="mini-chip"><div class="mini-label">累計成交</div><div class="mini-val">{n_filtered}<span class="mini-unit">筆（{sum_billion:.1f}億）</span></div></div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with row1_right:
        with st.container(border=True):
            st.markdown(
                f"<span style='font-size:1.12rem;font-weight:800;color:{T['text']};'>每月成交趨勢與單價走勢</span>  \n"
                f"<span style='font-size:0.84rem;color:{T['muted']};'>{first_ym} – {latest_ym} 交易筆數與單價走勢</span>",
                unsafe_allow_html=True,
            )
            monthly = (
                case_df.groupby("交易年月")
                .agg(交易筆數=("門牌", "count"), 平均單價=("扣車位單價", "mean"))
                .reset_index()
                .sort_values("交易年月")
            )
            fig = go.Figure()
            fig.add_trace(
                go.Bar(
                    x=monthly["交易年月"],
                    y=monthly["交易筆數"],
                    name="交易筆數",
                    marker_color="#2563EB",
                    width=0.58,
                    text=monthly["交易筆數"].astype(str),
                    textposition="outside",
                    textfont=dict(size=12, color="#0F172A", family="Microsoft JhengHei"),
                    yaxis="y1",
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=monthly["交易年月"],
                    y=monthly["平均單價"].round(1),
                    name="平均單價 (萬/坪)",
                    mode="lines+markers",
                    line=dict(color="#E11D48", width=2.8, shape="spline"),
                    marker=dict(size=8, color="#FFFFFF", line=dict(color="#E11D48", width=2.6)),
                    yaxis="y2",
                )
            )
            max_cnt_y = max(int(monthly["交易筆數"].max()), 1) if not monthly.empty else 10
            max_u_y = max(float(monthly["平均單價"].max()), 10.0) if not monthly.empty else 100.0
            fig.update_layout(
                height=272,
                plot_bgcolor=T["card_bg"],
                paper_bgcolor=T["card_bg"],
                showlegend=True,
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
                xaxis=dict(type="category", title="", tickfont=dict(size=12, color=T["muted"])),
                yaxis=dict(
                    title="交易筆數",
                    title_font=dict(size=12, color="#2563EB"),
                    showgrid=False,
                    range=[0, max_cnt_y * 1.25],
                    tickfont=dict(size=12, color=T["muted"]),
                ),
                yaxis2=dict(
                    title="單價 (萬/坪)",
                    title_font=dict(size=12, color="#E11D48"),
                    overlaying="y",
                    side="right",
                    showgrid=False,
                    range=[0, max_u_y * 1.25],
                    tickfont=dict(size=12, color=T["muted"]),
                ),
                margin=dict(l=40, r=40, t=28, b=22),
            )
            st.plotly_chart(fig, use_container_width=True)

    if is_area_view:
        # === 首頁互動式 2D → 3D 雙北建案大地圖（樓高由基本資料匯入） ===
        with st.container(border=True):
            map_hdr_l, map_hdr_m, map_hdr_r = st.columns([2.5, 1.0, 1.2])
            with map_hdr_l:
                st.markdown(
                    f"<div style='font-size:1.12rem;font-weight:800;color:{T['spec_title']};'>"
                    f"🗺️ {dist_label}｜2D → 3D 建案實價量體大地圖</div>"
                    f"<div style='font-size:0.80rem;color:{T['muted']};'>"
                    f"預設 2D 總覽，滾輪放大或點選任一建案自動傾斜變 3D 大樓（樓高依基本資料地上樓層 × 3.4m 匯入）</div>",
                    unsafe_allow_html=True,
                )
            with map_hdr_m:
                map_limit = st.selectbox(
                    "地圖顯示案數",
                    [60, 150, 300, 600, 1500],
                    index=1,
                    label_visibility="collapsed",
                    key=f"map3d_limit_{deal_mode}",
                    format_func=lambda x: f"顯示前 {x} 案",
                )
            with map_hdr_r:
                btn_batch_geo = st.button(
                    "📍 補齊本頁精準地號座標",
                    key=f"btn_batch_geo_{deal_mode}",
                    use_container_width=True,
                    help="透過國土測繪中心 176351 地號 + 實登門牌自動補齊未定位建案並寫入 Supabase",
                )

            cloud_geo_map = dict(load_cloud_geo_cache())
            map_top_df = case_stats_df.head(int(map_limit)).copy()

            _first_addr_map = df.groupby("建案名稱")["門牌"].first().to_dict() if "門牌" in df.columns else {}
            _tf_col = "總樓層" if "總樓層" in df.columns else ("total_floors" if "total_floors" in df.columns else None)
            _tf_map = df.groupby("建案名稱")[_tf_col].apply(list).to_dict() if _tf_col else {}
            _fl_map = df.groupby("建案名稱")["樓層"].apply(list).to_dict() if "樓層" in df.columns else {}

            if btn_batch_geo:
                _todo_rows = []
                for _, _mr in map_top_df.iterrows():
                    _cn = str(_mr["建案名稱"])
                    _ex = cloud_geo_map.get(_cn)
                    _is_good = isinstance(_ex, dict) and _ex.get("source") in (
                        "manual", "nlsc_landno", "nlsc_doorplate", "arcgis", "nominatim", "nlsc_road"
                    )
                    if not _is_good:
                        _todo_rows.append((_cn, str(_mr["行政區"] or "")))
                if not _todo_rows:
                    st.success("本頁所有建案皆已完成精準地號／門牌定位！")
                else:
                    _batch = _todo_rows[:25]
                    _prog = st.progress(0.0, text=f"正在透過國土測繪中心 176351 地號與實登門牌定位（共 {len(_batch)} 案）...")
                    _hit_cnt = 0
                    for _bi, (_cn, _cdist) in enumerate(_batch, start=1):
                        _bs = lookup_176351_spec(presale_backup_df, _cn, _cdist)
                        _sb_p = sb_projects_map.get(_cn, {})
                        _ov_c = spec_overrides.get(_cn, {})
                        _land_s = _ov_c.get("地號") or _bs.get("地號") or _sb_p.get("land_no") or ""
                        _door_s = _ov_c.get("基地位置") or _first_addr_map.get(_cn, "") or _bs.get("基地位置") or ""
                        _rec = resolve_case_location(
                            case_key=_cn,
                            district=_cdist,
                            land_no=str(_land_s),
                            doorplate=str(_door_s),
                            geo_cache=cloud_geo_map,
                            dist_centers=DIST_CENTERS,
                            on_save=save_cloud_geo_record,
                            force_refresh=True,
                        )
                        if _rec.get("source") not in ("dist_fallback", "miss"):
                            _hit_cnt += 1
                        _prog.progress(_bi / len(_batch), text=f"已定位 {_bi}/{len(_batch)}：{_cn}（{_rec.get('source')}）")
                    _prog.empty()
                    st.success(f"本批完成精準定位 {_hit_cnt}/{len(_batch)} 案並已同步至 Supabase `case_geo_cache`！")
                    st.rerun()

            import math as _math
            map_cases_payload = []
            exact_geo_cnt = 0
            for _, mr in map_top_df.iterrows():
                cn = str(mr["建案名稱"])
                cdist = str(mr["行政區"] or "")
                bs = lookup_176351_spec(presale_backup_df, cn, cdist)
                sb_p = sb_projects_map.get(cn, {})
                ov_c = spec_overrides.get(cn, {})
                land_s = str(ov_c.get("地號") or bs.get("地號") or sb_p.get("land_no") or "")
                door_s = str(ov_c.get("基地位置") or _first_addr_map.get(cn, "") or bs.get("基地位置") or "")

                cached_rec = cloud_geo_map.get(cn)
                if isinstance(cached_rec, dict) and _geo_in_taipei_bounds(cached_rec.get("lat", 0), cached_rec.get("lon", 0)):
                    rec = cached_rec
                elif len(map_cases_payload) < 8:
                    rec = resolve_case_location(
                        case_key=cn,
                        district=cdist,
                        land_no=land_s,
                        doorplate=door_s,
                        geo_cache=cloud_geo_map,
                        dist_centers=DIST_CENTERS,
                        on_save=save_cloud_geo_record,
                    )
                else:
                    dk = cdist.replace("臺", "台").strip()
                    dc = DIST_CENTERS.get(dk, [25.033964, 121.564468])
                    _ang = len(map_cases_payload) * 2.39996
                    _rad = 0.0012 + (len(map_cases_payload) % 7) * 0.00055
                    rec = {
                        "lat": dc[0] + _math.sin(_ang) * _rad,
                        "lon": dc[1] + _math.cos(_ang) * _rad,
                        "bbox": None,
                        "source": "dist_fallback",
                        "query_text": dk,
                    }

                if rec.get("source") in ("manual", "nlsc_landno", "nlsc_doorplate", "arcgis", "nominatim", "nlsc_road"):
                    exact_geo_cnt += 1

                floors_num = extract_building_floors(
                    ov_floor_text=ov_c.get("樓層規劃", ""),
                    backup_floor_text=bs.get("樓層規劃", ""),
                    sb_project_floors=sb_p.get("floors", ""),
                    sb_project_units=sb_p.get("total_units", ""),
                    lvr_total_floors_series=pd.Series(_tf_map.get(cn, [])) if cn in _tf_map else None,
                    lvr_floor_series=pd.Series(_fl_map.get(cn, [])) if cn in _fl_map else None,
                )
                map_cases_payload.append({
                    "name": cn,
                    "district": cdist,
                    "lat": rec["lat"],
                    "lon": rec["lon"],
                    "bbox": rec.get("bbox"),
                    "floors": floors_num,
                    "avg_unit": float(mr.get("平均單價", 0) or 0),
                    "cnt": int(mr["筆數"]),
                    "source": rec.get("source", "dist_fallback"),
                    "query_text": rec.get("query_text", ""),
                    "viewer_url": viewer_url_for_case(cn),
                    "land_no": land_s,
                    "doorplate": door_s,
                })

            if map_cases_payload:
                _exact_pts = [c for c in map_cases_payload if c["source"] != "dist_fallback"]
                _ref_pts = _exact_pts if _exact_pts else map_cases_payload
                _avg_lat = sum(c["lat"] for c in _ref_pts) / len(_ref_pts)
                _avg_lon = sum(c["lon"] for c in _ref_pts) / len(_ref_pts)
                _init_z = 12.6 if (selected_dists and len(selected_dists) <= 3) else 11.3
                map_html = build_maplibre_3d_html(
                    map_cases_payload,
                    center=[_avg_lat, _avg_lon],
                    initial_zoom=_init_z,
                    initial_3d=False,
                    height_px=520,
                    single_case_mode=False,
                )
                st_components.html(map_html, height=530)
                st.caption(
                    f"已建置 {len(map_cases_payload)} 棟 3D 建築量體（精準地號／門牌定位：{exact_geo_cnt} 案；"
                    f"點擊右上「📍 補齊本頁精準地號座標」可批次補齊剩餘案子並永久存入 Supabase）。"
                )

        with st.container(border=True):
            rk_h1, rk_h2 = st.columns([2.8, 1.2])
            with rk_h1:
                st.markdown(
                    f"<div style='font-size:1.12rem;font-weight:800;color:{T['spec_title']};'>"
                    f"🏆 {deal_mode}熱銷建案排行榜（Top 10）</div>"
                    f"<div style='font-size:0.80rem;color:{T['muted']};'>依所選區域與時間即時統計・點擊右側「查看」進入個案深度分析</div>",
                    unsafe_allow_html=True,
                )
            with rk_h2:
                list_sort = st.radio(
                    "排序方式",
                    ["成交筆數", "成交單價"],
                    horizontal=True,
                    label_visibility="collapsed",
                    key=f"list_sort_{deal_mode}",
                )

            list_df = case_stats_df.sort_values(
                ["平均單價", "建案名稱"] if list_sort == "成交單價" else ["筆數", "建案名稱"],
                ascending=[False, True],
            ).head(10)
            max_metric_val = (
                max(float(list_df["平均單價"].max()), 1.0)
                if list_sort == "成交單價" and not list_df.empty
                else max(int(list_df["筆數"].max()), 1) if not list_df.empty else 1
            )
            for rank_idx, (_, cr) in enumerate(list_df.iterrows(), start=1):
                cn = str(cr["建案名稱"])
                raw_d = str(cr["行政區"] or "")
                city_short = "新北" if "新北" in raw_d else ("台北" if ("台北" in raw_d or "臺北" in raw_d) else "")
                pill_cls = "city-pill-tpe" if city_short == "台北" else "city-pill"
                dist_short = re.sub(r"^(台北市|臺北市|新北市)", "", raw_d).strip()
                cnt = int(cr["筆數"])
                avg_u_c = float(cr.get("平均單價", 0) or 0)
                bar_pct = int(
                    min(100, max(10, ((avg_u_c if list_sort == "成交單價" else cnt) / max_metric_val) * 100))
                )
                badge_cls = f"rank-{rank_idx}" if rank_idx <= 3 else "rank-n"
                opt_target = case_label_map.get(cn, default_area_opt)
                col_card, col_act = st.columns([6.2, 0.95], vertical_alignment="center")
                with col_card:
                    st.markdown(
                        f'<div class="case-row-card">'
                        f'<div class="case-row-left">'
                        f'<span class="rank-badge {badge_cls}">{rank_idx:02d}</span>'
                        f'<div class="case-info-col">'
                        f'<div class="case-name-line">'
                        f'<span class="case-name-txt">{html.escape(cn)}</span>'
                        f'<span class="{pill_cls}">{city_short} · {html.escape(dist_short)}</span>'
                        f'</div>'
                        f'<div class="case-dist-line">'
                        f'<span class="case-bar-track"><span class="case-bar-fill" style="width:{bar_pct}%;"></span></span>'
                        f'<span>{"單價領先比例" if list_sort == "成交單價" else "成交熱度比例"} {bar_pct}%</span>'
                        f'</div>'
                        f'</div></div>'
                        f'<div class="case-metrics-right">'
                        f'<div class="case-metric-box"><div class="case-metric-lbl">成交均價</div>'
                        f'<div class="case-metric-price">{avg_u_c:.1f}<span class="case-metric-u">萬/坪</span></div></div>'
                        f'<div class="case-metric-box"><div class="case-metric-lbl">實登筆數</div>'
                        f'<div class="case-metric-cnt">{cnt:,}<span class="case-metric-u">筆</span></div></div>'
                        f'</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                with col_act:
                    st.button(
                        "查看 →",
                        key=f"jump_{deal_mode}_{cn}",
                        on_click=_jump_to_case,
                        args=(opt_target,),
                        use_container_width=True,
                    )

            with st.expander("📑 多案基本資料＋選配總體指標一鍵匯出 PPT", expanded=True):
                multi_candidates = sorted(df["建案名稱"].dropna().unique().tolist())
                multi_selected = st.multiselect(
                    "勾選要匯出的建案（可選多個）",
                    multi_candidates,
                    max_selections=12,
                    key=f"multi_pptx_cases_{deal_mode}",
                )
                selected_macros_pptx = st.multiselect(
                    "選配：帶入 PPT 的總體與房市指標（每項獨立一頁＋折線圖）",
                    MACRO_PAGES,
                    default=["CPI（消費者物價指數）", "營造工程物價指數", "五大行庫房貸利率"],
                    key=f"multi_pptx_macros_{deal_mode}",
                )
                if multi_selected and PPTX_AVAILABLE:
                    if st.button("📊 一鍵匯出多案 PPT", type="primary", key=f"btn_multi_pptx_{deal_mode}"):
                        from pptx.util import Inches, Pt
                        prs_out = Presentation()
                        prs_out.slide_width, prs_out.slide_height = Inches(13.333), Inches(7.5)
                        blank_out = prs_out.slide_layouts[6]
                        macro_cache = _macro_load_cache()
                        entries = []

                        # === 精裝封面頁 ===
                        s_cov = prs_out.slides.add_slide(blank_out)
                        s_cov.background.fill.solid()
                        s_cov.background.fill.fore_color.rgb = RGBColor(0x0F, 0x17, 0x2A)
                        _add_rect_bar(s_cov, Inches(0.0), Inches(0.0), Inches(0.28), Inches(7.5), "B89758")
                        _add_rect_bar(s_cov, Inches(0.95), Inches(2.22), Inches(1.4), Inches(0.06), "B89758")
                        tb_k = s_cov.shapes.add_textbox(Inches(0.95), Inches(1.55), Inches(11.2), Inches(0.5))
                        rk_c = tb_k.text_frame.paragraphs[0].add_run()
                        rk_c.text = "EXECUTIVE PROPERTY INTELLIGENCE REPORT"
                        rk_c.font.name, rk_c.font.size, rk_c.font.bold = "Microsoft JhengHei", Pt(12), True
                        rk_c.font.color.rgb = RGBColor(0xD4, 0xAF, 0x37)

                        tb_t = s_cov.shapes.add_textbox(Inches(0.95), Inches(2.45), Inches(11.4), Inches(1.3))
                        tb_t.text_frame.word_wrap = True
                        rt_c = tb_t.text_frame.paragraphs[0].add_run()
                        rt_c.text = f"雙北{deal_mode}競品深度分析與總體指標簡報"
                        rt_c.font.name, rt_c.font.size, rt_c.font.bold = "Noto Serif TC", Pt(36), True
                        rt_c.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

                        tb_sub = s_cov.shapes.add_textbox(Inches(0.95), Inches(3.85), Inches(11.2), Inches(1.6))
                        tb_sub.text_frame.word_wrap = True
                        rs_c = tb_sub.text_frame.paragraphs[0].add_run()
                        rs_c.text = (
                            f"涵蓋建案（{len(multi_selected)} 案，每案完整 4 頁深度報告）："
                            + "、".join(multi_selected)
                            + (f"\n總體與房市指標：{len(selected_macros_pptx)} 項趨勢專頁" if selected_macros_pptx else "")
                        )
                        rs_c.font.name, rs_c.font.size = "Microsoft JhengHei", Pt(13)
                        rs_c.font.color.rgb = RGBColor(0xCB, 0xD5, 0xE1)

                        tb_ft = s_cov.shapes.add_textbox(Inches(0.95), Inches(6.55), Inches(11.2), Inches(0.45))
                        rf_c = tb_ft.text_frame.paragraphs[0].add_run()
                        rf_c.text = f"產出日期：{now_tw().strftime('%Y-%m-%d %H:%M')}（台灣時間）  ｜  資料來源：內政部實價登錄 & 176351 預售屋備查"
                        rf_c.font.name, rf_c.font.size = "Microsoft JhengHei", Pt(10)
                        rf_c.font.color.rgb = RGBColor(0x94, 0xA3, 0xB8)

                        for cn in multi_selected:
                            sub = df[df["建案名稱"] == cn].copy()
                            if exclude_bad and "是否排除" in sub.columns:
                                sub = sub[sub["是否排除"] != "是"]
                            if exclude_special and "備註" in sub.columns:
                                sub = sub[~sub["備註"].astype(str).str.contains("露|特|裝", na=False)]
                            sub["_net_ping"] = (sub["建坪"] - sub["車位坪"]).apply(round_half_up_1)
                            sub["_bucket"] = sub["_net_ping"].apply(ping_bucket_label)
                            m_map = sub.groupby("交易年月")["建案名稱"].count().to_dict()
                            b_map = {
                                b: {
                                    "cnt": int(len(sub[sub["_bucket"] == b])),
                                    "avg_price": float(sub[sub["_bucket"] == b]["總價(萬)"].mean()),
                                }
                                for b in PING_BUCKETS
                                if not sub[sub["_bucket"] == b].empty
                            }
                            sub_dist = sub["行政區"].iloc[0] if len(sub) > 0 else ""
                            sub_yms = sorted([y for y in sub["交易年月"].dropna().unique() if "-" in str(y)])
                            s_f_ym = sub_yms[0] if sub_yms else "-"
                            s_l_ym = sub_yms[-1] if sub_yms else "-"
                            s_spec, s_max_tf = build_spec_from_moi(sub, sub_dist, s_f_ym, s_l_ym)
                            b_spec = lookup_176351_spec(presale_backup_df, cn, sub_dist)
                            ov_c = spec_overrides.get(cn, {})
                            s_avg_u = float(sub["扣車位單價"].mean()) if not sub.empty else 0.0
                            s_park = sub[sub["車位價(萬)"] > 0]["車位價(萬)"].mean() if (not sub.empty and (sub["車位價(萬)"] > 0).any()) else 0.0
                            s_roc = int(s_l_ym[:4]) - 1911 if len(s_l_ym) >= 4 and s_l_ym[:4].isdigit() else latest_roc_yr
                            s_specs_lines = [
                                f"建照/使照號碼：{format_license_no(ov_c.get('建照/使照號碼') or b_spec.get('建照/使照號碼') or '未綁定')}",
                                f"投資興建：{strip_owner_name(ov_c.get('投資興建') or b_spec.get('投資興建') or '待補齊')}",
                                f"基地位置：{ov_c.get('基地位置') or s_spec.get('基地位置') or b_spec.get('基地位置') or '待補齊'}",
                                f"使用分區：{ov_c.get('使用分區') or b_spec.get('使用分區') or '待補齊'}",
                                f"基地面積：{ov_c.get('基地面積') or b_spec.get('基地面積') or '待補齊'}",
                                f"建築設計：{ov_c.get('建築設計') or b_spec.get('建築設計') or '待補齊'}",
                                f"營造公司：{ov_c.get('營造公司') or b_spec.get('營造公司') or '待補齊'}",
                                f"房屋結構：{ov_c.get('房屋結構') or b_spec.get('房屋結構') or 'RC'}",
                                f"樓層規劃：{ov_c.get('樓層規劃') or b_spec.get('樓層規劃') or s_spec.get('樓層規劃') or '待補齊'}",
                                f"棟戶規劃：{ov_c.get('棟戶規劃') or b_spec.get('棟戶規劃') or f'實登已揭露 {len(sub)} 戶'}",
                                f"坪數規劃：{ov_c.get('坪數規劃') or s_spec.get('坪數規劃') or '待補齊'}",
                                f"成交價格：{s_roc}年實登{len(sub)}筆均{s_avg_u:.1f}萬" + (f"，車位均{s_park:.0f}萬" if s_park > 0 else ""),
                                f"公設比：{ov_c.get('公設比') or s_spec.get('實測公設比') or '待補齊'}",
                                f"完工日期：{ov_c.get('完工日期') or '施工中 / 未核使'}",
                                f"推案時間：{ov_c.get('推案時間') or (s_f_ym.replace('-', '年') + '月' if '-' in s_f_ym else '待補齊')}",
                            ]
                            s_struct = build_unit_type_summary(sub)
                            s_periods = analyze_period_windows(sub, anchor_df=sub)
                            s_insights = analyze_sales_pacing(sub, s_struct)
                            s_fp = calc_floor_premium(sub)
                            s_piv = sub.copy()
                            s_piv["樓層數"] = s_piv["樓層"].apply(parse_floor_num)
                            s_piv["橫軸戶別"] = s_piv["戶號"].astype(str).str.strip().replace("nan", "")
                            s_units = sorted([u for u in s_piv["橫軸戶別"].unique() if u], key=natural_sort_key)
                            s_grid = {}
                            s_area_row, s_price_row = {}, {}
                            s_max_f = int(s_piv["樓層數"].max()) if not s_piv.empty and s_piv["樓層數"].max() > 0 else 15
                            for u in s_units:
                                su = s_piv[s_piv["橫軸戶別"] == u]
                                s_area_row[u] = f"{(su['建坪'] - su.get('車位坪', 0)).mean():.1f}坪" if not su.empty else "-"
                                s_price_row[u] = f"{su['總價(萬)'].mean():,.0f}萬" if not su.empty else "-"
                                col_cells = []
                                for f in range(s_max_f, 0, -1):
                                    r_hit = su[su["樓層數"] == f].sort_values("交易年月", ascending=False)
                                    if len(r_hit) > 0:
                                        r0 = r_hit.iloc[0]
                                        ym_s = str(r0["交易年月"])
                                        flag_s = "115*" if ("2026" in ym_s or "115" in ym_s) else ""
                                        col_cells.append(f"{flag_s}{float(r0['扣車位單價']):.2f}萬")
                                    else:
                                        col_cells.append("")
                                s_grid[u] = col_cells
                            s_mat = pd.DataFrame(s_grid, index=[f"{f}F" for f in range(s_max_f, 0, -1)]) if s_units else pd.DataFrame()
                            m_ref = media_meta.get(cn) or {}
                            p_path = _ensure_local_media_file(m_ref.get("perspective", ""), cn, "perspective")
                            f_path = _ensure_local_media_file(m_ref.get("floorplan", ""), cn, "floorplan")
                            # 直接共用 prs_out 繪製每案完整 4 頁（含平面圖 5 頁），避免跨 Presentation 複製 XML 導致破圖或只剩一頁
                            append_case_slides_to_prs(
                                prs_out,
                                cn, s_specs_lines, ov_c.get("個案特色", ""), p_path, f_path,
                                s_struct, s_periods, s_mat, unit_area_row=s_area_row, avg_price_row=s_price_row,
                                total_cnt=len(sub), avg_unit=s_avg_u, latest_roc_yr=s_roc,
                                case_df=sub, pacing_insights=s_insights, fp_info=s_fp,
                            )
                            entries.append({
                                "name": cn,
                                "dist": sub_dist,
                                "cnt": len(sub),
                                "avg_u": s_avg_u,
                                "avg_p": float(sub["總價(萬)"].mean()) if not sub.empty else 0.0,
                                "monthly_map": m_map,
                                "bucket_map": b_map,
                            })

                        # 總體指標：每項獨立一頁＋折線圖＋每個點標數值（無右側欄位）
                        s_map = macro_cache.get("series") or {}
                        for name in selected_macros_pptx:
                            sm = prs_out.slides.add_slide(blank_out)
                            sm.background.fill.solid()
                            sm.background.fill.fore_color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                            _add_rect_bar(sm, Inches(0.50), Inches(0.24), Inches(0.06), Inches(0.46), "B89758")
                            tb_mt = sm.shapes.add_textbox(Inches(0.68), Inches(0.18), Inches(9.2), Inches(0.56))
                            tb_mt.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
                            rt = tb_mt.text_frame.paragraphs[0].add_run()
                            rt.text, rt.font.name, rt.font.size, rt.font.bold = name, "Noto Serif TC", Pt(24), True
                            rt.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

                            tb_ms = sm.shapes.add_textbox(Inches(9.9), Inches(0.18), Inches(2.93), Inches(0.56))
                            tb_ms.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
                            p_ms = tb_ms.text_frame.paragraphs[0]
                            p_ms.alignment = PP_ALIGN.RIGHT
                            r_ms = p_ms.add_run()
                            r_ms.text = "MACRO INDICATOR"
                            r_ms.font.name, r_ms.font.size, r_ms.font.bold = "Microsoft JhengHei", Pt(10.5), True
                            r_ms.font.color.rgb = RGBColor(0xB8, 0x97, 0x58)
                            _add_rect_bar(sm, Inches(0.50), Inches(0.78), Inches(12.33), Inches(0.015), "E2E8F0")

                            rows_m = s_map.get(name) or MACRO_DEFAULT_SERIES.get(name) or []
                            src_m, stance_m, impact_m = MACRO_META.get(name, ("-", "中性", ""))
                            _latest_v_txt = "-"
                            _delta_txt = ""
                            if rows_m:
                                _df_tmp = pd.DataFrame(rows_m)
                                _nums = pd.to_numeric(_df_tmp["數值"], errors="coerce").dropna().tolist()
                                _unit_m = str(_df_tmp["單位"].iloc[-1]) if "單位" in _df_tmp.columns and len(_df_tmp) else ""
                                _per_m = str(_df_tmp["期間"].iloc[-1]) if "期間" in _df_tmp.columns and len(_df_tmp) else ""
                                if _nums:
                                    _latest_v_txt = f"{_nums[-1]:.2f}{_unit_m}（{_per_m}）"
                                    if len(_nums) >= 2:
                                        _diff = _nums[-1] - _nums[-2]
                                        _delta_txt = f"較前期 {_diff:+.2f}"

                            _add_rect_bar(sm, Inches(0.50), Inches(0.92), Inches(3.25), Inches(0.76), "1E3A5F")
                            tb_kpi = sm.shapes.add_textbox(Inches(0.66), Inches(0.98), Inches(2.95), Inches(0.64))
                            tb_kpi.text_frame.word_wrap = True
                            p_k1 = tb_kpi.text_frame.paragraphs[0]
                            rk1 = p_k1.add_run()
                            rk1.text = f"最新數據  {_delta_txt}"
                            rk1.font.name, rk1.font.size = "Microsoft JhengHei", Pt(9.0)
                            rk1.font.color.rgb = RGBColor(0xD4, 0xAF, 0x37)
                            p_k2 = tb_kpi.text_frame.add_paragraph()
                            rk2 = p_k2.add_run()
                            rk2.text = _latest_v_txt
                            rk2.font.name, rk2.font.size, rk2.font.bold = "Microsoft JhengHei", Pt(14.0), True
                            rk2.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

                            _add_rect_bar(sm, Inches(3.90), Inches(0.92), Inches(8.93), Inches(0.76), "F8FAFC", line_hex="E2E8F0")
                            _add_rect_bar(sm, Inches(3.90), Inches(0.92), Inches(0.06), Inches(0.76), "B89758")
                            tb_ri = sm.shapes.add_textbox(Inches(4.08), Inches(0.97), Inches(8.62), Inches(0.66))
                            tb_ri.text_frame.word_wrap = True
                            tb_ri.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
                            ri_txt = tb_ri.text_frame.paragraphs[0].add_run()
                            ri_txt.text = f"市場研判：{stance_m}  ｜  來源：{src_m}\n房市關聯：{impact_m}"
                            ri_txt.font.name, ri_txt.font.size = "Microsoft JhengHei", Pt(10.0)
                            ri_txt.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

                            if rows_m:
                                df_p = pd.DataFrame(rows_m)
                                cdata = CategoryChartData()
                                cdata.categories = df_p["期間"].astype(str).tolist()
                                cdata.add_series(name, pd.to_numeric(df_p["數值"], errors="coerce").fillna(0).tolist())
                                ch = sm.shapes.add_chart(
                                    XL_CHART_TYPE.LINE_MARKERS,
                                    Inches(0.50), Inches(1.86), Inches(12.33), Inches(5.12), cdata,
                                ).chart
                                ch.has_legend = False
                                ser = ch.series[0]
                                ser.format.line.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)
                                ser.format.line.width = Pt(2.6)
                                ser.has_data_labels = True
                                ser.data_labels.position = XL_LABEL_POSITION.TOP
                                ser.data_labels.font.name = "Microsoft JhengHei"
                                ser.data_labels.font.size = Pt(10.0)
                                ser.data_labels.font.bold = True
                                ser.data_labels.font.color.rgb = RGBColor(0xB4, 0x53, 0x09)
                                try:
                                    ch.category_axis.tick_labels.font.size = Pt(9.5)
                                    ch.value_axis.tick_labels.font.size = Pt(9.5)
                                    ch.value_axis.major_gridlines.format.line.color.rgb = RGBColor(0xE2, 0xE8, 0xF0)
                                except Exception:
                                    pass

                        # 倒數第 2 頁：每月去化總表（不含生活圈、含合計與均去化）
                        s_mo = prs_out.slides.add_slide(blank_out)
                        s_mo.background.fill.solid()
                        s_mo.background.fill.fore_color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                        _add_rect_bar(s_mo, Inches(0.50), Inches(0.24), Inches(12.33), Inches(0.58), "1E3A5F")
                        rmo = s_mo.shapes.add_textbox(Inches(0.68), Inches(0.28), Inches(11.9), Inches(0.50)).text_frame.paragraphs[0].add_run()
                        rmo.text, rmo.font.name, rmo.font.size, rmo.font.bold = "匯出個案每月實價登錄戶數與去化總表", "Microsoft JhengHei", Pt(20), True
                        rmo.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                        yms = sorted({ym for e in entries for ym in e["monthly_map"].keys()})[-10:]
                        cols_m = ["排名", "建案名稱"] + yms + ["合計", "平均去化"]
                        tmo = s_mo.shapes.add_table(len(entries) + 2, len(cols_m), Inches(0.50), Inches(1.02), Inches(12.33), Inches(5.95)).table
                        tmo.columns[0].width, tmo.columns[1].width = Inches(0.75), Inches(2.55)
                        ow = Inches((12.33 - 3.30 - 1.85) / max(len(yms), 1))
                        for ci in range(2, 2 + len(yms)):
                            tmo.columns[ci].width = ow
                        tmo.columns[-2].width, tmo.columns[-1].width = Inches(0.92), Inches(0.93)
                        for ci, h in enumerate(cols_m):
                            _style_cell(tmo.cell(0, ci), h, size=9.5, bold=True, color="FFFFFF", bg="1E3A5F")
                        col_tots = [0] * len(yms)
                        grand_tot = 0
                        for ri, e in enumerate(entries, start=1):
                            bg = "FFFFFF" if ri % 2 == 1 else "F8FAFC"
                            _style_cell(tmo.cell(ri, 0), str(ri), size=9.5, bold=True, bg=bg)
                            _style_cell(tmo.cell(ri, 1), e["name"], size=9.5, bold=True, bg=bg, align=PP_ALIGN.LEFT)
                            row_tot = 0
                            for yi, ym in enumerate(yms):
                                v = int(e["monthly_map"].get(ym, 0))
                                row_tot += v
                                col_tots[yi] += v
                                _style_cell(tmo.cell(ri, 2 + yi), str(v) if v else "-", size=9.5, bg=bg)
                            grand_tot += row_tot
                            avg_pace = row_tot / max(len(yms), 1)
                            _style_cell(tmo.cell(ri, len(cols_m) - 2), f"{row_tot}", size=9.5, bold=True, color="1E3A5F", bg=bg)
                            _style_cell(tmo.cell(ri, len(cols_m) - 1), f"{avg_pace:.1f}", size=9.5, bold=True, color="B45309", bg=bg)
                        tr_i = len(entries) + 1
                        _style_cell(tmo.cell(tr_i, 0), "-", size=9.5, bold=True, color="FFFFFF", bg="1E3A5F")
                        _style_cell(tmo.cell(tr_i, 1), "合計 / 總平均", size=9.5, bold=True, color="FFFFFF", bg="1E3A5F", align=PP_ALIGN.LEFT)
                        for yi, ct in enumerate(col_tots):
                            _style_cell(tmo.cell(tr_i, 2 + yi), str(ct), size=9.5, bold=True, color="FFFFFF", bg="1E3A5F")
                        _style_cell(tmo.cell(tr_i, len(cols_m) - 2), str(grand_tot), size=9.5, bold=True, color="FFFFFF", bg="1E3A5F")
                        _style_cell(tmo.cell(tr_i, len(cols_m) - 1), f"{grand_tot / max(len(entries) * max(len(yms), 1), 1):.1f}", size=9.5, bold=True, color="FFFFFF", bg="1E3A5F")

                        # 最後 1 頁：扣車位坪數分級去化分析（不含規劃戶、補平均總價、完整美編）
                        s_bk = prs_out.slides.add_slide(blank_out)
                        s_bk.background.fill.solid()
                        s_bk.background.fill.fore_color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                        _add_rect_bar(s_bk, Inches(0.50), Inches(0.24), Inches(12.33), Inches(0.58), "1E3A5F")
                        rbk = s_bk.shapes.add_textbox(Inches(0.68), Inches(0.28), Inches(11.9), Inches(0.50)).text_frame.paragraphs[0].add_run()
                        rbk.text, rbk.font.name, rbk.font.size, rbk.font.bold = "匯出個案扣車位坪數分級去化分析（戶數／平均總價）", "Microsoft JhengHei", Pt(19), True
                        rbk.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                        cols_b = ["排名", "建案名稱", "平均總價"] + PING_BUCKETS
                        tbk = s_bk.shapes.add_table(len(entries) + 1, len(cols_b), Inches(0.50), Inches(1.02), Inches(12.33), Inches(5.95)).table
                        tbk.columns[0].width, tbk.columns[1].width, tbk.columns[2].width = Inches(0.70), Inches(2.25), Inches(1.13)
                        bw = Inches((12.33 - 4.08) / len(PING_BUCKETS))
                        for ci in range(3, len(cols_b)):
                            tbk.columns[ci].width = bw
                        for ci, h in enumerate(cols_b):
                            _style_cell(tbk.cell(0, ci), h, size=9.0, bold=True, color="FFFFFF", bg="1E3A5F")
                        for ri, e in enumerate(entries, start=1):
                            bg = "FFFFFF" if ri % 2 == 1 else "F8FAFC"
                            _style_cell(tbk.cell(ri, 0), str(ri), size=9.0, bold=True, bg=bg)
                            _style_cell(tbk.cell(ri, 1), e["name"], size=9.0, bold=True, bg=bg, align=PP_ALIGN.LEFT)
                            _style_cell(tbk.cell(ri, 2), f"{e['avg_p']:,.0f}萬" if e["avg_p"] > 0 else "-", size=9.0, bold=True, color="B45309", bg=bg)
                            for ci, b in enumerate(PING_BUCKETS, start=3):
                                info = e["bucket_map"].get(b)
                                txt = f"{info['cnt']}戶\n均{info['avg_price']:,.0f}萬" if info else "-"
                                _style_cell(tbk.cell(ri, ci), txt, size=8.5, bold=bool(info), bg=bg)

                        buf_out = io.BytesIO()
                        prs_out.save(buf_out)
                        st.session_state[f"multi_pptx_bytes_{deal_mode}"] = buf_out.getvalue()
                    if st.session_state.get(f"multi_pptx_bytes_{deal_mode}"):
                        st.download_button(
                            "⬇️ 下載多案業主簡報.pptx",
                            data=st.session_state[f"multi_pptx_bytes_{deal_mode}"],
                            file_name=f"雙北_{deal_mode}_多案簡報.pptx",
                            mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                            use_container_width=True,
                        )
    else:
        row2_left, row2_right = st.columns([1.05, 1.05], gap="small")
        with row2_left:
            with st.container(border=True):
                if audit_issues:
                    st.warning("⚠️ 資料稽核提醒：\n- " + "\n- ".join(audit_issues))
                else:
                    st.caption("✅ 三向對帳通過：無車位異常、無極端離群值、樓層與戶數無衝突。")

                st.markdown('<div class="spec-section-title">➢ 基本資料</div>', unsafe_allow_html=True)
                st.markdown(
                    '<div class="spec-list">'
                    + "".join(f'<div class="spec-row {"highlight" if hl else ""}">{k}：{v}</div>' for k, v, hl in spec_items)
                    + "</div>",
                    unsafe_allow_html=True,
                )
                if backup_spec:
                    st.caption("✅ 已套用 176351 預售建案備查資料補齊。")

                feat_text = ov.get("個案特色", "")
                st.markdown('<div class="spec-section-title">➢ 個案特色</div>', unsafe_allow_html=True)
                if feat_text.strip():
                    st.markdown(
                        '<ul class="spec-feat-ul">'
                        + "".join(f"<li>{line.strip()}</li>" for line in feat_text.splitlines() if line.strip())
                        + "</ul>",
                        unsafe_allow_html=True,
                    )
                else:
                    st.caption("尚未填寫個案特色，可於下方編輯或點擊一鍵補上基本資料。")

                if st.button("一鍵補上基本資料", key=f"autofill_{norm_selected_case}", use_container_width=True):
                    with st.spinner("正在查詢官方建照＋聯網 AI 補齊基地面積／建築設計／營造／公設比／完工日期..."):
                        spec_overrides, msgs = ensure_case_enriched_for_export(
                            norm_selected_case, clean_case_query, district, spec_overrides, force=True,
                            lic_no=lic_no, builder=lic_prop, base_loc=base_loc_val,
                        )
                        st.session_state["last_autofill_msgs"] = msgs or ["⚠️ 查無可回填的公開欄位。"]
                    st.rerun()

                for m_txt in st.session_state.get("last_autofill_msgs", []):
                    st.info(m_txt)

                with st.expander("素材上傳（外觀透視圖 / 平面圖）＆編輯基本資料"):
                    up_persp = st.file_uploader(
                        "上傳 3D 外觀透視圖（同步至雲端，僅此案顯示＆帶入 PPT 第 1 頁）",
                        type=["png", "jpg", "jpeg", "webp"],
                        key=f"up_p_{norm_selected_case}",
                    )
                    up_floor = st.file_uploader(
                        "上傳標準層／各戶平面圖（上傳後 PPT 自動多一頁平面圖）",
                        type=["png", "jpg", "jpeg", "webp"],
                        key=f"up_f_{norm_selected_case}",
                    )
                    up_model = st.file_uploader(
                        "上傳建案 3D 模型（GLB／GLTF，選用；未上傳則由資料自動生成量體）",
                        type=["glb", "gltf"],
                        key=f"up_m_{norm_selected_case}",
                    )
                    if st.button("💾 儲存並同步上傳圖片至 Supabase", key=f"btn_img_{norm_selected_case}", use_container_width=True):
                        if up_persp:
                            save_uploaded_media(norm_selected_case, "perspective", up_persp, media_meta)
                        if up_floor:
                            save_uploaded_media(norm_selected_case, "floorplan", up_floor, media_meta)
                        if up_model:
                            save_uploaded_media(norm_selected_case, "building_model", up_model, media_meta)
                        st.success("已同步儲存！僅此建案顯示。")
                        st.rerun()

                    with st.form(key=f"spec_ov_{norm_selected_case}"):
                        e_lic = st.text_input("建照/使照號碼（覆寫）", value=ov.get("建照/使照號碼", ""))
                        e_loc = st.text_input("基地位置（覆寫）", value=ov.get("基地位置", ""))
                        e_zone = st.text_input("使用分區（覆寫）", value=ov.get("使用分區", ""))
                        e_area = st.text_input("基地面積（覆寫）", value=ov.get("基地面積", ""))
                        e_arch = st.text_input("建築設計（覆寫）", value=ov.get("建築設計", ""))
                        e_build = st.text_input("營造公司（覆寫）", value=ov.get("營造公司", ""))
                        e_floor = st.text_input("樓層規劃（覆寫）", value=ov.get("樓層規劃", ""))
                        e_units = st.text_input("棟戶規劃（覆寫拆帳）", value=ov.get("棟戶規劃", ""))
                        e_ping = st.text_input("坪數規劃（覆寫）", value=ov.get("坪數規劃", ""))
                        e_ratio = st.text_input("公設比（覆寫）", value=ov.get("公設比", ""))
                        e_done = st.text_input("完工日期（覆寫）", value=ov.get("完工日期", ""))
                        e_launch = st.text_input("推案時間（覆寫）", value=ov.get("推案時間", ""))
                        e_feat = st.text_area("個案特色（一行一點）", value=feat_text, height=80)
                        if st.form_submit_button("💾 永久儲存基本資料覆寫", use_container_width=True):
                            spec_overrides[norm_selected_case] = {
                                "建照/使照號碼": e_lic,
                                "基地位置": e_loc,
                                "使用分區": e_zone,
                                "基地面積": e_area,
                                "建築設計": e_arch,
                                "營造公司": e_build,
                                "樓層規劃": e_floor,
                                "棟戶規劃": e_units,
                                "坪數規劃": e_ping,
                                "公設比": e_ratio,
                                "完工日期": e_done,
                                "推案時間": e_launch,
                                "個案特色": e_feat,
                            }
                            save_json_with_supabase(SPEC_OVERRIDE_FILE, spec_overrides, "case_spec_overrides", "case_key", "payload")
                            st.success("已儲存！")
                            st.rerun()

                with st.expander("🏠 3D 自主賞屋（發布與預覽）", expanded=False):
                    st.caption(
                        "把此案的棟別、戶別、坪數與成交單價發布到 3D 看屋前台，"
                        "客戶可用手機直接開啟，不需登入 Streamlit。"
                    )

                    model_ref = case_media.get("building_model", "")
                    if model_ref:
                        st.caption(f"已綁定 3D 模型：`{model_ref}`")
                    else:
                        st.caption("尚未上傳 GLB 模型，前台會以「量體模式」呈現棟別與戶別。")

                    if not VIEWER_BASE_URL:
                        st.warning(
                            "尚未設定 3D 前台網址。請在 Streamlit Secrets 加入 "
                            '`VIEWER_BASE_URL = "https://你的-viewer.vercel.app"` 後重新啟動。'
                        )
                    else:
                        st.caption(f"3D 前台：{VIEWER_BASE_URL}")

                    pub_col1, pub_col2 = st.columns([1.15, 1])
                    with pub_col1:
                        if st.button(
                            "🚀 發布此案到 3D 看屋",
                            key=f"btn_pub3d_{norm_selected_case}",
                            use_container_width=True,
                        ):
                            with st.spinner("正在寫入 Supabase..."):
                                ok_pub, msg_pub = publish_case_to_viewer(
                                    norm_selected_case,
                                    clean_case_query,
                                    case_df,
                                    model_url=model_ref,
                                )
                            if ok_pub:
                                st.success(msg_pub)
                            else:
                                st.error(msg_pub)
                    with pub_col2:
                        target_url_pub = viewer_url_for_case(norm_selected_case)
                        if target_url_pub:
                            st.link_button(
                                "👁️ 開啟 3D 看屋",
                                target_url_pub,
                                use_container_width=True,
                            )

                if PPTX_AVAILABLE:
                    pptx_state_key = f"pptx_bytes_{deal_mode}_{norm_selected_case}_{n_filtered}_{avg_unit:.1f}"
                    if st.button("📊 產生此案業主簡報 PPT", key=f"btn_gen_{pptx_state_key}", use_container_width=True):
                        with st.spinner("正在產生簡報 PPT..."):
                            st.session_state[pptx_state_key] = export_3slide_pptx(
                                selected_case,
                                [f"{k}：{v}" for k, v, _ in spec_items],
                                feat_text,
                                persp_local_for_pptx,
                                floorplan_local_for_pptx,
                                unit_summary_df,
                                period_rows,
                                matrix_export_df,
                                unit_area_row=unit_area_row_pptx,
                                avg_price_row=avg_price_row_pptx,
                                total_cnt=n_filtered,
                                avg_unit=avg_unit,
                                latest_roc_yr=latest_roc_yr,
                                case_df=case_df,
                                pacing_insights=pacing_insights,
                                fp_info=fp_info,
                            )
                    if st.session_state.get(pptx_state_key):
                        st.download_button(
                            "⬇️ 下載已產生的 PPT",
                            data=st.session_state[pptx_state_key],
                            file_name=f"{selected_case}_業主簡報.pptx",
                            mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                            use_container_width=True,
                        )
                else:
                    st.warning("尚未安裝 `python-pptx`，請於 `requirements.txt` 加入後點 Manage app → Reboot app。")

        with row2_right:
            with st.container(border=True):
                target_url_3d = viewer_url_for_case(norm_selected_case)
                if target_url_3d:
                    st.link_button(
                        "🏠 開啟 3D 自主賞屋",
                        target_url_3d,
                        use_container_width=True,
                    )
                if persp_ref:
                    st.markdown('<div class="spec-section-title">➢ 3D 外觀透視圖</div>', unsafe_allow_html=True)
                    st.image(persp_ref, use_container_width=True)
                if floorplan_ref:
                    st.markdown('<div class="spec-section-title">➢ 建案標準層平面圖</div>', unsafe_allow_html=True)
                    st.image(floorplan_ref, use_container_width=True)
                if not persp_ref and not floorplan_ref:
                    st.caption("尚未上傳此案專屬外觀透視圖或平面圖，可於左側展開區上傳並同步至雲端。")

                st.markdown('<div class="spec-section-title">➢ 基地位置小地圖</div>', unsafe_allow_html=True)
                geo_map_case = dict(load_cloud_geo_cache())
                sb_proj_case = sb_projects_map.get(norm_selected_case, {})
                raw_land_case = str(ov.get("地號") or backup_spec.get("地號") or sb_proj_case.get("land_no") or "").strip()
                raw_door_case = str(
                    ov.get("基地位置")
                    or (case_df["門牌"].iloc[0] if ("門牌" in case_df.columns and not case_df.empty) else "")
                    or base_loc_val
                ).strip()
                force_regeo = st.session_state.pop(f"force_regeo_{norm_selected_case}", False)
                case_geo_rec = resolve_case_location(
                    case_key=norm_selected_case,
                    district=district,
                    land_no=raw_land_case,
                    doorplate=raw_door_case,
                    geo_cache=geo_map_case,
                    dist_centers=DIST_CENTERS,
                    on_save=save_cloud_geo_record,
                    force_refresh=force_regeo,
                )
                case_coord = [case_geo_rec["lat"], case_geo_rec["lon"]] if case_geo_rec else None
                case_geo_src = case_geo_rec.get("source", "miss") if case_geo_rec else "miss"
                case_floors_num = extract_building_floors(
                    ov_floor_text=ov.get("樓層規劃", ""),
                    backup_floor_text=backup_spec.get("樓層規劃", ""),
                    sb_project_floors=sb_proj_case.get("floors", ""),
                    sb_project_units=sb_proj_case.get("total_units", ""),
                    lvr_total_floors_series=case_df["總樓層"] if "總樓層" in case_df.columns else None,
                    lvr_floor_series=case_df["樓層"] if "樓層" in case_df.columns else None,
                )
                if case_coord:
                    case_map_html = build_maplibre_3d_html(
                        [{
                            "name": selected_case,
                            "district": district,
                            "lat": case_coord[0],
                            "lon": case_coord[1],
                            "bbox": case_geo_rec.get("bbox"),
                            "floors": case_floors_num,
                            "avg_unit": float(avg_unit or 0),
                            "cnt": int(n_filtered),
                            "source": case_geo_src,
                            "query_text": case_geo_rec.get("query_text", ""),
                            "viewer_url": target_url_3d,
                            "land_no": raw_land_case,
                            "doorplate": raw_door_case,
                        }],
                        center=case_coord,
                        initial_zoom=16.0,
                        initial_3d=True,
                        height_px=340,
                        single_case_mode=True,
                    )
                    st_components.html(case_map_html, height=348)
                    _src_label_map = {
                        "manual": "📌 手動鎖定座標",
                        "nlsc_landno": "🎯 176351 地號（國土測繪精準）",
                        "nlsc_doorplate": "🎯 實登門牌（國土測繪精準）",
                        "arcgis": "🎯 ArcGIS 門牌精準定位",
                        "nominatim": "📍 OSM 門牌定位",
                        "nlsc_road": "📍 國土測繪路名定位",
                        "dist_fallback": "⚠️ 退回行政區中心（建議下方補地號或貼座標）",
                    }
                    coord_txt = f"{case_coord[0]:.6f}, {case_coord[1]:.6f}"
                    st.caption(
                        f"{_src_label_map.get(case_geo_src, case_geo_src)}｜樓高：`{case_floors_num}F`｜"
                        f"經緯度：`{coord_txt}`  \n"
                        f"地號：{raw_land_case or '無'}｜門牌：{raw_door_case or '無'}"
                    )
                else:
                    st.caption("定位來源：`miss`｜經緯度：**未查到**（請展開下方補輸入地號或座標）")

                with st.expander("🎯 精準定位微調（重新用 176351 地號查詢 / 貼上 Google Maps 座標）", expanded=False):
                    g_c1, g_c2 = st.columns([1.0, 1.0])
                    with g_c1:
                        if st.button("🔄 重新以地號＋門牌定位", key=f"btn_regeo_{norm_selected_case}", use_container_width=True):
                            st.session_state[f"force_regeo_{norm_selected_case}"] = True
                            st.rerun()
                    with g_c2:
                        gmaps_q = urllib.parse.quote(f"{district} {raw_land_case or raw_door_case or selected_case}")
                        st.link_button("🗺️ 開 Google Maps 查座標", f"https://www.google.com/maps/search/?api=1&query={gmaps_q}", use_container_width=True)
                    with st.form(key=f"manual_geo_form_{norm_selected_case}"):
                        m_coord_in = st.text_input(
                            "貼上經緯度（例：25.033964, 121.564468）",
                            value=f"{case_coord[0]:.6f}, {case_coord[1]:.6f}" if case_coord else "",
                        )
                        if st.form_submit_button("💾 永久鎖定此座標至 Supabase", use_container_width=True):
                            parts = [p.strip() for p in m_coord_in.replace("，", ",").split(",") if p.strip()]
                            if len(parts) == 2:
                                try:
                                    mlat, mlon = float(parts[0]), float(parts[1])
                                    if _geo_in_taipei_bounds(mlat, mlon):
                                        save_cloud_geo_record(norm_selected_case, {
                                            "lat": round(mlat, 6),
                                            "lon": round(mlon, 6),
                                            "bbox": case_geo_rec.get("bbox") if case_geo_rec else None,
                                            "source": "manual",
                                            "query_text": "使用者手動鎖定",
                                            "is_manual": True,
                                            "district": district,
                                        })
                                        st.success("已鎖定精準座標並同步至 Supabase！")
                                        st.rerun()
                                    else:
                                        st.error("座標不在雙北範圍內，請確認格式為「緯度, 經度」（約 25.xx, 121.xx）。")
                                except Exception:
                                    st.error("座標格式錯誤，請輸入兩個數字以逗號分隔。")
                            else:
                                st.error("請輸入「緯度, 經度」兩個數字。")

                st.markdown('<div class="spec-section-title">➢ 官方資料來源</div>', unsafe_allow_html=True)
                o_cols = st.columns(2)
                for idx, (label, url) in enumerate(EXTERNAL_SOURCES[:5]):
                    o_cols[idx % 2].link_button(label, url, use_container_width=True)

# === TAB 1.5：銷售用「電子表板」（地段環境／卡司團隊／平面圖／建材配備） ===
# === TAB 1.2：無縫內嵌「🏠 3D 自主賞屋」互動舞台（免跳轉兩個網站！） ===
with tab_3d:
    _embed_case_url = (
        f"{viewer_url_for_case(norm_selected_case)}?embed=1"
        if (not is_area_view and norm_selected_case)
        else VIEWER_BASE_URL
    )
    _full_case_url = (
        viewer_url_for_case(norm_selected_case)
        if (not is_area_view and norm_selected_case)
        else VIEWER_BASE_URL
    )
    _v_h1, _v_h2 = st.columns([3.0, 1.2])
    with _v_h1:
        if is_area_view:
            st.markdown(
                f"<div style='font-size:1.08rem;font-weight:800;color:{T['spec_title']};'>"
                f"🏠 雙北 3D 實登行情地圖 × 自主賞屋前台（站內即時整合）</div>"
                f"<div style='font-size:0.80rem;color:{T['muted']};'>"
                f"點擊下方任一棟紅／綠 3D 實登大樓即可直接賞屋；於左側選擇單一建案會直接載入該案 3D 建築舞台。</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"<div style='font-size:1.08rem;font-weight:800;color:{T['spec_title']};'>"
                f"🏠 {selected_case}｜3D 自主賞屋互動舞台（同步真實實登與樓高）</div>"
                f"<div style='font-size:0.80rem;color:{T['muted']};'>"
                f"支援樓層滑尺、整層剖面打開、單戶 3D 抽出、日照下雨模擬、周邊紅綠實登 3D 地圖與 24H AI 顧問。</div>",
                unsafe_allow_html=True,
            )
    with _v_h2:
        st.link_button("↗ 全螢幕開啟 / 複製給客戶", _full_case_url, use_container_width=True)
    st_components.iframe(_embed_case_url, height=780, scrolling=True)

if tab_board is not None:
    with tab_board:
        render_sales_board_tab(
            is_area_view=is_area_view,
            case_key=norm_selected_case,
            display_name=selected_case,
            district=district,
            supabase_rest_url=SUPABASE_REST_URL,
            supabase_project_url=SUPABASE_PROJECT_URL,
            supabase_bucket=SUPABASE_MEDIA_BUCKET,
            read_headers=_sb_headers(),
            write_headers=_sb_write_headers(),
            theme=T,
            viewer_url=viewer_url_for_case(norm_selected_case),
            fallback_persp_url=persp_ref if not is_area_view else "",
            fallback_floorplan_url=floorplan_ref if not is_area_view else "",
        )

# === TAB 2：獨立「銷控表與銷售分析」分頁 ===
# === TAB 2.5：3D 自主賞屋 VIP 預約名單（即時讀取 Supabase viewer_appointments） ===
with tab_appt:
    _ap_l, _ap_r = st.columns([3.2, 1.0])
    with _ap_l:
        st.markdown(
            f"<div style='font-size:1.10rem;font-weight:800;color:{T['spec_title']};'>"
            f"📅 3D 自主賞屋 VIP 預約名單（雲端即時同步）</div>"
            f"<div style='font-size:0.80rem;color:{T['muted']};'>"
            f"凡貴賓於 3D 賞屋前台透過 24H AI 顧問提交預約，系統立即寫入 Supabase 並同步顯示於此。</div>",
            unsafe_allow_html=True,
        )
    with _ap_r:
        if st.button("🔄 重新整理預約名單", key="btn_refresh_appts", use_container_width=True):
            st.rerun()
    try:
        _ap_resp = requests.get(
            f"{SUPABASE_REST_URL}/viewer_appointments?select=id,case_key,case_name,visitor_name,phone,visit_type,preferred_time,preferred_unit,notes,created_at&order=created_at.desc&limit=100",
            headers=_sb_headers(),
            timeout=12,
        )
        _ap_rows = _ap_resp.json() if _ap_resp.status_code == 200 else []
    except Exception:
        _ap_rows = []
    if _ap_rows:
        _ap_df = pd.DataFrame(_ap_rows)
        _rename_map = {
            "created_at": "預約時間",
            "case_name": "建案名稱",
            "visitor_name": "貴賓姓名",
            "phone": "聯絡電話",
            "visit_type": "看屋方式",
            "preferred_time": "希望時段",
            "preferred_unit": "偏好戶別",
            "notes": "備註",
        }
        _show_cols = [c for c in _rename_map.keys() if c in _ap_df.columns]
        _ap_show = _ap_df[_show_cols].rename(columns=_rename_map)
        if "預約時間" in _ap_show.columns:
            _ap_show["預約時間"] = _ap_show["預約時間"].astype(str).str.slice(0, 16).str.replace("T", " ")
        st.dataframe(_ap_show, use_container_width=True, hide_index=True)
    else:
        st.info("目前尚無預約紀錄；當客戶在「🏠 3D 自主賞屋」的 AI 顧問點選預約看屋並送出後，名單會即時出現在這裡。")

with tab_matrix:
    if is_area_view:
        st.info("目前為「全區總覽」模式，下方顯示全區戶型成交結構與開案節奏；若要檢視單一建案分棟銷控矩陣，請於上方選擇個別建案。")
    elif n_filtered > 0 and units_list:
        if floorplan_ref:
            with st.expander("📐 檢視此案標準層平面圖（雲端同步）", expanded=True):
                st.image(floorplan_ref, use_container_width=True)

        with st.container(border=True):
            m_h, m_mode, m_dl = st.columns([2.8, 1.8, 1.0])
            with m_h:
                st.markdown(
                    f"**{selected_case}｜{deal_mode}樓層戶別銷控矩陣**  \n"
                    f"<span style='font-size:0.78rem;color:{T['price_new']};'>紅字：115年成交</span>"
                    f"<span style='font-size:0.78rem;color:{T['muted']};'>｜黑字：114年成交｜已分棟上色</span>",
                    unsafe_allow_html=True,
                )
            with m_mode:
                matrix_mode = st.radio(
                    "矩陣顯示數值",
                    ["扣車位單價（萬/坪）", "成交總價（萬）"],
                    horizontal=True,
                    label_visibility="collapsed",
                    key=f"matrix_mode_{deal_mode}_{norm_selected_case}",
                )
            with m_dl:
                st.download_button(
                    "📥 匯出 Excel",
                    data=build_styled_excel(
                        f"{selected_case}_{deal_mode}",
                        pivot_src,
                        units_list,
                        bldg_groups,
                        bldg_color_map,
                        max_f_val,
                        audit_df,
                        audit_issues=audit_issues,
                        unit_summary_df=unit_summary_df,
                    ),
                    file_name=f"{selected_case}_{deal_mode}_銷控表.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )
            html_tbl = [
                '<div class="matrix-wrap"><table class="sales-matrix"><thead><tr>'
                f'<th style="background:transparent;border-right:2px solid {T["header_sep"]};">樓層＼戶別</th>'
            ]
            for idx, u in enumerate(units_list):
                sep = ' class="bldg-sep"' if (idx > 0 and bldg_groups[idx] != bldg_groups[idx - 1]) else ""
                html_tbl.append(f'<th{sep} style="background:{bldg_color_map[bldg_groups[idx]]};color:#1E293B;">{u}</th>')
            html_tbl.append("</tr></thead><tbody>")

            html_tbl.append('<tr class="sub-metric-row"><td class="floor-col">平均建坪</td>')
            for idx, u in enumerate(units_list):
                sep = "bldg-sep" if (idx > 0 and bldg_groups[idx] != bldg_groups[idx - 1]) else ""
                html_tbl.append(f'<td class="{sep}">{unit_area_row_pptx.get(u, "-")}</td>')
            html_tbl.append("</tr>")

            html_tbl.append('<tr class="sub-metric-row"><td class="floor-col">平均總價</td>')
            for idx, u in enumerate(units_list):
                sep = "bldg-sep" if (idx > 0 and bldg_groups[idx] != bldg_groups[idx - 1]) else ""
                html_tbl.append(f'<td class="{sep}">{avg_price_row_pptx.get(u, "-")}</td>')
            html_tbl.append("</tr>")

            for f in range(max_f_val, 0, -1):
                html_tbl.append(f'<tr><td class="floor-col">{f}F</td>')
                for idx, u in enumerate(units_list):
                    sep = "bldg-sep" if (idx > 0 and bldg_groups[idx] != bldg_groups[idx - 1]) else ""
                    sub = pivot_src[(pivot_src["樓層數"] == f) & (pivot_src["橫軸戶別"] == u)].sort_values(
                        "交易年月", ascending=False
                    )
                    if len(sub) > 0:
                        row = sub.iloc[0]
                        ym = str(row["交易年月"])
                        cls = "price-2026" if ("2026" in ym or "115" in ym) else "price-old"
                        note = str(row.get("備註", "")) if pd.notna(row.get("備註")) else ""
                        tags = "".join([f"({t})" for t in ["露", "特", "裝"] if t in note][:2])
                        cell_txt = (
                            f"{row['總價(萬)']:,.0f}萬{tags}"
                            if matrix_mode == "成交總價（萬）"
                            else f"{row['扣車位單價']:.2f}萬{tags}"
                        )
                        html_tbl.append(f'<td class="{cls} {sep}">{cell_txt}</td>')
                    else:
                        html_tbl.append(f'<td class="{sep}"></td>')
                html_tbl.append("</tr>")
            html_tbl.append("</tbody></table></div>")
            st.markdown("".join(html_tbl), unsafe_allow_html=True)

            if fp_info:
                st.caption(
                    f"📐 **樓層價差分析**：平均每升 1 層 `{fp_info['slope']:+.2f} 萬/坪`｜"
                    f"高樓層均 `{fp_info['high_avg']} 萬` vs 低樓層均 `{fp_info['low_avg']} 萬`（價差 `{fp_info['spread_pct']:+.1f}%`）"
                )

    struct_html = render_unit_structure_html(case_df, unit_summary_df)
    if struct_html:
        st.markdown(struct_html, unsafe_allow_html=True)

    if pacing_insights:
        st.markdown(
            '<div class="insight-box"><div class="insight-title">📊 銷售節奏與去化洞察（依實價登錄時間序自動分析）</div>'
            '<ul class="insight-ul">' + "".join(f"<li>{x}</li>" for x in pacing_insights) + "</ul></div>",
            unsafe_allow_html=True,
        )

    if period_rows:
        anchor_ym_ui = period_rows[0].get("起算年月", "")
        hdr_suffix = f"（自首筆 {anchor_ym_ui} 起算）" if anchor_ym_ui else ""
        st.markdown(f"#### 開案前 12 個月節奏{hdr_suffix}")
        p_cols = st.columns(4)
        for idx, pr in enumerate(period_rows[:4]):
            range_tag = pr.get("區間", "")
            with p_cols[idx]:
                with st.container(border=True):
                    st.markdown(f"**{pr['期間']}** · {pr['平均單價(萬/坪)']} (`{range_tag}`)")
                    st.caption(
                        f"{pr['狀態']}｜成交 {pr['成交筆數']} 筆  \n"
                        f"去化分析：{pr.get('去化分析', '-')}  \n"
                        f"平均樓層：{pr.get('平均樓層', '-')}"
                    )

# === TAB 3：交易明細 ===
with tab2:
    st.dataframe(audit_df, use_container_width=True, hide_index=True)

# === TAB 4：新聞動態（只留地產新聞與個案新聞） ===
with tab3:
    col_nl, col_nr = st.columns([3.2, 1.0])
    with col_nl:
        st.markdown("#### 新聞動態")
    with col_nr:
        if st.button("🔄 更新新聞", key="btn_refresh_news_tab", use_container_width=True):
            _macro_fetch_rss.clear()
            st.rerun()
    news_topic = st.radio(
        "新聞主題",
        ["地產新聞", "個案新聞"],
        horizontal=True,
        label_visibility="collapsed",
        key="news_topic_radio",
    )
    fallback_queries = []
    if news_topic == "地產新聞":
        q = "台北 新北 房市 實價登錄 建案"
        fallback_queries = ["台灣 房市 預售屋", "雙北 房地產"]
    else:
        if not is_area_view:
            q = f'"{clean_case_query}" 建案'
            fallback_queries = [f"{clean_case_query} {district} 房市", f"{district} 建案 房市"]
        else:
            q = f"{dist_label} 建案 房市"
            fallback_queries = ["雙北 預售屋 建案"]

    news_list = _macro_fetch_rss(q, limit=12)
    used_fallback_q = ""
    if not news_list:
        for fq in fallback_queries:
            news_list = _macro_fetch_rss(fq, limit=12)
            if news_list:
                used_fallback_q = fq
                break

    if news_list:
        if used_fallback_q:
            st.caption(f"※ 查無直接報導，已自動改顯示「{used_fallback_q}」相關新聞。")
        for item in news_list:
            st.markdown(
                f'<div class="news-card"><a class="news-title" href="{item["link"]}" target="_blank">'
                f'{html.escape(item["title"])}</a><div class="news-meta">{html.escape(item["source"])} · {html.escape(item["pub"])}</div></div>',
                unsafe_allow_html=True,
            )
    else:
        search_target = clean_case_query if (not is_area_view and news_topic == "個案新聞") else q
        st.link_button(
            f"🔍 在 Google 新聞搜尋「{search_target}」",
            f"https://news.google.com/search?q={urllib.parse.quote(search_target)}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant",
            use_container_width=True,
        )

# === TAB 5：總體與房市指標（CPI / CCI / 戶量 / 租金 / 房貸利率） ===
with tab_macro:
    render_macro_tab()
