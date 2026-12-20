import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import requests
import zipfile
import io
import re
from datetime import datetime
import google.generativeai as genai

# --- 網頁設定 ---
st.set_page_config(page_title="代銷實登戰情室", layout="wide")

# --- 自訂 CSS：對齊「每日實登 Plus」的白底圓角卡片風格 ---
st.markdown("""
<style>
    .block-container { padding-top: 1.8rem; padding-bottom: 2rem; max-width: 1200px; }
    .case-header {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 14px;
        padding: 20px 24px 14px 24px;
        margin-bottom: 18px;
        box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04);
    }
    .case-title { font-size: 1.9rem; font-weight: 800; color: #0F172A; margin: 0; display: inline-block; }
    .badge-red {
        background: #FEE2E2; color: #DC2626; font-size: 0.78rem; font-weight: 700;
        padding: 4px 10px; border-radius: 999px; margin-left: 10px; vertical-align: middle;
    }
    .badge-blue {
        background: #EFF6FF; color: #2563EB; font-size: 0.85rem; font-weight: 700;
        padding: 6px 14px; border-radius: 999px; float: right; margin-top: 6px;
    }
    .case-sub { color: #64748B; font-size: 0.92rem; margin-top: 6px; margin-bottom: 16px; }
    .kpi-card {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 14px 18px;
    }
    .kpi-card-blue {
        background: #F0F6FF;
        border: 1px solid #DBEAFE;
        border-radius: 12px;
        padding: 14px 18px;
    }
    .kpi-label { font-size: 0.8rem; color: #64748B; margin-bottom: 4px; }
    .kpi-val-blue { font-size: 1.7rem; font-weight: 800; color: #2563EB; }
    .kpi-val-dark { font-size: 1.6rem; font-weight: 800; color: #0F172A; }
    .kpi-unit { font-size: 0.82rem; font-weight: 500; color: #64748B; margin-left: 4px; }
    .case-footer {
        border-top: 1px solid #E2E8F0; margin-top: 16px; padding-top: 10px;
        font-size: 0.84rem; color: #475569; display: flex; justify-content: space-between;
    }
    .stTabs [data-baseweb="tab-list"] { gap: 24px; border-bottom: 1px solid #E2E8F0; }
    .stTabs [data-baseweb="tab"] { font-size: 0.98rem; font-weight: 600; color: #64748B; padding-bottom: 10px; }
    .stTabs [aria-selected="true"] { color: #2563EB !important; border-bottom: 2px solid #2563EB !important; }
</style>
""", unsafe_allow_html=True)

# --- 讀取 Secrets ---
SHEET_URL = st.secrets.get("SHEET_URL", "")
GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY", "")
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

# --- 讀取 Google 試算表 ---
def get_sheet_csv_url(sheet_url, sheet_name="實登原始資料"):
    match = re.search(r"/d/([a-zA-Z0-9-_]+)", sheet_url)
    if not match:
        return None
    return f"https://docs.google.com/spreadsheets/d/{match.group(1)}/gviz/tq?tqx=out:csv&sheet={sheet_name}"

@st.cache_data(ttl=60)
def load_data(sheet_url):
    csv_url = get_sheet_csv_url(sheet_url, "實登原始資料")
    if csv_url:
        try:
            return pd.read_csv(csv_url)
        except Exception:
            pass
    return pd.DataFrame(columns=[
        "建案名稱", "行政區", "交易年月", "門牌", "樓層", "總價(萬)",
        "建坪", "車位價(萬)", "車位坪", "扣車位單價", "格局", "備註", "是否排除"
    ])

# --- 民國年月轉西元 YYYY-MM ---
def format_ym(raw_date_str):
    s = re.sub(r"\D", "", str(raw_date_str))
    if len(s) >= 5:
        roc_y = int(s[:3])
        m = s[3:5]
        return f"{roc_y + 1911}-{m}"
    return str(raw_date_str)[:7]

# --- 自動抓取內政部 Open Data ---
def fetch_moi_opendata(target_districts=("中和區", "永和區", "板橋區", "三重區")):
    url = "https://plvr.land.moi.gov.tw/Download?type=zip&fileName=lvr_landcsv.zip"
    resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    resp.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(resp.content))
    target_file = "f_lvr_land_b.csv" if "f_lvr_land_b.csv" in z.namelist() else "f_lvr_land_a.csv"
    with z.open(target_file) as f:
        raw_df = pd.read_csv(f, skiprows=[1])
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
            tags = []
            if "露" in note: tags.append("露")
            if "裝" in note: tags.append("裝")
            if "特殊" in note or "親友" in note: tags.append("特")
            main_use = str(row.get("主要用途", ""))
            floor = str(row.get("移轉層次", ""))
            is_excluded = "是" if ("解約" in note or ("商業" in main_use and "一層" in floor) or floor == "一層") else "否"

            cleaned_rows.append({
                "建案名稱": str(row.get("建案名稱", row.get("鄉鎮市區", "未命名"))),
                "行政區": str(row.get("鄉鎮市區", "")),
                "交易年月": format_ym(row.get("交易年月日", "")),
                "門牌": str(row.get("土地位置建物門牌", "")),
                "樓層": floor,
                "總價(萬)": round(total_price, 1),
                "建坪": round(total_area, 2),
                "車位價(萬)": round(park_price, 1),
                "車位坪": round(park_area, 2),
                "扣車位單價": round(net_unit, 2),
                "格局": f"{row.get('建物現況格局-房', 0)}房{row.get('建物現況格局-廳', 0)}廳",
                "備註": "+".join(tags) if tags else note[:20],
                "是否排除": is_excluded
            })
        except Exception:
            continue
    return pd.DataFrame(cleaned_rows)

# --- 側邊欄：資料更新 ---
with st.sidebar:
    st.markdown("### 資料管理")
    if st.button("🔄 同步內政部最新實登", use_container_width=True):
        with st.spinner("下載並清洗資料中..."):
            try:
                st.session_state["live_df"] = fetch_moi_opendata()
                st.success(f"同步完成：{len(st.session_state['live_df'])} 筆")
            except Exception as e:
                st.error(f"連線逾時：{e}")
    uploaded_file = st.file_uploader("手動上傳實登 Excel (.xlsx/.csv)", type=["xlsx", "csv"])
    st.divider()
    exclude_bad = st.checkbox("排除一樓店面與解約戶", value=True)
    exclude_special = st.checkbox("排除特殊戶（露/特/裝）", value=False)

# --- 載入資料 ---
if uploaded_file is not None:
    df = pd.read_excel(uploaded_file) if uploaded_file.name.endswith(".xlsx") else pd.read_csv(uploaded_file)
elif "live_df" in st.session_state:
    df = st.session_state["live_df"]
else:
    df = load_data(SHEET_URL)

# --- 頂部搜尋列 ---
col_logo, col_search = st.columns([1.2, 3.8])
with col_logo:
    st.markdown("### 🏢 每日實登｜代銷版")
with col_search:
    if not df.empty:
        all_projects = sorted(df["建案名稱"].dropna().unique().tolist())
        selected_case = st.selectbox("搜尋建案", all_projects, label_visibility="collapsed", placeholder="搜尋建案...")
    else:
        selected_case = None

if df.empty or not selected_case:
    st.info("目前尚無資料，請展開左側欄點擊「同步內政部最新實登」或上傳 Excel 檔案。")
    st.stop()

# 數值防呆轉型
for col in ["總價(萬)", "建坪", "扣車位單價", "車位價(萬)"]:
    if col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

# 篩選單一個案
case_all = df[df["建案名稱"] == selected_case].copy()
case_all["交易年月"] = case_all["交易年月"].astype(str)
case_df = case_all.copy()
if exclude_bad and "是否排除" in case_df.columns:
    case_df = case_df[case_df["是否排除"] != "是"]
if exclude_special and "備註" in case_df.columns:
    case_df = case_df[~case_df["備註"].astype(str).str.contains("露|特|裝", na=False)]

# 計算指標
n_filtered = len(case_df)
n_total = len(case_all)
avg_unit = case_df["扣車位單價"].mean() if n_filtered > 0 else 0
min_unit = case_df["扣車位單價"].min() if n_filtered > 0 else 0
max_unit = case_df["扣車位單價"].max() if n_filtered > 0 else 0
avg_total = case_df["總價(萬)"].mean() if n_filtered > 0 else 0
min_total = case_df["總價(萬)"].min() if n_filtered > 0 else 0
max_total = case_df["總價(萬)"].max() if n_filtered > 0 else 0
avg_area = case_df["建坪"].mean() if n_filtered > 0 else 0
sum_billion = case_df["總價(萬)"].sum() / 10000 if n_filtered > 0 else 0
latest_ym = sorted(case_df["交易年月"].dropna().unique())[-1] if n_filtered > 0 else "-"
district = case_all["行政區"].iloc[0] if "行政區" in case_all.columns and len(case_all) > 0 else ""

# --- 分頁切換：對齊「概覽 / 交易記錄 / 樞紐分析」---
tab1, tab2, tab3 = st.tabs(["概覽", "交易記錄", "樞紐分析"])

with tab1:
    # 頂部個案總覽大卡片
    st.markdown(f"""
    <div class="case-header">
        <div>
            <span class="case-title">{selected_case}</span>
            <span class="badge-blue">{n_filtered} 筆 / {n_total} 戶</span>
        </div>
        <div class="case-sub">📍 新北市 {district}</div>
        <div style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px;">
            <div class="kpi-card-blue">
                <div class="kpi-label">平均單價</div>
                <div class="kpi-val-blue">{avg_unit:.1f}<span class="kpi-unit">萬/坪</span></div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">單價區間</div>
                <div class="kpi-val-dark">{min_unit:.1f}–{max_unit:.1f}<span class="kpi-unit">萬/坪</span></div>
            </div>
            <div class="kpi-card-blue">
                <div class="kpi-label">平均總價</div>
                <div class="kpi-val-blue">{avg_total:,.0f}<span class="kpi-unit">萬</span></div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">總價區間</div>
                <div class="kpi-val-dark">{min_total:,.0f}–{max_total:,.0f}<span class="kpi-unit">萬</span></div>
            </div>
        </div>
        <div class="case-footer">
            <div>
                平均坪數 <b>{avg_area:.1f} 坪</b> &nbsp;&nbsp;
                成交總額 <b>{sum_billion:.2f} 億</b> &nbsp;&nbsp;
                最新紀錄 <b>{latest_ym}</b>
            </div>
            <div style="color:#94A3B8;">ⓘ 價格與坪數已依左側條件過濾一樓及特殊戶</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # 月度成交趨勢雙軸圖（藍長條 = 筆數，紅折線 = 平均單價）
    st.markdown("#### 月度成交趨勢")
    st.caption("成交筆數與平均單價變化")
    monthly = case_df.groupby("交易年月").agg(
        交易筆數=("門牌", "count"),
        平均單價=("扣車位單價", "mean")
    ).reset_index().sort_values("交易年月")

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=monthly["交易年月"],
        y=monthly["交易筆數"],
        name="交易筆數",
        marker_color="#2563EB",
        text=monthly["交易筆數"],
        textposition="outside",
        yaxis="y1"
    ))
    fig.add_trace(go.Scatter(
        x=monthly["交易年月"],
        y=monthly["平均單價"].round(2),
        name="平均單價 (萬/坪)",
        mode="lines+markers",
        line=dict(color="#E11D48", width=2.5),
        marker=dict(size=8, color="#FFFFFF", line=dict(color="#E11D48", width=2.5)),
        yaxis="y2"
    ))
    fig.update_layout(
        height=380,
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="left", x=0),
        xaxis=dict(type="category", title=""),
        yaxis=dict(title="交易筆數", gridcolor="#F1F5F9"),
        yaxis2=dict(title="單價 (萬/坪)", overlaying="y", side="right", showgrid=False),
        margin=dict(l=40, r=40, t=30, b=30)
    )
    st.plotly_chart(fig, use_container_width=True)

with tab2:
    st.markdown(f"#### {selected_case}｜交易明細（{n_filtered} 筆）")
    st.dataframe(case_df, use_container_width=True, hide_index=True)

with tab3:
    st.markdown("#### AI 個案簡報摘要")
    if st.button("✨ 生成 150 字內簡報摘要"):
        if not GEMINI_API_KEY:
            st.warning("請先在 Streamlit Secrets 設定 GEMINI_API_KEY。")
        else:
            with st.spinner("分析中..."):
                prompt = f"""
                你是資深房地產代銷企劃，請根據以下單一個案實登數據撰寫 120–150 字簡報摘要，語氣內斂精準：
                - 建案：{selected_case}（{district}）
                - 成交筆數：{n_filtered} 筆，最新紀錄：{latest_ym}
                - 平均單價：{avg_unit:.1f} 萬/坪（區間 {min_unit:.1f}–{max_unit:.1f}）
                - 平均總價：{avg_total:,.0f} 萬，成交總額：{sum_billion:.2f} 億
                """
                res = genai.GenerativeModel("gemini-2.5-flash").generate_content(prompt)
                st.success(res.text)

    st.divider()
    st.markdown("#### 人工修正與備註回存（資料閉環）")
    with st.form("correction_form"):
        c1, c2 = st.columns(2)
        editor = c1.text_input("修改人員")
        addr = c2.text_input("門牌 / 戶別")
        note_text = st.text_area("修正內容（例如：含裝潢、露台戶補記）")
        if st.form_submit_button("💾 送出紀錄"):
            if editor and note_text:
                st.success(f"已記錄：{datetime.now().strftime('%Y-%m-%d %H:%M')} ｜ {editor} 修正 [{selected_case}] {addr} → {note_text}")
            else:
                st.error("請填寫修改人員與修正內容。")
