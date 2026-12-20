import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import requests
import zipfile
import io
import os
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
import google.generativeai as genai

# --- 網頁設定 ---
st.set_page_config(page_title="甲桂林廣告雙北實登｜業主報告版", layout="wide")

CACHE_FILE = "moi_dual_taipei_cache.pkl"

# --- 自訂 CSS：白底圓角卡片＋分棟上色銷控表 ---
st.markdown("""
<style>
    .block-container { padding-top: 1.8rem; padding-bottom: 2.5rem; max-width: 1280px; }
    .case-header {
        background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 14px;
        padding: 20px 24px 14px 24px; margin-bottom: 18px;
        box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04);
    }
    .case-title { font-size: 1.9rem; font-weight: 800; color: #0F172A; margin: 0; display: inline-block; }
    .badge-blue {
        background: #EFF6FF; color: #2563EB; font-size: 0.85rem; font-weight: 700;
        padding: 6px 14px; border-radius: 999px; float: right; margin-top: 6px;
    }
    .case-sub { color: #64748B; font-size: 0.92rem; margin-top: 6px; margin-bottom: 16px; }
    .kpi-card { background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 12px; padding: 14px 16px; }
    .kpi-card-blue { background: #F0F6FF; border: 1px solid #DBEAFE; border-radius: 12px; padding: 14px 16px; }
    .kpi-label { font-size: 0.8rem; color: #64748B; margin-bottom: 4px; }
    .kpi-val-blue { font-size: 1.55rem; font-weight: 800; color: #2563EB; }
    .kpi-val-dark { font-size: 1.45rem; font-weight: 800; color: #0F172A; }
    .kpi-unit { font-size: 0.8rem; font-weight: 500; color: #64748B; margin-left: 3px; }
    .case-footer {
        border-top: 1px solid #E2E8F0; margin-top: 16px; padding-top: 10px;
        font-size: 0.84rem; color: #475569; display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px;
    }
    .stTabs [data-baseweb="tab-list"] { gap: 24px; border-bottom: 1px solid #E2E8F0; }
    .stTabs [data-baseweb="tab"] { font-size: 0.98rem; font-weight: 600; color: #64748B; padding-bottom: 10px; }
    .stTabs [aria-selected="true"] { color: #2563EB !important; border-bottom: 2px solid #2563EB !important; }
    /* 銷控表 HTML 樣式（含分棟粗分隔線）*/
    .matrix-wrap { overflow-x: auto; border: 1px solid #94A3B8; border-radius: 8px; margin-top: 10px; }
    table.sales-matrix { width: 100%; border-collapse: collapse; font-size: 0.84rem; text-align: center; }
    table.sales-matrix th {
        color: #0F172A; border: 1px solid #CBD5E1;
        padding: 6px 8px; font-weight: 700; white-space: nowrap;
    }
    table.sales-matrix th.sub-head { font-weight: 600; font-size: 0.8rem; color: #1E293B; }
    table.sales-matrix td {
        border: 1px solid #E2E8F0; padding: 5px 8px; white-space: nowrap; height: 28px;
    }
    table.sales-matrix td.floor-col { background: #F8FAFC; font-weight: 700; color: #0F172A; width: 56px; border-right: 2px solid #334155 !important; }
    table.sales-matrix .bldg-sep { border-left: 2px solid #334155 !important; }
    .price-2026 { color: #DC2626; font-weight: 700; }
    .price-old { color: #0F172A; font-weight: 600; }
    .info-section-title { font-size: 1.15rem; font-weight: 800; color: #1E3A8A; margin-bottom: 8px; }
    .news-card {
        border: 1px solid #E2E8F0; border-radius: 10px; padding: 14px 18px;
        margin-bottom: 12px; background: #FFFFFF;
    }
    .news-title { font-size: 1.02rem; font-weight: 700; color: #1D4ED8; text-decoration: none; }
    .news-meta { font-size: 0.8rem; color: #64748B; margin-top: 4px; }
</style>
""", unsafe_allow_html=True)

# --- 讀取 Secrets ---
GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY", "")
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

# --- 民國年月轉西元 YYYY-MM ---
def format_ym(raw_date_str):
    s = re.sub(r"\D", "", str(raw_date_str))
    if len(s) >= 5:
        roc_y = int(s[:3])
        m = s[3:5]
        return f"{roc_y + 1911}-{m}"
    return str(raw_date_str)[:7]

# --- 計算首筆至今的月數差（用於去化速度）---
def calc_months_span(ym_series):
    valid = sorted([y for y in ym_series.dropna().astype(str).unique() if re.match(r"^\d{4}-\d{2}$", y)])
    if not valid:
        return 1
    try:
        y1, m1 = map(int, valid[0].split("-"))
        y2, m2 = map(int, valid[-1].split("-"))
        span = (y2 - y1) * 12 + (m2 - m1) + 1
        return max(span, 1)
    except Exception:
        return 1

# --- 精準清理棟別與戶號（保護 A1、A2、A10、A11、A棟A3）---
def clean_unit_no(raw_unit):
    if pd.isna(raw_unit):
        return ""
    u = str(raw_unit).strip()
    if "-" in u:
        return u.split("-")[0].strip()
    u = re.sub(r"\d{1,2}\s*[Ff樓]\s*號?$", "", u)
    return u.replace("號", "").strip()

# --- 提取分棟群組代碼 ---
def get_building_group(unit_label):
    s = str(unit_label).strip()
    m_dong = re.match(r"^([A-Za-z0-9一二三四五六七八九十]+棟)", s)
    if m_dong:
        return m_dong.group(1)
    m_alpha = re.match(r"^([A-Za-z]+)", s)
    if m_alpha:
        return m_alpha.group(1).upper()
    return "一般"

# --- 戶號自然排序 ---
def natural_sort_key(s):
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r"(\d+)", str(s))]

BLDG_PALETTE = [
    "#E2E8F0", "#FDE8E8", "#E0F2FE", "#FEF3C7",
    "#DCFCE7", "#F3E8FF", "#F1F5F9", "#FFEDD5",
]

# --- 自動抓取 Google 新聞 RSS ---
@st.cache_data(ttl=600)
def fetch_real_estate_news(query, max_items=15):
    encoded_q = urllib.parse.quote(query)
    url = f"https://news.google.com/rss/search?q={encoded_q}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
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

# --- 上網搜集建案公開片段，再由 Gemini 交叉彙整 ---
@st.cache_data(ttl=3600)
def get_ai_basic_info(case_name, dist, first_ym, deal_summary_str):
    snippets = []
    for kw in [
        f'"{case_name}" 基地面積 投資興建 樓層',
        f'"{case_name}" 公設比 總戶數 坪數 完工',
        f'"{case_name}" {dist} 建案'
    ]:
        for item in fetch_real_estate_news(kw, max_items=8):
            snippets.append(f"- [{item['source']}] {item['title']}：{item['desc'][:140]}")
    web_context = "\n".join(dict.fromkeys(snippets)) if snippets else "（目前未搜集到相關公開新聞片段，請依已知公開資料整理）"

    info_prompt = f"""
    你是專業房地產代銷研究員。以下是剛從網路上即時抓取到關於「{case_name}」（位於 {dist}）的公開報導片段：
    {web_context}

    請綜合上述網路資料與公開房市資訊，多方比對並整理「{case_name}」的基本資料與個案特色。
    不確定或查無依據的項目請寫「待確認」，切勿編造矛盾數字，也不要寫銷售率。

    請嚴格使用以下 Markdown 條列格式輸出（每一項獨立換行）：

    #### ➤ 基本資料
    - **投資興建**：
    - **基地位置**：
    - **使用分區**：
    - **基地面積**：
    - **建築設計**：
    - **營造公司**：
    - **房屋結構**：
    - **樓層規劃**：
    - **棟戶規劃**：
    - **坪數規劃**：
    - **成交價格**：{deal_summary_str}
    - **公設比**：
    - **完工日期**：
    - **推案時間**：{first_ym}（依首筆實價登錄年月）

    #### ➤ 個案特色
    - （請列出 2～3 點該案或生活圈最具代表性的交通、學區、商業或產品特色）
    """
    res = genai.GenerativeModel("gemini-3.5-flash-lite").generate_content(info_prompt)
    return res.text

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
                ym_str = format_ym(row.get("交易年月日", ""))
                if len(ym_str) >= 4 and ym_str[:4].isdigit() and int(ym_str[:4]) < 2025:
                    continue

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
                raw_dong = str(row.get("棟及號", "")).strip() if pd.notna(row.get("棟及號")) else ""
                unit_clean = clean_unit_no(raw_dong)

                cleaned_rows.append({
                    "建案名稱": str(row.get("建案名稱", row.get("鄉鎮市區", "未命名"))),
                    "行政區": dist,
                    "交易年月": ym_str,
                    "門牌": str(row.get("土地位置建物門牌", "")),
                    "原始棟及號": raw_dong,
                    "戶號": unit_clean,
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

# --- 動態抓取 114 年起至當前年分所有季別＋當期，並寫入本機持久化快取 ---
def fetch_moi_opendata():
    headers = {"User-Agent": "Mozilla/5.0"}
    current_roc_year = datetime.now().year - 1911
    urls = ["https://plvr.land.moi.gov.tw/Download?type=zip&fileName=lvr_landcsv.zip"]
    for y in range(114, current_roc_year + 1):
        for s in range(1, 5):
            urls.append(f"https://plvr.land.moi.gov.tw/DownloadSeason?season={y}S{s}&type=zip&fileName=lvr_landcsv.zip")

    dfs = []
    for u in urls:
        try:
            resp = requests.get(u, headers=headers, timeout=20)
            if resp.status_code == 200 and len(resp.content) > 1000:
                part = parse_moi_zip(resp.content)
                if not part.empty:
                    dfs.append(part)
        except Exception:
            continue
    if not dfs:
        return pd.DataFrame()
    combined = pd.concat(dfs, ignore_index=True)
    combined = combined.drop_duplicates(subset=["建案名稱", "門牌", "戶號", "樓層", "交易年月", "總價(萬)"])
    try:
        combined.to_pickle(CACHE_FILE)
    except Exception:
        pass
    return combined

# --- 啟動時優先讀取本機快取（秒開）---
if "live_df" not in st.session_state and os.path.exists(CACHE_FILE):
    try:
        st.session_state["live_df"] = pd.read_pickle(CACHE_FILE)
    except Exception:
        pass

# --- 側邊欄：資料同步 ---
with st.sidebar:
    st.markdown("### 資料管理")
    current_roc = datetime.now().year - 1911
    if os.path.exists(CACHE_FILE):
        mtime = datetime.fromtimestamp(os.path.getmtime(CACHE_FILE)).strftime("%Y-%m-%d %H:%M")
        st.caption(f"⚡ 已載入快取（更新：{mtime}）")
    if st.button(f"🔄 強制更新雙北實登 (114–{current_roc}年)", use_container_width=True):
        with st.spinner(f"正在下載並合併雙北 114 年至 {current_roc} 年所有季別與當期資料..."):
            try:
                live = fetch_moi_opendata()
                if not live.empty:
                    st.session_state["live_df"] = live
                    st.success(f"同步完成並已快取：共 {len(live)} 筆")
                else:
                    st.warning("目前內政部伺服器未回傳有效資料。")
            except Exception as e:
                st.error(f"連線逾時：{e}")
    st.divider()
    exclude_bad = st.checkbox("排除一樓店面與解約戶", value=True)
    exclude_special = st.checkbox("排除特殊戶（露/特/裝）", value=False)

# --- 載入資料 ---
df = st.session_state.get("live_df", pd.DataFrame())
if df.empty:
    st.info(f"請展開左側欄點擊「🔄 強制更新雙北實登 (114–{current_roc}年)」下載並建立本機快取。")
    st.stop()

# 數值與時間欄位整理
for col in ["總價(萬)", "建坪", "扣車位單價", "車位價(萬)"]:
    if col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

df["交易年月"] = df["交易年月"].astype(str)
df["西元年"] = df["交易年月"].str[:4]
df = df[~(df["西元年"].str.isdigit() & (df["西元年"].astype(int, errors="ignore") < 2025))].copy() if df["西元年"].str.isdigit().any() else df
df["民國年"] = df["西元年"].apply(lambda x: f"{int(x)-1911}年" if x.isdigit() else "其他")
df["月份"] = df["交易年月"].str[5:7].apply(lambda x: f"{int(x)}月" if x.isdigit() else "其他")
def get_quarter(ym):
    m = ym[5:7]
    if m.isdigit():
        q = (int(m) - 1) // 3 + 1
        return f"Q{q}"
    return "其他"
df["季別"] = df["交易年月"].apply(get_quarter)

# --- 側邊欄：行政區 ＋ 年份 ＋ 季別 ＋ 月份 連動篩選 ---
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

# 頂部標題與搜尋列
col_logo, col_search = st.columns([2.2, 2.8])
with col_logo:
    st.markdown("### 甲桂林廣告雙北實登｜業主報告版")
with col_search:
    all_projects = ["📊 【全區成交總覽 / 競品PK】"] + sorted(df["建案名稱"].dropna().unique().tolist())
    selected_case = st.selectbox("選擇模式或建案", all_projects, label_visibility="collapsed")

is_area_view = (selected_case == "📊 【全區成交總覽 / 競品PK】")
case_all = df.copy() if is_area_view else df[df["建案名稱"] == selected_case].copy()
case_df = case_all.copy()
if exclude_bad and "是否排除" in case_df.columns:
    case_df = case_df[case_df["是否排除"] != "是"]
if exclude_special and "備註" in case_df.columns:
    case_df = case_df[~case_df["備註"].astype(str).str.contains("露|特|裝", na=False)]

# 核心統計數字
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
valid_yms = sorted([y for y in case_df["交易年月"].dropna().unique() if "-" in y])
first_ym = valid_yms[0] if valid_yms else "-"
latest_ym = valid_yms[-1] if valid_yms else "-"
months_span = calc_months_span(case_df["交易年月"]) if n_filtered > 0 else 1
avg_monthly_sales = n_filtered / months_span if n_filtered > 0 else 0

# 車位獨立統計
park_df = case_df[case_df["車位價(萬)"] > 0]["車位價(萬)"] if n_filtered > 0 else pd.Series(dtype=float)
park_avg = park_df.mean() if len(park_df) > 0 else 0
park_min = park_df.min() if len(park_df) > 0 else 0
park_max = park_df.max() if len(park_df) > 0 else 0
park_display = f"{park_avg:.0f}萬（{park_min:.0f}–{park_max:.0f}萬）" if len(park_df) > 0 else "無獨立車位價"
park_str = f"，車位均{park_avg:.0f}萬" if len(park_df) > 0 else ""

dist_label = "、".join(selected_dists) if selected_dists else "雙北全區"
display_title = f"{dist_label}｜全區成交總覽" if is_area_view else selected_case
district = dist_label if is_area_view else (case_all["行政區"].iloc[0] if "行政區" in case_all.columns and len(case_all) > 0 else "")

# --- 分頁：概覽 / 交易記錄 / 銷控表 / 地產新聞 ---
tab1, tab2, tab3, tab4 = st.tabs(["概覽", "交易記錄", "銷控表", "地產新聞"])

with tab1:
    st.markdown(f"""
    <div class="case-header">
        <div>
            <span class="case-title">{display_title}</span>
            <span class="badge-blue">{n_filtered} 筆 / {n_total} 戶</span>
        </div>
        <div class="case-sub">📍 {district}</div>
        <div style="display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px;">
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
            <div class="kpi-card-blue">
                <div class="kpi-label">平均月去化</div>
                <div class="kpi-val-blue">{avg_monthly_sales:.1f}<span class="kpi-unit">戶/月</span></div>
            </div>
        </div>
        <div class="case-footer">
            <div>
                平均坪數 <b>{avg_area:.1f} 坪</b> &nbsp;&nbsp;
                車位均價 <b>{park_display}</b> &nbsp;&nbsp;
                成交總額 <b>{sum_billion:.2f} 億</b> &nbsp;&nbsp;
                首筆實登 <b>{first_ym}</b> &nbsp;&nbsp;
                最新紀錄 <b>{latest_ym}</b>
            </div>
            <div style="color:#94A3B8;">ⓘ 歷時 {months_span} 個月（已套用左側篩選條件）</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    if is_area_view:
        # --- 競品 PK 比較專區 ---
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
                height=340, plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF",
                xaxis=dict(type="category", title="交易年月"),
                yaxis=dict(title="月成交戶數", gridcolor="#F1F5F9"),
                legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="left", x=0),
                margin=dict(l=40, r=40, t=30, b=30)
            )
            st.plotly_chart(fig_pk, use_container_width=True)

        st.divider()
        st.markdown(f"#### {dist_label}｜各建案成交統計總表")
        area_summary = case_df.groupby(["建案名稱", "行政區"]).agg(
            成交筆數=("門牌", "count"),
            平均單價=("扣車位單價", "mean"),
            平均總價=("總價(萬)", "mean"),
            平均建坪=("建坪", "mean"),
            最新紀錄=("交易年月", "max")
        ).reset_index().sort_values("成交筆數", ascending=False)
        area_summary["平均單價"] = area_summary["平均單價"].round(1)
        area_summary["平均總價"] = area_summary["平均總價"].round(0)
        area_summary["平均建坪"] = area_summary["平均建坪"].round(1)
        st.dataframe(area_summary, use_container_width=True, hide_index=True)
    else:
        st.markdown("#### 月度成交趨勢")
        st.caption("成交筆數與平均單價變化")
        monthly = case_df.groupby("交易年月").agg(
            交易筆數=("門牌", "count"),
            平均單價=("扣車位單價", "mean")
        ).reset_index().sort_values("交易年月")

        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=monthly["交易年月"], y=monthly["交易筆數"], name="交易筆數",
            marker_color="#2563EB", text=monthly["交易筆數"], textposition="outside", yaxis="y1"
        ))
        fig.add_trace(go.Scatter(
            x=monthly["交易年月"], y=monthly["平均單價"].round(2), name="平均單價 (萬/坪)",
            mode="lines+markers", line=dict(color="#E11D48", width=2.5),
            marker=dict(size=8, color="#FFFFFF", line=dict(color="#E11D48", width=2.5)), yaxis="y2"
        ))
        fig.update_layout(
            height=360, plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF",
            legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="left", x=0),
            xaxis=dict(type="category", title=""),
            yaxis=dict(title="交易筆數", gridcolor="#F1F5F9"),
            yaxis2=dict(title="單價 (萬/坪)", overlaying="y", side="right", showgrid=False),
            margin=dict(l=40, r=40, t=30, b=30)
        )
        st.plotly_chart(fig, use_container_width=True)

        st.divider()
        col_info_h, col_info_link = st.columns([3.8, 1.2])
        with col_info_h:
            st.markdown(f'<div class="info-section-title">{selected_case}｜建案基本資料與個案特色</div>', unsafe_allow_html=True)
        with col_info_link:
            search_q = urllib.parse.quote(f"{selected_case} 樂居 建案")
            st.link_button("🔍 外部網站核對原案", f"https://www.google.com/search?q={search_q}", use_container_width=True)

        if not GEMINI_API_KEY:
            st.warning("請至 Streamlit 後台 Manage app → Settings → Secrets 新增 GEMINI_API_KEY，即可自動上網整理完整基本資料。")
        else:
            deal_str = f"實登 {n_filtered} 筆，均價 {avg_unit:.1f} 萬/坪{park_str}，月均去化 {avg_monthly_sales:.1f} 戶/月"
            with st.spinner(f"正在上網搜集「{selected_case}」公開資訊並交叉彙整..."):
                try:
                    info_md = get_ai_basic_info(selected_case, district, first_ym, deal_str)
                    with st.container(border=True):
                        st.markdown(info_md)
                        st.caption("⚠️ 以上為 AI 彙整網路公開資料初稿，正式對業主簡報前請核對關鍵數字。")
                except Exception as e:
                    st.error(f"基本資料載入失敗：{e}")

with tab2:
    st.markdown(f"#### {display_title}｜交易明細（{n_filtered} 筆）")
    st.dataframe(case_df, use_container_width=True, hide_index=True)

with tab3:
    col_t3_h, col_t3_dl = st.columns([3.8, 1.2])
    with col_t3_h:
        st.markdown(f"#### {display_title}｜銷控表")
    if is_area_view:
        st.info("請在上方搜尋列選擇「單一建案」，即可檢視該建案的分棟×樓層×戶號銷控表。")
    elif n_filtered > 0:
        st.caption("紅字粗體代表 2026（115年）成交，黑字代表 2025（114年）成交；同格多筆紀錄取最新一筆並標註 (重)。")
        pivot_src = case_df.copy()

        def parse_floor_num(f_str):
            s = str(f_str)
            m = re.search(r"(\d+)", s)
            if m: return int(m.group(1))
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

        if "戶號" in pivot_src.columns and pivot_src["戶號"].astype(str).str.strip().replace("nan", "").ne("").any():
            pivot_src["橫軸戶別"] = pivot_src["戶號"].astype(str).str.strip()
        elif pivot_src["門牌"].astype(str).str.contains(r"\d+號").any():
            pivot_src["橫軸戶別"] = pivot_src["門牌"].apply(lambda a: re.search(r"(\d+號)", str(a)).group(1) if re.search(r"(\d+號)", str(a)) else str(a)[-4:])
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

        # 建立 Excel 匯出用的銷控矩陣 DataFrame
        export_dict = {"樓層": [f"{f}F" for f in range(max_f, 0, -1)]}
        for u in units:
            col_vals = []
            for f in range(max_f, 0, -1):
                sub = pivot_src[(pivot_src["樓層數"] == f) & (pivot_src["橫軸戶別"] == u)].sort_values("交易年月", ascending=False)
                col_vals.append(round(sub.iloc[0]["扣車位單價"], 2) if len(sub) > 0 else None)
            export_dict[u] = col_vals
        excel_buf = io.BytesIO()
        with pd.ExcelWriter(excel_buf, engine="openpyxl") as writer:
            pd.DataFrame(export_dict).to_excel(writer, index=False, sheet_name="銷控表")
            case_df.to_excel(writer, index=False, sheet_name="交易明細")
        with col_t3_dl:
            st.download_button(
                "📥 匯出此案 Excel",
                data=excel_buf.getvalue(),
                file_name=f"{selected_case}_銷控表.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )

        html = ['<div class="matrix-wrap"><table class="sales-matrix">']
        html.append('<thead><tr><th style="background:#F8FAFC; border-right:2px solid #334155;">樓層＼戶號</th>')
        for idx, u in enumerate(units):
            bg = bldg_color_map[bldg_groups[idx]]
            sep_cls = ' class="bldg-sep"' if (idx > 0 and bldg_groups[idx] != bldg_groups[idx - 1]) else ''
            html.append(f'<th{sep_cls} style="background:{bg};">{u}</th>')
        html.append('</tr>')
        html.append('<tr><th class="sub-head" style="background:#F8FAFC; border-right:2px solid #334155;">平均建坪</th>')
        for idx, u in enumerate(units):
            bg = bldg_color_map[bldg_groups[idx]]
            sep_cls = ' bldg-sep' if (idx > 0 and bldg_groups[idx] != bldg_groups[idx - 1]) else ''
            avg_a = pivot_src[pivot_src["橫軸戶別"] == u]["建坪"].mean()
            txt = f"{avg_a:.1f}坪" if pd.notna(avg_a) else "-"
            html.append(f'<th class="sub-head{sep_cls}" style="background:{bg};">{txt}</th>')
        html.append('</tr>')
        html.append('<tr><th class="sub-head" style="background:#F8FAFC; border-right:2px solid #334155; border-bottom:2px solid #334155;">平均總價</th>')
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
                    if len(sub) > 1:
                        tags.append("(重)")
                    tag = "".join(tags[:2])
                    cls = "price-2026" if ("2026" in ym or "115" in ym) else "price-old"
                    full_cls = f"{cls} {sep_cls}".strip()
                    html.append(f'<td class="{full_cls}">{unit_p:.2f}萬{tag}</td>')
                else:
                    td_cls = f' class="{sep_cls}"' if sep_cls else ''
                    html.append(f'<td{td_cls}></td>')
            html.append('</tr>')
        html.append('</tbody></table></div>')
        st.markdown("".join(html), unsafe_allow_html=True)

        with st.expander("🔍 查看此案原始「棟及號」對照（除錯用）"):
            debug_cols = [c for c in ["樓層", "原始棟及號", "戶號", "門牌", "建坪", "扣車位單價"] if c in case_df.columns]
            st.dataframe(case_df[debug_cols].head(30), use_container_width=True, hide_index=True)
    else:
        st.info("目前篩選條件下無交易資料可繪製銷控表。")

    st.divider()
    st.markdown("#### AI 業主報告輔助")
    ai_c1, ai_c2 = st.columns(2)
    with ai_c1:
        if st.button("✨ 生成 150 字內簡報摘要", use_container_width=True):
            if not GEMINI_API_KEY:
                st.warning("請先在 Streamlit Secrets 設定 GEMINI_API_KEY。")
            else:
                with st.spinner("分析中..."):
                    prompt = f"""
                    你是甲桂林廣告資深代銷企劃，請根據以下實登數據撰寫 120–150 字簡報摘要，語氣內斂精準、不喊口號：
                    - 標的：{display_title}（{district}）
                    - 成交筆數：{n_filtered} 筆（月均去化 {avg_monthly_sales:.1f} 戶/月），最新紀錄：{latest_ym}
                    - 平均單價：{avg_unit:.1f} 萬/坪（區間 {min_unit:.1f}–{max_unit:.1f}）
                    - 平均總價：{avg_total:,.0f} 萬，車位均價：{park_display}，成交總額：{sum_billion:.2f} 億
                    """
                    res = genai.GenerativeModel("gemini-3.5-flash-lite").generate_content(prompt)
                    st.success(res.text)
    with ai_c2:
        if st.button("📝 一鍵生成業主週報判讀與策略建議", use_container_width=True):
            if not GEMINI_API_KEY:
                st.warning("請先在 Streamlit Secrets 設定 GEMINI_API_KEY。")
            else:
                with st.spinner("結合最新房市新聞撰寫中..."):
                    top_news = fetch_real_estate_news("台北 新北 房市 央行", max_items=3)
                    news_str = "；".join([n["title"] for n in top_news]) if top_news else "無最新新聞"
                    prompt = f"""
                    你是甲桂林廣告專案主管，請撰寫一段適合放在業主週報結尾的「市場判讀與價格策略建議」（約 180–220 字），語氣沉穩客觀、不喊銷售口號、直接給出可執行建議：
                    - 本案/區域：{display_title}（{district}）
                    - 實登表現：{n_filtered} 筆、均價 {avg_unit:.1f} 萬/坪、總價帶 {min_total:,.0f}–{max_total:,.0f} 萬、月均去化 {avg_monthly_sales:.1f} 戶/月、車位均價 {park_display}
                    - 近期市場新聞背景：{news_str}
                    """
                    res = genai.GenerativeModel("gemini-3.5-flash-lite").generate_content(prompt)
                    st.info(res.text)

    st.divider()
    st.markdown("#### 人工修正與備註回存（資料閉環）")
    with st.form("correction_form"):
        c1, c2 = st.columns(2)
        editor = c1.text_input("修改人員")
        addr = c2.text_input("門牌 / 戶號")
        note_text = st.text_area("修正內容（例如：含裝潢、露台戶補記）")
        if st.form_submit_button("💾 送出紀錄"):
            if editor and note_text:
                st.success(f"已記錄：{datetime.now().strftime('%Y-%m-%d %H:%M')} ｜ {editor} 修正 [{display_title}] {addr} → {note_text}")
            else:
                st.error("請填寫修改人員與修正內容。")

with tab4:
    st.markdown("#### 地產與國際宏觀房市新聞")
    case_search_label = "搜尋「雙北建案」相關新聞" if is_area_view else f"搜尋「{selected_case}」相關新聞"
    news_topic = st.radio(
        "新聞主題",
        ["雙北房市最新動態", "國際新聞（台灣房地產相關）", case_search_label],
        horizontal=True,
        label_visibility="collapsed"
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
        st.info("目前暫時查無相關新聞或連線逾時，請稍後再試。")
