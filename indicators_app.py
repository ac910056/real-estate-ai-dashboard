import io
import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="指數與 K 線指標戰情室",
    page_icon="📈",
    layout="wide",
)

TIMEFRAMES = ["5分", "15分", "1H", "4H"]


def calc_ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def calc_indicators(df: pd.DataFrame) -> dict:
    """依標準 OHLCV DataFrame 計算最新一筆 EMA、BOLL、VOL、RSI、MACD、KDJ。"""
    close = pd.to_numeric(df["close"], errors="coerce")
    high = pd.to_numeric(df["high"], errors="coerce")
    low = pd.to_numeric(df["low"], errors="coerce")
    vol = pd.to_numeric(df["volume"], errors="coerce")

    ema20 = calc_ema(close, 20)
    ema60 = calc_ema(close, 60)

    mid = close.rolling(20).mean()
    std = close.rolling(20).std()
    upper = mid + 2 * std
    lower = mid - 2 * std

    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))

    ema12 = calc_ema(close, 12)
    ema26 = calc_ema(close, 26)
    dif = ema12 - ema26
    dea = calc_ema(dif, 9)
    macd_hist = (dif - dea) * 2

    low_min = low.rolling(9).min()
    high_max = high.rolling(9).max()
    rsv = ((close - low_min) / (high_max - low_min).replace(0, np.nan)) * 100
    k = rsv.ewm(com=2, adjust=False).mean()
    d = k.ewm(com=2, adjust=False).mean()
    j = 3 * k - 2 * d

    vol_ma20 = vol.rolling(20).mean()
    vol_ratio = (vol.iloc[-1] / vol_ma20.iloc[-1]) if (len(vol) >= 20 and vol_ma20.iloc[-1]) else np.nan

    return {
        "收盤": round(float(close.iloc[-1]), 2),
        "EMA20": round(float(ema20.iloc[-1]), 2),
        "EMA60": round(float(ema60.iloc[-1]), 2),
        "BOLL(下/中/上)": f"{lower.iloc[-1]:.2f} / {mid.iloc[-1]:.2f} / {upper.iloc[-1]:.2f}",
        "VOL量比": f"{vol_ratio:.2f}x" if pd.notna(vol_ratio) else "-",
        "RSI(14)": round(float(rsi.iloc[-1]), 2) if pd.notna(rsi.iloc[-1]) else np.nan,
        "MACD(DIF/DEA/柱)": f"{dif.iloc[-1]:.2f} / {dea.iloc[-1]:.2f} / {macd_hist.iloc[-1]:.2f}",
        "KDJ(K/D/J)": f"{k.iloc[-1]:.1f} / {d.iloc[-1]:.1f} / {j.iloc[-1]:.1f}",
    }


def _normalize_ohlcv(raw_df: pd.DataFrame) -> pd.DataFrame:
    col_map = {}
    for c in raw_df.columns:
        lc = str(c).strip().lower()
        if lc in ("open", "開盤", "開盤價"):
            col_map[c] = "open"
        elif lc in ("high", "最高", "最高價"):
            col_map[c] = "high"
        elif lc in ("low", "最低", "最低價"):
            col_map[c] = "low"
        elif lc in ("close", "收盤", "收盤價"):
            col_map[c] = "close"
        elif lc in ("volume", "vol", "成交量", "量"):
            col_map[c] = "volume"
    df = raw_df.rename(columns=col_map).copy()
    for req in ("open", "high", "low", "close", "volume"):
        if req not in df.columns:
            df[req] = 0.0
    return df


st.title("📈 指數／K 線多週期指標面板")
st.caption("獨立於雙北實登 `app.py`，專門處理 5分 / 15分 / 1H / 4H 指標總表與教練小結。")

symbol = st.text_input("標的代號 / 名稱", value="BTCUSDT / 台指")

uploaded_img = st.file_uploader("上傳 K 線截圖（留作盤面參考）", type=["png", "jpg", "jpeg", "webp"])
if uploaded_img is not None:
    st.image(uploaded_img, caption=f"{symbol} K 線截圖", use_container_width=True)

st.markdown("### 匯入各週期 K 線 CSV（可擇一或全傳；沒傳就用下方手動輸入）")
tf_dfs = {}
cols = st.columns(4)
for idx, tf in enumerate(TIMEFRAMES):
    with cols[idx]:
        f = st.file_uploader(f"{tf} CSV", type=["csv"], key=f"csv_{tf}")
        if f is not None:
            try:
                tf_dfs[tf] = _normalize_ohlcv(pd.read_csv(io.BytesIO(f.getvalue())))
            except Exception as e:
                st.warning(f"{tf} 解析失敗：{e}")

rows = []
for tf in TIMEFRAMES:
    if tf in tf_dfs and len(tf_dfs[tf]) >= 26:
        m = calc_indicators(tf_dfs[tf])
        rows.append({"週期": tf, **m})
    else:
        rows.append({
            "週期": tf,
            "收盤": "-",
            "EMA20": "-",
            "EMA60": "-",
            "BOLL(下/中/上)": "-",
            "VOL量比": "-",
            "RSI(14)": "-",
            "MACD(DIF/DEA/柱)": "-",
            "KDJ(K/D/J)": "-",
        })

st.markdown("### 多週期指標數值表（5分 / 15分 / 1H / 4H）")
table_df = pd.DataFrame(rows)
edited_df = st.data_editor(table_df, use_container_width=True, hide_index=True, num_rows="fixed")

st.markdown("### 教練小結與總結分析")
coach_note = st.text_area(
    "盤面重點／紀律提醒",
    height=120,
    placeholder="例：1H 站上 EMA60 但 4H 仍在布林中軌下，先看量能是否放大再決定追單或等回測；嚴守停損與槓桿上限。",
)
if st.button("產生總結摘要", type="primary"):
    filled_tfs = [r["週期"] for r in edited_df.to_dict("records") if r.get("收盤") not in ("", "-", None)]
    st.success(
        f"**{symbol} 總結**：已對齊週期 {', '.join(filled_tfs) if filled_tfs else '尚未填入數值'}。"
        f"重點觀察：{(coach_note or '請補齊各週期 EMA／RSI／MACD 與量比後再下單。').strip()}"
    )
