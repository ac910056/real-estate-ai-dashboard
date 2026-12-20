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
                "交易年月": f"{str(row.get('交易年月日', ''))[:3]}/{str(row.get('交易年月日', ''))[3:5]}", # 顯示為 115/10
                "門牌": str(row.get("土地位置建物門牌", "")),
                "樓層": floor,
                "總價(萬)": round(total_price, 1),
                "建坪": round(total_area, 2),
                "車位價(萬)": round(park_price, 1),
                "車位坪": round(park_area, 2),
                "扣車位單價": round(net_unit, 2),
                "格局": f"{row.get('建物現況格局-房', 0)}房{row.get('建物現況格局-廳', 0)}廳",
                "備註": "+".join(tag_list) if tag_list else note[:20],
                "是否排除": is_excluded
            })
        except Exception:
            continue
    return pd.DataFrame(cleaned_rows)

# --- 側邊欄：資料來源與篩選條件 ---
st.sidebar.header("⚙️ 資料同步與篩選")

# 按鈕 1：自動抓取內政部 Open Data
if st.sidebar.button("🔄 同步內政部最新實價登錄"):
    with st.spinner("正在連線內政部 Open Data 下載並清洗新北市預售屋資料..."):
        try:
            new_df = fetch_moi_opendata(("中和區", "永和區", "板橋區"))
            st.session_state["live_df"] = new_df
            st.sidebar.success(f"同步成功！共清洗 {len(new_df)} 筆中永和/板橋交易資料。")
        except Exception as e:
            st.sidebar.error(f"內政部伺服器連線逾時，已維持雲端資料庫畫面。({e})")

# 按鈕 2：保留手動上傳 Excel 備用
uploaded_file = st.sidebar.file_uploader("或手動上傳實登 Excel (.xlsx/.csv)", type=["xlsx", "csv"])

# 決定目前使用的資料來源
if uploaded_file is not None:
    df = pd.read_excel(uploaded_file) if uploaded_file.name.endswith(".xlsx") else pd.read_csv(uploaded_file)
elif "live_df" in st.session_state:
    df = st.session_state["live_df"]
else:
    df = load_data(SHEET_URL)

if df.empty:
    st.info("目前尚無資料，請點擊左側「同步內政部最新實價登錄」或上傳 Excel 檔案。")
    st.stop()

# 數值欄位防呆轉型
for col in ["總價(萬)", "建坪", "扣車位單價", "車位價(萬)"]:
    if col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

# 動態篩選條件
st.sidebar.subheader("篩選條件")
projects = sorted(df["建案名稱"].dropna().unique().tolist())
selected_projects = st.sidebar.multiselect("選擇建案名稱", projects, default=projects[:3] if len(projects) >= 3 else projects)

exclude_bad = st.sidebar.checkbox("自動排除 1F 店面與解約戶", value=True)
exclude_special = st.sidebar.checkbox("排除特殊戶（露/特/裝）", value=False)

filtered = df[df["建案名稱"].isin(selected_projects)].copy() if selected_projects else df.copy()
if exclude_bad and "是否排除" in filtered.columns:
    filtered = filtered[filtered["是否排除"] != "是"]
if exclude_special and "備註" in filtered.columns:
    filtered = filtered[~filtered["備註"].astype(str).str.contains("露|特|裝", na=False)]

# --- 主畫面 KPI 指標 ---
st.subheader("📊 核心去化與價格指標")
c1, c2, c3, c4 = st.columns(4)
total_units = len(filtered)
avg_price = filtered["扣車位單價"].mean() if total_units > 0 else 0
max_price = filtered["扣車位單價"].max() if total_units > 0 else 0
months_count = max(filtered["交易年月"].nunique(), 1) if total_units > 0 else 1
monthly_abs = total_units / months_count

c1.metric("篩選後成交戶數", f"{total_units} 戶")
c2.metric("平均單價 (扣車位)", f"{avg_price:.2f} 萬/坪")
c3.metric("最高單價", f"{max_price:.2f} 萬/坪")
c4.metric("平均月去化速度", f"{monthly_abs:.1f} 戶/月")

# --- 圖表區 ---
col_chart1, col_chart2 = st.columns(2)
with col_chart1:
    st.markdown("#### 各月份成交戶數趨勢")
    monthly_df = filtered.groupby(["交易年月", "建案名稱"]).size().reset_index(name="成交戶數")
    fig1 = px.bar(monthly_df, x="交易年月", y="成交戶數", color="建案名稱", barmode="group")
    st.plotly_chart(fig1, use_container_width=True)

with col_chart2:
    st.markdown("#### 各建案單價分佈（扣車位）")
    fig2 = px.scatter(filtered, x="建坪", y="扣車位單價", color="建案名稱", hover_data=["門牌", "樓層", "備註"])
    st.plotly_chart(fig2, use_container_width=True)

# --- AI 簡報摘要生成器 ---
st.divider()
st.subheader("🤖 AI 個案價格與去化簡報摘要")
if st.button("✨ 一鍵生成 150 字內簡報摘要"):
    if not GEMINI_API_KEY:
        st.warning("請先在 Streamlit Secrets 設定 GEMINI_API_KEY。")
    else:
        with st.spinner("AI 正在分析篩選數據並撰寫簡報文案..."):
            prompt = f"""
            你是資深房地產代銷企劃，請根據以下實價登錄篩選數據，撰寫一段 120 至 150 字的簡報摘要文案。
            語氣要求：內斂、精準、專業，不要浮誇推銷用語，直接陳述關鍵數字與市場判讀。
            數據摘要：
            - 涵蓋建案：{', '.join(selected_projects)}
            - 總成交戶數：{total_units} 戶
            - 平均單價（扣車位）：{avg_price:.2f} 萬/坪
            - 最高單價：{max_price:.2f} 萬/坪
            - 平均月去化速度：{monthly_abs:.1f} 戶/月
            - 已排除店面/解約：{exclude_bad}
            """
            model = genai.GenerativeModel("gemini-2.5-flash")
            res = model.generate_content(prompt)
            st.success(res.text)

# --- 閉環資料庫：人工修正回存區 ---
st.divider()
st.subheader("📝 人工修正與備註回存（資料閉環）")
with st.form("correction_form"):
    f_col1, f_col2, f_col3 = st.columns(3)
    editor = f_col1.text_input("修改人員姓名")
    target_proj = f_col2.selectbox("目標建案", projects if projects else ["無"])
    target_addr = f_col3.text_input("門牌或戶別（例如：A2-4F）")
    note_text = st.text_area("修正內容（例如：確認為含裝潢戶／補記露台坪數）")
    submitted = st.form_submit_button("💾 送出並記錄人工修正")
    if submitted:
        if editor and note_text:
            st.success(f"已記錄：{datetime.now().strftime('%Y-%m-%d %H:%M')} ｜ {editor} 修正 [{target_proj}] {target_addr} → {note_text}")
            st.info("（正式連接 Google Service Account 後，此筆紀錄將即時寫入『人工修正紀錄』分頁。）")
        else:
            st.error("請填寫修改人員姓名與修正內容。")

# --- 明細表格 ---
st.subheader("📋 清洗後實價登錄明細")
st.dataframe(filtered, use_container_width=True)
