import io
import os
import re
import zipfile
from datetime import datetime, timezone

import pandas as pd
import requests

# --- 從環境變數讀取（GitHub Actions Secrets 會自動帶入） ---
SUPABASE_REST_URL = os.environ.get(
    "SUPABASE_REST_URL",
    "https://iosspxwozxchvpvjxyug.supabase.co/rest/v1",
).rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")

MOI_176351_ZIP_URL = "https://plvr.land.moi.gov.tw/opendata/lvr_buildcasecsv.zip"
NTPC_USE_LICENSE_CSV = (
    "https://data.ntpc.gov.tw/api/datasets/c1487d7b-fff1-43d3-a2ce-4716eab4d286/csv"
)
NTPC_ZONING_CSV = (
    "https://data.ntpc.gov.tw/api/datasets/3aa5fd0e-7595-484c-bd56-e13a1681d1c6/csv"
)

_FULL_TO_HALF = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ－",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-",
)


def norm_case_key(name: str) -> str:
    s = str(name or "").strip().translate(_FULL_TO_HALF)
    return re.sub(r"\s+", "", s)


def fmt_license_no(raw_no: str) -> str:
    s = re.sub(r"\.0$", "", str(raw_no or "").strip())
    if not s or s.lower() == "nan":
        return ""
    m = re.match(r"^(\d{2,3}[^\d]+字)(?!第)(\d+)(?!號)$", s)
    return f"{m.group(1)}第{m.group(2)}號" if m else s


def sb_headers(prefer: str = ""):
    h = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
    }
    if prefer:
        h["Prefer"] = prefer
    return h


def fetch_locked_keys() -> set:
    """讀取 Supabase projects 表中已鎖定的 case_key，同步時跳過不覆蓋。"""
    if not SUPABASE_KEY:
        return set()
    try:
        r = requests.get(
            f"{SUPABASE_REST_URL}/projects",
            params={"select": "case_key", "is_locked": "eq.true"},
            headers=sb_headers(),
            timeout=20,
        )
        if r.status_code == 200:
            return {row["case_key"] for row in r.json() if row.get("case_key")}
    except Exception as e:
        print(f"讀取 locked keys 失敗: {e}")
    return set()


def fetch_176351_df() -> pd.DataFrame:
    """下載內政部 176351 預售屋建案備查資料（含建照字號、總戶數、起造人、履約擔保）。"""
    resp = requests.get(MOI_176351_ZIP_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
    resp.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(resp.content))
    frames = []
    for name in z.namelist():
        if not name.lower().endswith(".csv"):
            continue
        raw = z.read(name)
        for enc in ("utf-8-sig", "cp950", "big5"):
            try:
                tmp = pd.read_csv(io.BytesIO(raw), encoding=enc, engine="python", on_bad_lines="skip")
                if not tmp.empty:
                    frames.append(tmp)
                    break
            except Exception:
                continue
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def pick_col(row, cols, *kws) -> str:
    for c in cols:
        if any(k in str(c) for k in kws):
            v = str(row.get(c, "")).strip()
            if v and v.lower() != "nan":
                return v
    return ""


def upsert_projects_batch(rows: list):
    if not rows or not SUPABASE_KEY:
        print("沒有可寫入的資料或缺少 SUPABASE_KEY")
        return
    chunk_size = 200
    ok_total = 0
    for i in range(0, len(rows), chunk_size):
        chunk = rows[i : i + chunk_size]
        r = requests.post(
            f"{SUPABASE_REST_URL}/projects",
            params={"on_conflict": "case_key"},
            headers=sb_headers("resolution=merge-duplicates,return=minimal"),
            json=chunk,
            timeout=30,
        )
        if r.status_code in (200, 201, 204):
            ok_total += len(chunk)
        else:
            print(f"寫入失敗 ({r.status_code}): {r.text[:200]}")
    print(f"已寫入／更新 projects：{ok_total} 筆")


def main():
    print("1. 讀取已鎖定的建案清單...")
    locked_keys = fetch_locked_keys()
    print(f"   已鎖定 {len(locked_keys)} 案（將跳過不覆蓋）")

    print("2. 下載內政部 176351 預售屋備查...")
    df_176 = fetch_176351_df()
    if df_176.empty:
        print("   176351 無資料")
        return

    cols = list(df_176.columns)
    # 只保留雙北（台北市 / 臺北市 / 新北市）
    city_col = next((c for c in cols if any(k in str(c) for k in ("縣市", "市區"))), None)
    if city_col:
        mask = df_176[city_col].astype(str).str.contains("台北|臺北|新北", na=False)
        df_176 = df_176[mask].copy()

    now_iso = datetime.now(timezone.utc).isoformat()
    by_key = {}
    for _, row in df_176.iterrows():
        raw_name = pick_col(row, cols, "建案名稱", "案名", "名稱")
        if not raw_name:
            continue
        ck = norm_case_key(raw_name)
        if not ck or ck in locked_keys:
            continue

        city = pick_col(row, cols, "縣市")
        district = pick_col(row, cols, "鄉鎮市區", "行政區")
        lic_no = fmt_license_no(pick_col(row, cols, "建造執照", "使用執照", "執照號碼", "建照"))
        land_no = pick_col(row, cols, "基地坐落", "座落基地", "地號")
        builder = pick_col(row, cols, "起造人", "投資興建", "建設")
        total_units = pick_col(row, cols, "戶數", "棟戶")
        above_f = pick_col(row, cols, "地上層數", "樓層")
        below_f = pick_col(row, cols, "地下層數")
        floors = f"地上{above_f}層 / 地下{below_f}層" if (above_f and below_f) else above_f
        escrow_bank = pick_col(row, cols, "履約擔保", "信託")

        by_key[ck] = {
            "case_key": ck,
            "city": city,
            "district": district,
            "license_no": lic_no,
            "land_no": land_no,
            "builder": builder,
            "floors": floors,
            "total_units": total_units,
            "escrow_bank": escrow_bank,
            "source_tag": "moi_176351",
            "updated_at": now_iso,
        }

    print(f"3. 準備寫入 {len(by_key)} 筆雙北預售屋備查資料至 Supabase...")
    upsert_projects_batch(list(by_key.values()))


if __name__ == "__main__":
    main()
