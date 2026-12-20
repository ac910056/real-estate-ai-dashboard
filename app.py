import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import requests
import zipfile
import io
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
import google.generativeai as genai

# --- 網頁設定 ---
st.set_page_config(page_title="甲桂林廣告雙北實登｜業主報告版", layout="wide")

# --- 自訂 CSS：白底圓角卡片＋標準銷控表 ---
st.markdown("""
<style>
    .block-container { padding-top: 1.8rem; padding-bottom: 2.5rem; max-width: 1260px; }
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
    .kpi-card { background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 12px; padding: 14px 18px; }
    .kpi-card-blue { background: #F0F6FF; border: 1px solid #DBEAFE; border-radius: 12px; padding: 14px 18px; }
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
    /* 銷控表 HTML 樣式 */
    .matrix-wrap { overflow-x: auto; border: 1px solid #CBD5E1; border-radius: 8px; margin-top: 10px; }
    table.sales-matrix { width: 100%; border-collapse: collapse; font-size: 0.84rem; text-align: center; }
    table.sales-matrix th {
        background: #EFF6FF; color: #0F172A; border: 1px solid #CBD5E1;
        padding: 6px 8px; font-weight: 700; white-space: nowrap;
    }
    table.sales-matrix th.sub-head { background: #F8FAFC; font-weight: 600; font-size: 0.8rem; color: #334155; }
    table.sales-matrix td {
        border: 1px solid #E2E8F0; padding: 5px 8px; white-space: nowrap; height: 28px;
    }
    table.sales-matrix td.floor-col { background: #F8FAFC; font-weight: 700; color: #0F172A; width: 56px; }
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

# --- 精準清理戶號（A1-07F號 -> A1；A10-12F號 -> A10；C棟02F號 -> C棟）---
def clean_unit_no(raw_unit):
    if pd.isna(raw_unit):
        return ""
    u = str(raw_unit).strip()
    # 1. 有 "-" 先取前半段（例：A1-07F號 -> A1、A10-05F號 -> A10）
    if "-" in u:
        u = u.split("-")[0].strip()
    # 2. 移除如 "02F號"、"12F"、"09樓" 等樓層尾綴（例：C棟02F號 -> C棟）
    u = re.sub(r"\d{1,2}\s*[Ff樓]\s*號?$", "", u)
    u = u.replace("號", "").strip()
    return u

# --- 戶號自然排序（讓 A2 排在 A10 前面）---
def natural_sort_key(s):
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r"(\d+)", str(s))]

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

# --- 直接上網搜集建案公開片段，再由 Gemini 交叉彙整（免試算表、真實聯網）---
@st.cache_data(ttl=3600)
def get_ai_basic_info(case_name, dist, first_ym, deal_summary_str):
    # 透過多組關鍵字抓取公開報導與網頁標題/摘要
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

# --- 解析手動上傳的內政部 Excel（相容「偉鉅中山双匯.xlsx」這類表頭在第 2 列的格式）---
def parse_uploaded_excel(file_obj):
    if file_obj.name.endswith(".csv"):
        raw = pd.read_csv(file_obj)
    else:
        raw = pd.read_excel(file_obj)
        # 偵測是否為內政部匯出檔（第 1 列為長標題，第 2 列才是「建物坐落、棟及號、建案名稱...」）
        first_col_name = str(raw.columns[0])
        if "預售屋案件" in first_col_name or "資料來源" in first_col_name or "Unnamed" in str(raw.columns[1]):
            file_obj.seek(0)
            raw = pd.read_excel(file_obj, skiprows=1)

    # 清理欄位名稱換行與空白
    raw.columns = [re.sub(r"\s+", "", str(c)) for c in raw.columns]

    # 如果已經是清洗好的標準格式就直接回傳
    if "扣車位單價" in raw.columns and "交易年月" in raw.columns:
        return raw

    cleaned_rows = []
    for _, row in raw.iterrows():
        try:
            case_name = str(row.get("建案名稱", "未命名")).strip()
            addr = str(row.get("建物坐落", row.get("土地位置建物門牌", ""))).strip()
            unit_clean = clean_unit_no(row.get("棟及號", ""))
            ym_str = format_ym(row.get("交易日期", row.get("交易年月日", "")))
            if len(ym_str) >= 4 and ym_str[:4].isdigit() and int(ym_str[:4]) < 2025:
                continue

            total_price = pd.to_numeric(row.get("總價(萬元)", 0), errors="coerce") or 0
            total_area = pd.to_numeric(row.get("總面積(坪)", 0), errors="coerce") or 0
            park_price = pd.to_numeric(row.get("車位總價(萬元)", 0), errors="coerce") or 0
            unit_price = pd.to_numeric(row.get("單價(萬元/坪)", 0), errors="coerce") or 0

            # 解析樓層（例： "2/15" -> "2F"）
            floor_raw = str(row.get("樓別/樓高", row.get("移轉層次", ""))).strip()
            floor = floor_raw.split("/")[0].strip() if "/" in floor_raw else floor_raw

            cancel_str = str(row.get("解約情形", ""))
            note = str(row.get("備註", "")) if pd.notna(row.get("備註")) else ""
            tags = []
            if "露" in note: tags.append("露")
            if "裝" in note: tags.append("裝")
            if "特殊" in note or "親友" in note: tags.append("特")
            is_excluded = "是" if ("解約" in cancel_str or "解約" in note or floor in ["1", "一層"]) else "否"

            # 粗略抓取行政區
            dist_match = re.search(r"([^\s]{2,3}[市縣]?[^\s]{2,3}[區鄉鎮市])", addr)
            dist = dist_match.group(1) if dist_match else "手動上傳"

            cleaned_rows.append({
                "建案名稱": case_name,
                "行政區": dist,
                "交易年月": ym_str,
                "門牌": addr,
                "戶號": unit_clean,
                "樓層": floor,
                "總價(萬)": round(float(total_price), 1),
                "建坪": round(float(total_area), 2),
                "車位價(萬)": round(float(park_price), 1),
                "車位坪": 0.0,
                "扣車位單價": round(float(unit_price), 2),
                "格局": str(row.get("建物格局", "")),
                "備註": "+".join(tags) if tags else note[:20],
                "是否排除": is_excluded
            })
        except Exception:
            continue
    return pd.DataFrame(cleaned_rows)

# --- 解析並清洗內政部雙北 CSV（含純戶號清洗與過濾 113 年以前資料）---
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
                unit_clean = clean_unit_no(row.get("棟及號", ""))

                cleaned_rows.append({
                    "建案名稱": str(row.get("建案名稱", row.get("鄉鎮市區", "未命名"))),
                    "行政區": dist,
                    "交易年月": ym_str,
                    "門牌": str(row.get("土地位置建物門牌", "")),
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

# --- 動態抓取 114 年起至當前年分所有季別＋當期 ---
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
    return combined.drop_duplicates(subset=["建案名稱", "門牌", "戶號", "樓層", "交易年月", "總價(萬)"])

# --- 側邊欄：資料管理 ---
with st.sidebar:
    st.markdown("### 資料管理")
    current_roc = datetime.now().year - 1911
    if st.button(f"🔄 同步雙北實登 (114–{current_roc}年)", use_container_width=True):
        with st.spinner(f"正在下載並合併雙北 114 年至 {current_roc} 年所有季別與當期資料..."):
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
    df = parse_uploaded_excel(uploaded_file)
elif "live_df" in st.session_state:
    df = st.session_state["live_df"]
else:
    df = pd.DataFrame()

if df.empty:
    st.info(f"請展開左側欄點擊「🔄 同步雙北實登 (114–{current_roc}年)」，或直接拖入內政部下載的實登 Excel 檔案。")
    st.stop()

# 數值與時間欄位整理（強制從 114 年起算）
for col in ["總價(萬)", "建坪", "扣車位單價", "車位價(萬)"]:
    if col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

if "戶號" in df.columns:
    df["戶號"] = df["戶號"].apply(clean_unit_no)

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
    all_projects = ["📊 【全區成交總覽】"] + sorted(df["建案名稱"].dropna().unique().tolist())
    selected_case = st.selectbox("選擇模式或建案", all_projects, label_visibility="collapsed")

is_area_view = (selected_case == "📊 【全區成交總覽】")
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
park_avg = case_df[case_df["車位價(萬)"] > 0]["車位價(萬)"].mean() if n_filtered > 0 else 0
park_str = f"，車位均{park_avg:.0f}萬" if pd.notna(park_avg) and park_avg > 0 else ""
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
                首筆實登 <b>{first_ym}</b> &nbsp;&nbsp;
                最新紀錄 <b>{latest_ym}</b>
            </div>
            <div style="color:#94A3B8;">ⓘ 已套用左側區域、時間與排除條件</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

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
    if is_area_view:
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
        col_info_h, col_info_link = st.columns([3.8, 1.2])
        with col_info_h:
            st.markdown(f'<div class="info-section-title">{selected_case}｜建案基本資料與個案特色</div>', unsafe_allow_html=True)
        with col_info_link:
            search_q = urllib.parse.quote(f"{selected_case} 樂居 建案")
            st.link_button("🔍 外部網站核對原案", f"https://www.google.com/search?q={search_q}", use_container_width=True)

        if not GEMINI_API_KEY:
            st.warning("請至 Streamlit 後台 Manage app → Settings → Secrets 新增 GEMINI_API_KEY，即可自動上網整理完整基本資料。")
        else:
            deal_str = f"實登 {n_filtered} 筆，均價 {avg_unit:.1f} 萬/坪{park_str}"
            with st.spinner(f"正在上網搜集「{selected_case}」公開資訊並交叉彙整..."):
                try:
                    info_md = get_ai_basic_info(selected_case, district, first_ym, deal_str)
                    with st.container(border=True):
                        st.markdown(info_md)
                except Exception as e:
                    st.error(f"基本資料載入失敗：{e}")

with tab2:
    st.markdown(f"#### {display_title}｜交易明細（{n_filtered} 筆）")
    st.dataframe(case_df, use_container_width=True, hide_index=True)

with tab3:
    st.markdown(f"#### {display_title}｜銷控表")
    if is_area_view:
        st.info("請在上方搜尋列選擇「單一建案」，即可檢視該建案的樓層×戶號銷控表。")
    elif n_filtered > 0:
        st.caption("紅字粗體代表 2026（115年）成交，黑字代表 2025（114年）成交；已保留完整戶號（A1、A2、A10、C棟...）垂直排列。")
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
            pivot_src["橫軸戶別"] = pivot_src["戶號"].apply(clean_unit_no)
        elif pivot_src["門牌"].astype(str).str.contains(r"\d+號").any():
            pivot_src["橫軸戶別"] = pivot_src["門牌"].apply(lambda a: re.search(r"(\d+號)", str(a)).group(1) if re.search(r"(\d+號)", str(a)) else str(a)[-4:])
        else:
            pivot_src["橫軸戶別"] = pivot_src.apply(
                lambda r: f"{str(r.get('格局','')).replace('0廳','')} ({r['建坪']:.0f}坪)" if pd.notna(r['建坪']) else "一般戶",
                axis=1
            )

        units = sorted(pivot_src["橫軸戶別"].dropna().unique().tolist(), key=natural_sort_key)
        max_f = int(pivot_src["樓層數"].max()) if pivot_src["樓層數"].max() > 0 else 15

        html = ['<div class="matrix-wrap"><table class="sales-matrix">']
        html.append('<thead><tr><th>樓層＼戶號</th>')
        for u in units:
            html.append(f'<th>{u}</th>')
        html.append('</tr>')
        html.append('<tr><th class="sub-head">平均建坪</th>')
        for u in units:
            avg_a = pivot_src[pivot_src["橫軸戶別"] == u]["建坪"].mean()
            html.append(f'<th class="sub-head">{avg_a:.1f}坪</th>' if pd.notna(avg_a) else '<th class="sub-head">-</th>')
        html.append('</tr>')
        html.append('<tr><th class="sub-head">平均總價</th>')
        for u in units:
            avg_t = pivot_src[pivot_src["橫軸戶別"] == u]["總價(萬)"].mean()
            html.append(f'<th class="sub-head">{avg_t:,.0f}萬</th>' if pd.notna(avg_t) else '<th class="sub-head">-</th>')
        html.append('</tr></thead><tbody>')

        for f in range(max_f, 0, -1):
            html.append(f'<tr><td class="floor-col">{f}F</td>')
            for u in units:
                sub = pivot_src[(pivot_src["樓層數"] == f) & (pivot_src["橫軸戶別"] == u)]
                if len(sub) > 0:
                    row = sub.iloc[0]
                    unit_p = row["扣車位單價"]
                    ym = str(row["交易年月"])
                    note = str(row.get("備註", "")) if pd.notna(row.get("備註")) else ""
                    tag = ""
                    for t in ["露", "特", "裝"]:
                        if t in note:
                            tag = f"({t})"
                            break
                    cls = "price-2026" if ("2026" in ym or "115" in ym) else "price-old"
                    html.append(f'<td class="{cls}">{unit_p:.2f}萬{tag}</td>')
                else:
                    html.append('<td></td>')
            html.append('</tr>')
        html.append('</tbody></table></div>')
        st.markdown("".join(html), unsafe_allow_html=True)
    else:
        st.info("目前篩選條件下無交易資料可繪製銷控表。")

    st.divider()
    st.markdown("#### AI 個案簡報摘要")
    if st.button("✨ 生成 150 字內簡報摘要"):
        if not GEMINI_API_KEY:
            st.warning("請先在 Streamlit Secrets 設定 GEMINI_API_KEY。")
        else:
            with st.spinner("分析中..."):
                prompt = f"""
                你是資深房地產代銷企劃，請根據以下實登數據撰寫 120–150 字簡報摘要，語氣內斂精準：
                - 標的：{display_title}（{district}）
                - 成交筆數：{n_filtered} 筆，最新紀錄：{latest_ym}
                - 平均單價：{avg_unit:.1f} 萬/坪（區間 {min_unit:.1f}–{max_unit:.1f}）
                - 平均總價：{avg_total:,.0f} 萬，成交總額：{sum_billion:.2f} 億
                """
                res = genai.GenerativeModel("gemini-3.5-flash-lite").generate_content(prompt)
                st.success(res.text)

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
