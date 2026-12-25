import io
import json
import os
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

try:
    from zoneinfo import ZoneInfo
    TW_TZ = ZoneInfo("Asia/Taipei")
except Exception:
    TW_TZ = timezone(timedelta(hours=8))


def now_tw() -> datetime:
    return datetime.now(TW_TZ)


st.set_page_config(page_title="總體與房市指標｜分頁版", page_icon="📊", layout="wide")

CACHE_JSON = "macro_auto_cache.json"

PAGES = [
    "CPI（消費者物價指數）",
    "CCI（消費者信心指數）",
    "家戶人口／戶量變化",
    "租金／租房指數",
    "房貸利率／貸款負擔率",
]

# 預設保底資料（自動抓失敗或剛開機時先有畫面，不會全空）
DEFAULT_SERIES = {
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
    "家戶人口／戶量變化": [
        {"期間": "114Q1", "數值": 2.51, "單位": "人/戶"},
        {"期間": "114Q2", "數值": 2.50, "單位": "人/戶"},
        {"期間": "114Q3", "數值": 2.49, "單位": "人/戶"},
        {"期間": "114Q4", "數值": 2.48, "單位": "人/戶"},
        {"期間": "115Q1", "數值": 2.47, "單位": "人/戶"},
        {"期間": "115Q2", "數值": 2.46, "單位": "人/戶"},
    ],
    "租金／租房指數": [
        {"期間": "2026-06", "數值": 108.4, "單位": "指數"},
        {"期間": "2026-07", "數值": 108.9, "單位": "指數"},
        {"期間": "2026-08", "數值": 109.3, "單位": "指數"},
        {"期間": "2026-09", "數值": 109.7, "單位": "指數"},
        {"期間": "2026-10", "數值": 110.0, "單位": "指數"},
        {"期間": "2026-11", "數值": 110.3, "單位": "指數"},
    ],
    "房貸利率／貸款負擔率": [
        {"期間": "2026-06", "數值": 2.31, "單位": "利率%"},
        {"期間": "2026-07", "數值": 2.31, "單位": "利率%"},
        {"期間": "2026-08", "數值": 2.31, "單位": "利率%"},
        {"期間": "2026-09", "數值": 2.315, "單位": "利率%"},
        {"期間": "2026-10", "數值": 2.312, "單位": "利率%"},
    ],
}

PAGE_QUERIES = {
    "CPI（消費者物價指數）": "台灣 消費者物價指數 CPI 年增率 主計總處",
    "CCI（消費者信心指數）": "台灣 消費者信心指數 CCI 中央大學",
    "家戶人口／戶量變化": "台灣 戶量 每戶人口數 內政部",
    "租金／租房指數": "台灣 房租指數 租金 住宅價格指數 內政部",
    "房貸利率／貸款負擔率": "五大銀行 房貸利率 央行 貸款負擔率 內政部",
}


def load_cache() -> dict:
    if os.path.exists(CACHE_JSON):
        try:
            with open(CACHE_JSON, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_cache(data: dict) -> None:
    try:
        with open(CACHE_JSON, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


@st.cache_data(ttl=1800)
def fetch_news_rss(query: str, limit: int = 8) -> list:
    url = (
        f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}"
        "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    )
    try:
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=12)
        r.raise_for_status()
        root = ET.fromstring(r.content)
        out = []
        for item in root.findall("./channel/item")[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub = (item.findtext("pubDate") or "")[:16]
            src = (item.findtext("source") or "Google 新聞").strip()
            if title and link.startswith("http"):
                out.append({"title": title, "link": link, "pub": pub, "source": src})
        return out
    except Exception:
        return []


def try_auto_extract_value(page_name: str, headlines: list):
    """從最新新聞標題嘗試抓出最新數字（有抓到才回傳，沒抓到回傳 None）。"""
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


def auto_refresh_all(cache: dict) -> dict:
    series_map = cache.get("series") or {k: list(v) for k, v in DEFAULT_SERIES.items()}
    news_map = cache.get("news") or {}
    stamp = now_tw().strftime("%Y-%m-%d %H:%M")

    for page in PAGES:
        items = fetch_news_rss(PAGE_QUERIES[page], limit=8)
        if items:
            news_map[page] = items
        val = try_auto_extract_value(page, items)
        if val is not None:
            ym = now_tw().strftime("%Y-%m")
            cur_list = list(series_map.get(page) or DEFAULT_SERIES[page])
            unit = DEFAULT_SERIES[page][-1]["單位"]
            if cur_list and cur_list[-1]["期間"] == ym:
                cur_list[-1]["數值"] = val
            else:
                cur_list.append({"期間": ym, "數值": val, "單位": unit})
            series_map[page] = cur_list[-12:]

    new_cache = {"updated_at": stamp, "series": series_map, "news": news_map}
    save_cache(new_cache)
    return new_cache


cache = load_cache()
if not cache.get("series"):
    cache = auto_refresh_all(cache)

with st.sidebar:
    st.markdown("### 📑 獨立指標分頁（一次一頁）")
    current_page = st.radio("選擇指標頁", PAGES, label_visibility="collapsed")
    st.divider()
    if st.button("🔄 立即自動抓最新資料", use_container_width=True):
        fetch_news_rss.clear()
        cache = auto_refresh_all(cache)
        st.rerun()
    st.caption(f"最近自動更新：{cache.get('updated_at', '尚未更新')}（台灣時間）")

st.title(f"📊 {current_page}")

series_rows = cache["series"].get(current_page) or DEFAULT_SERIES[current_page]
df = pd.DataFrame(series_rows)

latest_val = df["數值"].iloc[-1]
prev_val = df["數值"].iloc[-2] if len(df) >= 2 else latest_val
delta_val = round(float(latest_val) - float(prev_val), 3)
unit = df["單位"].iloc[-1] if "單位" in df.columns else ""

c1, c2, c3 = st.columns(3)
c1.metric("最新數值", f"{latest_val} {unit}", f"{delta_val:+g}")
c2.metric("統計期數", f"{len(df)} 期")
c3.metric("最新期間", str(df["期間"].iloc[-1]))

fig = px.line(df, x="期間", y="數值", markers=True, title=f"{current_page} 走勢")
fig.update_layout(height=340, margin=dict(l=20, r=20, t=45, b=20))
st.plotly_chart(fig, use_container_width=True)

with st.expander("📋 數值明細與手動補登", expanded=False):
    edited = st.data_editor(df, use_container_width=True, hide_index=True, num_rows="dynamic")
    if st.button("💾 儲存此頁數值", key=f"save_{current_page}"):
        cache["series"][current_page] = edited.to_dict("records")
        cache["updated_at"] = now_tw().strftime("%Y-%m-%d %H:%M")
        save_cache(cache)
        st.success("已儲存！")
        st.rerun()

st.markdown("### 📰 自動抓取的最新相關動態")
news_items = cache.get("news", {}).get(current_page) or fetch_news_rss(PAGE_QUERIES[current_page], limit=8)
if news_items:
    for n in news_items:
        st.markdown(f"- [{n['title']}]({n['link']}) — *{n['source']} · {n['pub']}*")
else:
    st.caption("目前無法連上 RSS，保留快取數值。")
