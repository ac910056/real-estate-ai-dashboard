import streamlit as st
import pandas as pd
import plotly.express as px
import requests
import zipfile
import io
import re
from datetime import datetime
import google.generativeai as genai

# --- 網頁基本設定 ---
st.set_page_config(page_title="代銷實登與競品去化戰情室", layout="wide")
st.title("🏢 房地產代銷｜實價登錄與競品去化戰情室")

# --- 讀取 Secrets 設定 ---
SHEET_URL = st.secrets.get("SHEET_URL", "")
GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY", "")

if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

# --- 讀取 Google 試算表 (使用 CSV 公開匯出網址，讀取最快最穩) ---
def get_sheet_csv_url(sheet_url, sheet_name="實登原始資料"):
    match = re.search(r"/d/([a-zA-Z0-9-_]+)", sheet_url)
    if not match:
        return None
    sheet_id = match.group(1)
    return f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&sheet={sheet_name}"

@st.cache_data(ttl=60)
def load_data(sheet_url):
    csv_url = get_sheet_csv_url(sheet_url, "實登原始資料")
    if csv_url:
        try:
            df = pd.read_csv(csv_url)
            return df
        except Exception as e:
            st.warning(f"讀取雲端資料庫失敗，將使用空白/上傳模式：{e}")
    return pd.DataFrame(columns=[
        "建案名稱", "行政區", "交易年月", "門牌", "樓層", "總價(萬)",
        "建坪", "車位價(萬)", "車位坪", "扣車位單價", "格局", "備註", "是否排除"
    ])

# --- 自動抓取內政部 Open Data (新北市預售/買賣批次檔) ---
def fetch_moi_opendata(target_districts=("中和區", "永和區", "板橋區")):
    url = "https://plvr.land.moi.gov.tw/Download?type=zip&fileName=lvr_landcsv.zip"
    headers = {"User-Agent": "Mozilla/5.0"}
    resp = requests.get(url, headers=headers, timeout=20)
    resp.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(resp.content))
    
    # f_lvr_land_b.csv 代表新北市預售屋交易，f_lvr_land_a.csv 代表不動產買賣
    target_file = "f_lvr_land_b.csv" if "f_lvr_land_b.csv" in z.namelist() else "f_lvr_land_a.csv"
    with z.open(target_file) as f:
        raw_df = pd.read_csv(f, skiprows=[1]) # 跳過第二列英文欄位名
    
    # 篩選目標行政區
    raw_df = raw_df[raw_df["鄉鎮市區"].isin(target_districts)].copy()
    
    cleaned_rows = []
    for _, row in raw_df.iterrows():
        try:
            total_price = float(row.get("總價元", 0)) / 10000
            total_area = float(row.get("建物移轉總面積平方公尺", 0)) * 0.3025
            park_price = float(row.get("車位總價元", 0)) / 10000
            park_area = float(row.get("車位移轉總面積平方公尺", 0)) * 0.3025
            net_area = total_area - park_area
            net_unit = (total_price - park_price) / net_area if net_area > 0 else 0
            
            note = str(row.get("備註", "")) if pd.notna(row.get("備註")) else ""
            # 自動標記異常或特殊戶
            tag_list = []
            if "露" in note: tag_list.append("露")
            if "裝" in note: tag_list.append("裝")
            if "特殊" in note or "親友" in note: tag_list.append("特")
            
            # 判斷是否排除 (解約或 1F 店面)
            main_use = str(row.get("主要用途", ""))
            floor = str(row.get("移轉層次", ""))
            is_excluded = "是" if ("解約" in note or ("商業" in main_use and "一層" in floor)) else "否"
            
            cleaned_rows.append({
                "建案名稱": str(row.get("建案名稱", row.get("鄉鎮市區", "未命名"))),
                "行政區": str(row.get("鄉鎮市區", "")),
                "交易年月": str(row.get("交易年月日", ""))[:5], # 例如 11509
                "門牌": str(row.get("土地位置建物門牌", "")),
                "樓層": floor,
