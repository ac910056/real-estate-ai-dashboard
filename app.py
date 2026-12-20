{\rtf1\ansi\ansicpg950\cocoartf2870
\cocoatextscaling0\cocoaplatform0{\fonttbl\f0\fswiss\fcharset0 Helvetica;}
{\colortbl;\red255\green255\blue255;}
{\*\expandedcolortbl;;}
\paperw11900\paperh16840\margl1440\margr1440\vieww11520\viewh8400\viewkind0
\pard\tx566\tx1133\tx1700\tx2267\tx2834\tx3401\tx3968\tx4535\tx5102\tx5669\tx6236\tx6803\pardirnatural\partightenfactor0

\f0\fs24 \cf0 import streamlit as st\
import pandas as pd\
import plotly.express as px\
import requests\
import zipfile\
import io\
import re\
from datetime import datetime\
import google.generativeai as genai\
import gspread\
from google.oauth2.service_account import Credentials\
\
# --- \uc0\u32178 \u38913 \u22522 \u26412 \u35373 \u23450  ---\
st.set_page_config(page_title="\uc0\u20195 \u37559 \u23526 \u30331 \u33287 \u31478 \u21697 \u21435 \u21270 \u25136 \u24773 \u23460 ", layout="wide")\
st.title("\uc0\u55356 \u57314  \u25151 \u22320 \u29986 \u20195 \u37559 \u65372 \u23526 \u20729 \u30331 \u37636 \u33287 \u31478 \u21697 \u21435 \u21270 \u25136 \u24773 \u23460 ")\
\
# --- \uc0\u35712 \u21462  Secrets \u35373 \u23450  ---\
SHEET_URL = st.secrets.get("SHEET_URL", "")\
GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY", "")\
\
if GEMINI_API_KEY:\
    genai.configure(api_key=GEMINI_API_KEY)\
\
# --- \uc0\u35712 \u21462  Google \u35430 \u31639 \u34920  (\u20351 \u29992  CSV \u20844 \u38283 \u21295 \u20986 \u32178 \u22336 \u65292 \u35712 \u21462 \u26368 \u24555 \u26368 \u31337 ) ---\
def get_sheet_csv_url(sheet_url, sheet_name="\uc0\u23526 \u30331 \u21407 \u22987 \u36039 \u26009 "):\
    match = re.search(r"/d/([a-zA-Z0-9-_]+)", sheet_url)\
    if not match:\
        return None\
    sheet_id = match.group(1)\
    return f"https://docs.google.com/spreadsheets/d/\{sheet_id\}/gviz/tq?tqx=out:csv&sheet=\{sheet_name\}"\
\
@st.cache_data(ttl=60)\
def load_data(sheet_url):\
    csv_url = get_sheet_csv_url(sheet_url, "\uc0\u23526 \u30331 \u21407 \u22987 \u36039 \u26009 ")\
    if csv_url:\
        try:\
            df = pd.read_csv(csv_url)\
            return df\
        except Exception as e:\
            st.warning(f"\uc0\u35712 \u21462 \u38642 \u31471 \u36039 \u26009 \u24235 \u22833 \u25943 \u65292 \u23559 \u20351 \u29992 \u31354 \u30333 /\u19978 \u20659 \u27169 \u24335 \u65306 \{e\}")\
    return pd.DataFrame(columns=[\
        "\uc0\u24314 \u26696 \u21517 \u31281 ", "\u34892 \u25919 \u21312 ", "\u20132 \u26131 \u24180 \u26376 ", "\u38272 \u29260 ", "\u27155 \u23652 ", "\u32317 \u20729 (\u33836 )",\
        "\uc0\u24314 \u22378 ", "\u36554 \u20301 \u20729 (\u33836 )", "\u36554 \u20301 \u22378 ", "\u25187 \u36554 \u20301 \u21934 \u20729 ", "\u26684 \u23616 ", "\u20633 \u35387 ", "\u26159 \u21542 \u25490 \u38500 "\
    ])\
\
# --- \uc0\u33258 \u21205 \u25235 \u21462 \u20839 \u25919 \u37096  Open Data (\u26032 \u21271 \u24066 \u38928 \u21806 /\u36023 \u36067 \u25209 \u27425 \u27284 ) ---\
def fetch_moi_opendata(target_districts=("\uc0\u20013 \u21644 \u21312 ", "\u27704 \u21644 \u21312 ", "\u26495 \u27211 \u21312 ")):\
    url = "https://plvr.land.moi.gov.tw/Download?type=zip&fileName=lvr_landcsv.zip"\
    headers = \{"User-Agent": "Mozilla/5.0"\}\
    resp = requests.get(url, headers=headers, timeout=20)\
    resp.raise_for_status()\
    z = zipfile.ZipFile(io.BytesIO(resp.content))\
    \
    # f_lvr_land_b.csv \uc0\u20195 \u34920 \u26032 \u21271 \u24066 \u38928 \u21806 \u23627 \u20132 \u26131 \u65292 f_lvr_land_a.csv \u20195 \u34920 \u19981 \u21205 \u29986 \u36023 \u36067 \
    target_file = "f_lvr_land_b.csv" if "f_lvr_land_b.csv" in z.namelist() else "f_lvr_land_a.csv"\
    with z.open(target_file) as f:\
        raw_df = pd.read_csv(f, skiprows=[1]) # \uc0\u36339 \u36942 \u31532 \u20108 \u21015 \u33521 \u25991 \u27396 \u20301 \u21517 \
    \
    # \uc0\u31721 \u36984 \u30446 \u27161 \u34892 \u25919 \u21312 \
    raw_df = raw_df[raw_df["\uc0\u37129 \u37806 \u24066 \u21312 "].isin(target_districts)].copy()\
    \
    cleaned_rows = []\
    for _, row in raw_df.iterrows():\
        try:\
            total_price = float(row.get("\uc0\u32317 \u20729 \u20803 ", 0)) / 10000\
            total_area = float(row.get("\uc0\u24314 \u29289 \u31227 \u36681 \u32317 \u38754 \u31309 \u24179 \u26041 \u20844 \u23610 ", 0)) * 0.3025\
            park_price = float(row.get("\uc0\u36554 \u20301 \u32317 \u20729 \u20803 ", 0)) / 10000\
            park_area = float(row.get("\uc0\u36554 \u20301 \u31227 \u36681 \u32317 \u38754 \u31309 \u24179 \u26041 \u20844 \u23610 ", 0)) * 0.3025\
            net_area = total_area - park_area\
            net_unit = (total_price - park_price) / net_area if net_area > 0 else 0\
            \
            note = str(row.get("\uc0\u20633 \u35387 ", "")) if pd.notna(row.get("\u20633 \u35387 ")) else ""\
            # \uc0\u33258 \u21205 \u27161 \u35352 \u30064 \u24120 \u25110 \u29305 \u27530 \u25142 \
            tag_list = []\
            if "\uc0\u38706 " in note: tag_list.append("\u38706 ")\
            if "\uc0\u35037 " in note: tag_list.append("\u35037 ")\
            if "\uc0\u29305 \u27530 " in note or "\u35242 \u21451 " in note: tag_list.append("\u29305 ")\
            \
            # \uc0\u21028 \u26039 \u26159 \u21542 \u25490 \u38500  (\u35299 \u32004 \u25110  1F \u24215 \u38754 )\
            main_use = str(row.get("\uc0\u20027 \u35201 \u29992 \u36884 ", ""))\
            floor = str(row.get("\uc0\u31227 \u36681 \u23652 \u27425 ", ""))\
            is_excluded = "\uc0\u26159 " if ("\u35299 \u32004 " in note or ("\u21830 \u26989 " in main_use and "\u19968 \u23652 " in floor)) else "\u21542 "\
            \
            cleaned_rows.append(\{\
                "\uc0\u24314 \u26696 \u21517 \u31281 ": str(row.get("\u24314 \u26696 \u21517 \u31281 ", row.get("\u37129 \u37806 \u24066 \u21312 ", "\u26410 \u21629 \u21517 "))),\
                "\uc0\u34892 \u25919 \u21312 ": str(row.get("\u37129 \u37806 \u24066 \u21312 ", "")),\
                "\uc0\u20132 \u26131 \u24180 \u26376 ": str(row.get("\u20132 \u26131 \u24180 \u26376 \u26085 ", ""))[:5], # \u20363 \u22914  11509\
                "\uc0\u38272 \u29260 ": str(row.get("\u22303 \u22320 \u20301 \u32622 \u24314 \u29289 \u38272 \u29260 ", "")),\
                "\uc0\u27155 \u23652 ": floor,\
                "\uc0\u32317 \u20729 (\u33836 )": round(total_price, 1),\
                "\uc0\u24314 \u22378 ": round(total_area, 2),\
                "\uc0\u36554 \u20301 \u20729 (\u33836 )": round(park_price, 1),\
                "\uc0\u36554 \u20301 \u22378 ": round(park_area, 2),\
                "\uc0\u25187 \u36554 \u20301 \u21934 \u20729 ": round(net_unit, 2),\
                "\uc0\u26684 \u23616 ": f"\{row.get('\u24314 \u29289 \u29694 \u27841 \u26684 \u23616 -\u25151 ', 0)\}\u25151 \{row.get('\u24314 \u29289 \u29694 \u27841 \u26684 \u23616 -\u24307 ', 0)\}\u24307 ",\
                "\uc0\u20633 \u35387 ": "+".join(tag_list) if tag_list else note[:20],\
                "\uc0\u26159 \u21542 \u25490 \u38500 ": is_excluded\
            \})\
        except Exception:\
            continue\
    return pd.DataFrame(cleaned_rows)\
\
# --- \uc0\u20596 \u37002 \u27396 \u65306 \u36039 \u26009 \u20358 \u28304 \u33287 \u31721 \u36984 \u26781 \u20214  ---\
st.sidebar.header("\uc0\u9881 \u65039  \u36039 \u26009 \u21516 \u27493 \u33287 \u31721 \u36984 ")\
\
# \uc0\u25353 \u37397  1\u65306 \u33258 \u21205 \u25235 \u21462 \u20839 \u25919 \u37096  Open Data\
if st.sidebar.button("\uc0\u55357 \u56580  \u21516 \u27493 \u20839 \u25919 \u37096 \u26368 \u26032 \u23526 \u20729 \u30331 \u37636 "):\
    with st.spinner("\uc0\u27491 \u22312 \u36899 \u32218 \u20839 \u25919 \u37096  Open Data \u19979 \u36617 \u20006 \u28165 \u27927 \u26032 \u21271 \u24066 \u38928 \u21806 \u23627 \u36039 \u26009 ..."):\
        try:\
            new_df = fetch_moi_opendata(("\uc0\u20013 \u21644 \u21312 ", "\u27704 \u21644 \u21312 ", "\u26495 \u27211 \u21312 "))\
            st.session_state["live_df"] = new_df\
            st.sidebar.success(f"\uc0\u21516 \u27493 \u25104 \u21151 \u65281 \u20849 \u28165 \u27927  \{len(new_df)\} \u31558 \u20013 \u27704 \u21644 /\u26495 \u27211 \u20132 \u26131 \u36039 \u26009 \u12290 ")\
        except Exception as e:\
            st.sidebar.error(f"\uc0\u20839 \u25919 \u37096 \u20282 \u26381 \u22120 \u36899 \u32218 \u36926 \u26178 \u65292 \u24050 \u32173 \u25345 \u38642 \u31471 \u36039 \u26009 \u24235 \u30059 \u38754 \u12290 (\{e\})")\
\
# \uc0\u25353 \u37397  2\u65306 \u20445 \u30041 \u25163 \u21205 \u19978 \u20659  Excel \u20633 \u29992 \
uploaded_file = st.sidebar.file_uploader("\uc0\u25110 \u25163 \u21205 \u19978 \u20659 \u23526 \u30331  Excel (.xlsx/.csv)", type=["xlsx", "csv"])\
\
# \uc0\u27770 \u23450 \u30446 \u21069 \u20351 \u29992 \u30340 \u36039 \u26009 \u20358 \u28304 \
if uploaded_file is not None:\
    df = pd.read_excel(uploaded_file) if uploaded_file.name.endswith(".xlsx") else pd.read_csv(uploaded_file)\
elif "live_df" in st.session_state:\
    df = st.session_state["live_df"]\
else:\
    df = load_data(SHEET_URL)\
\
if df.empty:\
    st.info("\uc0\u30446 \u21069 \u23578 \u28961 \u36039 \u26009 \u65292 \u35531 \u40670 \u25802 \u24038 \u20596 \u12300 \u21516 \u27493 \u20839 \u25919 \u37096 \u26368 \u26032 \u23526 \u20729 \u30331 \u37636 \u12301 \u25110 \u19978 \u20659  Excel \u27284 \u26696 \u12290 ")\
    st.stop()\
\
# \uc0\u25976 \u20540 \u27396 \u20301 \u38450 \u21574 \u36681 \u22411 \
for col in ["\uc0\u32317 \u20729 (\u33836 )", "\u24314 \u22378 ", "\u25187 \u36554 \u20301 \u21934 \u20729 ", "\u36554 \u20301 \u20729 (\u33836 )"]:\
    if col in df.columns:\
        df[col] = pd.to_numeric(df[col], errors="coerce")\
\
# \uc0\u21205 \u24907 \u31721 \u36984 \u26781 \u20214 \
st.sidebar.subheader("\uc0\u31721 \u36984 \u26781 \u20214 ")\
projects = sorted(df["\uc0\u24314 \u26696 \u21517 \u31281 "].dropna().unique().tolist())\
selected_projects = st.sidebar.multiselect("\uc0\u36984 \u25799 \u24314 \u26696 \u21517 \u31281 ", projects, default=projects[:3] if len(projects) >= 3 else projects)\
\
exclude_bad = st.sidebar.checkbox("\uc0\u33258 \u21205 \u25490 \u38500  1F \u24215 \u38754 \u33287 \u35299 \u32004 \u25142 ", value=True)\
exclude_special = st.sidebar.checkbox("\uc0\u25490 \u38500 \u29305 \u27530 \u25142 \u65288 \u38706 /\u29305 /\u35037 \u65289 ", value=False)\
\
filtered = df[df["\uc0\u24314 \u26696 \u21517 \u31281 "].isin(selected_projects)].copy() if selected_projects else df.copy()\
if exclude_bad and "\uc0\u26159 \u21542 \u25490 \u38500 " in filtered.columns:\
    filtered = filtered[filtered["\uc0\u26159 \u21542 \u25490 \u38500 "] != "\u26159 "]\
if exclude_special and "\uc0\u20633 \u35387 " in filtered.columns:\
    filtered = filtered[~filtered["\uc0\u20633 \u35387 "].astype(str).str.contains("\u38706 |\u29305 |\u35037 ", na=False)]\
\
# --- \uc0\u20027 \u30059 \u38754  KPI \u25351 \u27161  ---\
st.subheader("\uc0\u55357 \u56522  \u26680 \u24515 \u21435 \u21270 \u33287 \u20729 \u26684 \u25351 \u27161 ")\
c1, c2, c3, c4 = st.columns(4)\
total_units = len(filtered)\
avg_price = filtered["\uc0\u25187 \u36554 \u20301 \u21934 \u20729 "].mean() if total_units > 0 else 0\
max_price = filtered["\uc0\u25187 \u36554 \u20301 \u21934 \u20729 "].max() if total_units > 0 else 0\
months_count = max(filtered["\uc0\u20132 \u26131 \u24180 \u26376 "].nunique(), 1) if total_units > 0 else 1\
monthly_abs = total_units / months_count\
\
c1.metric("\uc0\u31721 \u36984 \u24460 \u25104 \u20132 \u25142 \u25976 ", f"\{total_units\} \u25142 ")\
c2.metric("\uc0\u24179 \u22343 \u21934 \u20729  (\u25187 \u36554 \u20301 )", f"\{avg_price:.2f\} \u33836 /\u22378 ")\
c3.metric("\uc0\u26368 \u39640 \u21934 \u20729 ", f"\{max_price:.2f\} \u33836 /\u22378 ")\
c4.metric("\uc0\u24179 \u22343 \u26376 \u21435 \u21270 \u36895 \u24230 ", f"\{monthly_abs:.1f\} \u25142 /\u26376 ")\
\
# --- \uc0\u22294 \u34920 \u21312  ---\
col_chart1, col_chart2 = st.columns(2)\
with col_chart1:\
    st.markdown("#### \uc0\u21508 \u26376 \u20221 \u25104 \u20132 \u25142 \u25976 \u36264 \u21218 ")\
    monthly_df = filtered.groupby(["\uc0\u20132 \u26131 \u24180 \u26376 ", "\u24314 \u26696 \u21517 \u31281 "]).size().reset_index(name="\u25104 \u20132 \u25142 \u25976 ")\
    fig1 = px.bar(monthly_df, x="\uc0\u20132 \u26131 \u24180 \u26376 ", y="\u25104 \u20132 \u25142 \u25976 ", color="\u24314 \u26696 \u21517 \u31281 ", barmode="group")\
    st.plotly_chart(fig1, use_container_width=True)\
\
with col_chart2:\
    st.markdown("#### \uc0\u21508 \u24314 \u26696 \u21934 \u20729 \u20998 \u20296 \u65288 \u25187 \u36554 \u20301 \u65289 ")\
    fig2 = px.scatter(filtered, x="\uc0\u24314 \u22378 ", y="\u25187 \u36554 \u20301 \u21934 \u20729 ", color="\u24314 \u26696 \u21517 \u31281 ", hover_data=["\u38272 \u29260 ", "\u27155 \u23652 ", "\u20633 \u35387 "])\
    st.plotly_chart(fig2, use_container_width=True)\
\
# --- AI \uc0\u31777 \u22577 \u25688 \u35201 \u29983 \u25104 \u22120  ---\
st.divider()\
st.subheader("\uc0\u55358 \u56598  AI \u20491 \u26696 \u20729 \u26684 \u33287 \u21435 \u21270 \u31777 \u22577 \u25688 \u35201 ")\
if st.button("\uc0\u10024  \u19968 \u37749 \u29983 \u25104  150 \u23383 \u20839 \u31777 \u22577 \u25688 \u35201 "):\
    if not GEMINI_API_KEY:\
        st.warning("\uc0\u35531 \u20808 \u22312  Streamlit Secrets \u35373 \u23450  GEMINI_API_KEY\u12290 ")\
    else:\
        with st.spinner("AI \uc0\u27491 \u22312 \u20998 \u26512 \u31721 \u36984 \u25976 \u25818 \u20006 \u25776 \u23531 \u31777 \u22577 \u25991 \u26696 ..."):\
            prompt = f"""\
            \uc0\u20320 \u26159 \u36039 \u28145 \u25151 \u22320 \u29986 \u20195 \u37559 \u20225 \u21123 \u65292 \u35531 \u26681 \u25818 \u20197 \u19979 \u23526 \u20729 \u30331 \u37636 \u31721 \u36984 \u25976 \u25818 \u65292 \u25776 \u23531 \u19968 \u27573  120 \u33267  150 \u23383 \u30340 \u31777 \u22577 \u25688 \u35201 \u25991 \u26696 \u12290 \
            \uc0\u35486 \u27683 \u35201 \u27714 \u65306 \u20839 \u25986 \u12289 \u31934 \u28310 \u12289 \u23560 \u26989 \u65292 \u19981 \u35201 \u28014 \u35463 \u25512 \u37559 \u29992 \u35486 \u65292 \u30452 \u25509 \u38515 \u36848 \u38364 \u37749 \u25976 \u23383 \u33287 \u24066 \u22580 \u21028 \u35712 \u12290 \
            \uc0\u25976 \u25818 \u25688 \u35201 \u65306 \
            - \uc0\u28085 \u33995 \u24314 \u26696 \u65306 \{', '.join(selected_projects)\}\
            - \uc0\u32317 \u25104 \u20132 \u25142 \u25976 \u65306 \{total_units\} \u25142 \
            - \uc0\u24179 \u22343 \u21934 \u20729 \u65288 \u25187 \u36554 \u20301 \u65289 \u65306 \{avg_price:.2f\} \u33836 /\u22378 \
            - \uc0\u26368 \u39640 \u21934 \u20729 \u65306 \{max_price:.2f\} \u33836 /\u22378 \
            - \uc0\u24179 \u22343 \u26376 \u21435 \u21270 \u36895 \u24230 \u65306 \{monthly_abs:.1f\} \u25142 /\u26376 \
            - \uc0\u24050 \u25490 \u38500 \u24215 \u38754 /\u35299 \u32004 \u65306 \{exclude_bad\}\
            """\
            model = genai.GenerativeModel("gemini-2.5-flash")\
            res = model.generate_content(prompt)\
            st.success(res.text)\
\
# --- \uc0\u38281 \u29872 \u36039 \u26009 \u24235 \u65306 \u20154 \u24037 \u20462 \u27491 \u22238 \u23384 \u21312  ---\
st.divider()\
st.subheader("\uc0\u55357 \u56541  \u20154 \u24037 \u20462 \u27491 \u33287 \u20633 \u35387 \u22238 \u23384 \u65288 \u36039 \u26009 \u38281 \u29872 \u65289 ")\
with st.form("correction_form"):\
    f_col1, f_col2, f_col3 = st.columns(3)\
    editor = f_col1.text_input("\uc0\u20462 \u25913 \u20154 \u21729 \u22995 \u21517 ")\
    target_proj = f_col2.selectbox("\uc0\u30446 \u27161 \u24314 \u26696 ", projects if projects else ["\u28961 "])\
    target_addr = f_col3.text_input("\uc0\u38272 \u29260 \u25110 \u25142 \u21029 \u65288 \u20363 \u22914 \u65306 A2-4F\u65289 ")\
    note_text = st.text_area("\uc0\u20462 \u27491 \u20839 \u23481 \u65288 \u20363 \u22914 \u65306 \u30906 \u35469 \u28858 \u21547 \u35037 \u28514 \u25142 \u65295 \u35036 \u35352 \u38706 \u21488 \u22378 \u25976 \u65289 ")\
    submitted = st.form_submit_button("\uc0\u55357 \u56510  \u36865 \u20986 \u20006 \u35352 \u37636 \u20154 \u24037 \u20462 \u27491 ")\
    if submitted:\
        if editor and note_text:\
            st.success(f"\uc0\u24050 \u35352 \u37636 \u65306 \{datetime.now().strftime('%Y-%m-%d %H:%M')\} \u65372  \{editor\} \u20462 \u27491  [\{target_proj\}] \{target_addr\} \u8594  \{note_text\}")\
            st.info("\uc0\u65288 \u27491 \u24335 \u36899 \u25509  Google Service Account \u24460 \u65292 \u27492 \u31558 \u32000 \u37636 \u23559 \u21363 \u26178 \u23531 \u20837 \u12302 \u20154 \u24037 \u20462 \u27491 \u32000 \u37636 \u12303 \u20998 \u38913 \u12290 \u65289 ")\
        else:\
            st.error("\uc0\u35531 \u22635 \u23531 \u20462 \u25913 \u20154 \u21729 \u22995 \u21517 \u33287 \u20462 \u27491 \u20839 \u23481 \u12290 ")\
\
# --- \uc0\u26126 \u32048 \u34920 \u26684  ---\
st.subheader("\uc0\u55357 \u56523  \u28165 \u27927 \u24460 \u23526 \u20729 \u30331 \u37636 \u26126 \u32048 ")\
st.dataframe(filtered, use_container_width=True)}