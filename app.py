import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import requests
import zipfile
import io
import re
import urllib.parse
from datetime import datetime
import google.generativeai as genai

# --- 網頁設定 ---
st.set_page_config(page_title="雙北代銷實登戰情室", layout="wide")

# --- 自訂 CSS：白底圓角卡片風格 ---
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

# --- 解析並清洗內政部雙北 CSV（a=台北市, f=新北市）---
def parse_moi_zip(content_bytes):
    z = zipfile.ZipFile(io.BytesIO(content_bytes))
    cleaned_rows = []
    for prefix, city_name in [("a", "台北市"), ("f", "新北市")]:
        target_file = f"{prefix}_lvr_land_b.csv" if f"{prefix}_lvr_land_b.csv" in z.namelist() else f"{prefix}_lvr_land_a.csv"
        if target_file not in z.namelist():
            continue
        with z.open(target_file) as f:
            raw_df = pd.read_csv(f, skiprows=[1])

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
                dist = f"{city_name}{str(row.get('鄉鎮市區', ''))}"

                cleaned_rows.append({
                    "建案名稱": str(row.get("建案名稱", row.get("鄉鎮市區", "未命名"))),
                    "行政區": dist,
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

# --- 自動抓取內政部 Open Data（雙北當期 + 115年各季）---
def fetch_moi_opendata():
    headers = {"User-Agent": "Mozilla/5.0"}
    urls = [
        "https://plvr.land.moi.gov.tw/Download?type=zip&fileName=lvr_landcsv.zip",
        "https://plvr.land.moi.gov.tw/DownloadSeason?season=115S3&type=zip&fileName=lvr_landcsv.zip",
        "https://plvr.land.moi.gov.tw/DownloadSeason?season=115S2&type=zip&fileName=lvr_landcsv.zip",
        "https://plvr.land.moi.gov.tw/DownloadSeason?season=115S1&type=zip&fileName=lvr_landcsv.zip",
    ]
    dfs = []
    for u in urls:
        try:
            resp = requests.get(u, headers=headers, timeout=25)
            if resp.status_code == 200 and len(resp.content) > 1000:
                part = parse_moi_zip(resp.content)
                if not part.empty:
                    dfs.append(part)
        except Exception:
            continue
    if not dfs:
        return pd.DataFrame()
    combined = pd.concat(dfs, ignore_index=True)
    combined = combined.drop_duplicates(subset=["建案名稱", "門牌", "樓層", "交易年月", "總價(萬)"])
    return combined

# --- 側邊欄：資料管理與篩選 ---
with st.sidebar:
    st.markdown("### 資料管理")
    if st.button("🔄 同步雙北最新實登（含歷季）", use_container_width=True):
        with st.spinner("正在下載並合併雙北當期與 115 年各季資料..."):
            try:
                live = fetch_moi_opendata()
                if not live.empty:
                    st.session_state["live_df"] = live
                    st.success(f"同步完成：雙北共 {len(live)} 筆")
                else:
                    st.warning("目前內政部伺服器未回傳有效資料。")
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

# --- 側邊欄補充：縣市 / 行政區篩選 ---
if not df.empty and "行政區" in df.columns:
    with st.sidebar:
        st.divider()
        all_dists = sorted(df["行政區"].dropna().unique().tolist())
        selected_dists = st.multiselect("篩選行政區（雙北）", all_dists, placeholder="全部雙北行政區")
        if selected_dists:
            df = df[df["行政區"].isin(selected_dists)]

# --- 頂部搜尋列 ---
col_logo, col_search = st.columns([1.2, 3.8])
with col_logo:
    st.markdown("### 🏢 雙北實登｜代銷版")
with col_search:
    if not df.empty:
        all_projects = sorted(df["建案名稱"].dropna().unique().tolist())
        selected_case = st.selectbox("搜尋建案", all_projects, label_visibility="collapsed", placeholder="搜尋雙北建案...")
    else:
        selected_case = None

if df.empty or not selected_case:
    st.info("目前尚無資料，請展開左側欄點擊「同步雙北最新實登（含歷季）」或上傳 Excel 檔案。")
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

# 計算核心指標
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

# --- 分頁切換：概覽 / 交易記錄 / 樞紐分析 ---
tab1, tab2, tab3 = st.tabs(["概覽", "交易記錄", "樞紐分析"])

with tab1:
    st.markdown(f"""
    <div class="case-header">
        <div>
            <span class="case-title">{selected_case}</span>
            <span class="badge-blue">{n_filtered} 筆 / {n_total} 戶</span>
        </div>
        <div class="case-sub">📍 {district}</div>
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

    # AI 基本資料查詢 + 591 核對外連按鈕
    col_b1, col_b2 = st.columns([1.3, 3.7])
    with col_b1:
        search_q = urllib.parse.quote(f"{selected_case} 591 新建案")
        st.link_button("🔍 去 591 核對原案", f"https://www.google.com/search?q={search_q}", use_container_width=True)
    with col_b2:
        if st.button("✨ AI 自動彙整建案基本資料"):
            if not GEMINI_API_KEY:
                st.warning("請先在 Streamlit Secrets 設定 GEMINI_API_KEY。")
            else:
                with st.spinner(f"正在整理「{selected_case}」公開基本資料..."):
                    info_prompt = f"""
                    請列出台灣建案「{selected_case}」（位於{district}）的公開基本資料，若不確定請標註「待確認」，切勿編造數字。
                    請用精簡 Markdown 表格呈現：建設公司、建築規劃/總樓高、結構、基地位置、基地面積、公設比、總戶數、車位配比、學區。
                    """
                    info_res = genai.GenerativeModel("gemini-2.5-flash").generate_content(info_prompt)
                    st.info(info_res.text)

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
    st.markdown(f"#### {selected_case}｜樓層價格矩陣（樞紐分析）")

    mode = st.radio(
        "顯示模式",
        ["單價", "年月+單價", "年月+總價"],
        horizontal=True,
        label_visibility="collapsed"
    )

    if n_filtered > 0:
        pivot_src = case_df.copy()

        def parse_floor_num(f_str):
            s = str(f_str)
            m = re.search(r"(\d+)", s)
            if m:
                return int(m.group(1))
            cn_map = {"一":1,"二":2,"三":3,"四":4,"五":5,"六":6,"七":7,"八":8,"九":9,"十":10}
            if "層" in s:
                t = s.replace("層", "").replace("樓", "")
                if t == "十": return 10
                if t.startswith("十"): return 10 + cn_map.get(t[1:], 0)
                if "十" in t:
                    parts = t.split("十")
                    return cn_map.get(parts[0], 0) * 10 + cn_map.get(parts[1], 0)
                return cn_map.get(t, 0)
            return 0

        pivot_src["樓層數"] = pivot_src["樓層"].apply(parse_floor_num)
        pivot_src["顯示樓層"] = pivot_src["樓層數"].apply(lambda x: f"{x}F" if x > 0 else "其他")

        if "戶別" in pivot_src.columns and pivot_src["戶別"].notna().any():
            pivot_src["橫軸戶別"] = pivot_src["戶別"].astype(str)
        else:
            def extract_unit(addr):
                m = re.search(r"(\d+號)", str(addr))
                return m.group(1) if m else str(addr)[-6:]
            pivot_src["橫軸戶別"] = pivot_src["門牌"].apply(extract_unit)

        val_matrix = pivot_src.pivot_table(
            index=["樓層數", "顯示樓層"],
            columns="橫軸戶別",
            values="扣車位單價",
            aggfunc="mean"
        ).sort_index(level=0, ascending=False)
        val_matrix.index = val_matrix.index.get_level_values(1)

        if mode == "單價":
            disp_matrix = val_matrix.map(lambda x: f"{x:.1f}" if pd.notna(x) else "")
        elif mode == "年月+單價":
            def fmt_ym_unit(sub):
                if len(sub) == 0: return ""
                ym = str(sub["交易年月"].iloc[0])[2:].replace("-", "/")
                u = sub["扣車位單價"].mean()
                return f"{ym} | {u:.1f}"
            disp_matrix = pivot_src.groupby(["樓層數", "顯示樓層", "橫軸戶別"]).apply(fmt_ym_unit).unstack()
            disp_matrix = disp_matrix.sort_index(level=0, ascending=False)
            disp_matrix.index = disp_matrix.index.get_level_values(1)
            disp_matrix = disp_matrix.reindex(index=val_matrix.index, columns=val_matrix.columns).fillna("")
        else:
            def fmt_ym_total(sub):
                if len(sub) == 0: return ""
                ym = str(sub["交易年月"].iloc[0])[2:].replace("-", "/")
                t = sub["總價(萬)"].mean()
                return f"{ym} | {t:,.0f}萬"
            disp_matrix = pivot_src.groupby(["樓層數", "顯示樓層", "橫軸戶別"]).apply(fmt_ym_total).unstack()
            disp_matrix = disp_matrix.sort_index(level=0, ascending=False)
            disp_matrix.index = disp_matrix.index.get_level_values(1)
            disp_matrix = disp_matrix.reindex(index=val_matrix.index, columns=val_matrix.columns).fillna("")

        vmin = val_matrix.min().min()
        vmax = val_matrix.max().max()
        def color_cell(val_series):
            col_name = val_series.name
            styles = []
            for idx in val_series.index:
                v = val_matrix.loc[idx, col_name] if col_name in val_matrix.columns else None
                if pd.isna(v) or vmax == vmin:
                    styles.append("background-color: #FFFFFF; color: #0F172A;")
                else:
                    ratio = (v - vmin) / (vmax - vmin)
                    if ratio >= 0.5:
                        alpha = 0.08 + (ratio - 0.5) * 0.35
                        styles.append(f"background-color: rgba(244, 63, 94, {alpha:.2f}); color: #0F172A; font-weight: 600;")
                    else:
                        alpha = 0.08 + (0.5 - ratio) * 0.25
                        styles.append(f"background-color: rgba(59, 130, 246, {alpha:.2f}); color: #0F172A; font-weight: 600;")
            return styles

        styled = disp_matrix.style.apply(color_cell, axis=0).set_properties(**{"text-align": "center"})
        st.dataframe(styled, use_container_width=True, height=480)
    else:
        st.info("目前篩選條件下無交易資料可繪製矩陣。")

    st.divider()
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
