import io
import os
import re
import time
import zipfile
from datetime import datetime, timezone

import pandas as pd
import requests

SUPABASE_REST_URL = os.environ.get(
    "SUPABASE_REST_URL",
    "https://iosspxwozxchvpvjxyug.supabase.co/rest/v1",
).rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")
MOI_176351_ZIP_URL = "https://plvr.land.moi.gov.tw/opendata/lvr_buildcasecsv.zip"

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
        print(f"   讀取 locked keys 狀態: {r.status_code} {r.text[:120]}")
    except Exception as e:
        print(f"   讀取 locked keys 失敗: {e}")
    return set()


def fetch_176351_df() -> pd.DataFrame:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://plvr.land.moi.gov.tw/",
    }
    resp = None
    for attempt in range(1, 3):
        try:
            resp = requests.get(MOI_176351_ZIP_URL, headers=headers, timeout=(15, 60))
            print(f"   176351 HTTP {resp.status_code}, bytes={len(resp.content)}")
            resp.raise_for_status()
            break
        except Exception as e:
            print(f"   176351 第 {attempt} 次連線失敗: {e}")
            if attempt < 2:
                time.sleep(5)
            else:
                print("   ⚠️ 內政部主機封鎖或逾時，本次跳過 176351 下載")
                return pd.DataFrame()

    z = zipfile.ZipFile(io.BytesIO(resp.content))
    names = z.namelist()
    print(f"   ZIP 內檔案: {names[:10]}")
    frames = []
    for name in names:
        if not name.lower().endswith(".csv"):
            continue
        raw = z.read(name)
        for enc in ("utf-8-sig", "cp950", "big5"):
            try:
                tmp = pd.read_csv(io.BytesIO(raw), encoding=enc, engine="python", on_bad_lines="skip")
                if not tmp.empty:
                    tmp.columns = [str(c).strip() for c in tmp.columns]
                    tmp["__src_file"] = name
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
    if not rows:
        print("沒有可寫入的資料")
        return
    if not SUPABASE_KEY:
        print("缺少 SUPABASE_KEY")
        return
    ok_total = 0
    for i in range(0, len(rows), 200):
        chunk = rows[i : i + 200]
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
            print(f"寫入失敗 ({r.status_code}): {r.text[:250]}")
    print(f"已寫入／更新 projects：{ok_total} 筆")


def main():
    print("1. 讀取已鎖定的建案清單...")
    locked_keys = fetch_locked_keys()
    print(f"   已鎖定 {len(locked_keys)} 案（將跳過不覆蓋）")

    print("2. 下載內政部 176351 預售屋備查...")
    df_176 = fetch_176351_df()
    if df_176.empty:
        print("   176351 無資料（本次略過寫入）")
        return

    cols = list(df_176.columns)
    print(f"   原始總筆數: {len(df_176)}")
    print(f"   實際欄位名稱: {cols}")

    target_cols = [
        c
        for c in cols
        if any(k in str(c) for k in ("縣市", "市區", "行政區", "坐落", "座落", "地址", "__src_file"))
    ]
    if target_cols:
        combined = df_176[target_cols].astype(str).agg(" ".join, axis=1)
        mask = combined.str.contains("台北|臺北|新北", na=False)
        df_176 = df_176[mask].copy()
    print(f"   篩選雙北後筆數: {len(df_176)}")

    now_iso = datetime.now(timezone.utc).isoformat()
    by_key = {}
    for _, row in df_176.iterrows():
        raw_name = pick_col(row, cols, "建案名稱", "案名", "社區名稱", "名稱")
        if not raw_name:
            continue
        ck = norm_case_key(raw_name)
        if not ck or ck in locked_keys:
            continue

        above_f = pick_col(row, cols, "地上層數", "樓層")
        below_f = pick_col(row, cols, "地下層數")
        by_key[ck] = {
            "case_key": ck,
            "city": pick_col(row, cols, "縣市"),
            "district": pick_col(row, cols, "鄉鎮市區", "行政區"),
            "license_no": fmt_license_no(pick_col(row, cols, "建造執照", "使用執照", "執照號碼", "建照")),
            "land_no": pick_col(row, cols, "基地坐落", "座落基地", "地號", "基地"),
            "builder": pick_col(row, cols, "起造人", "投資興建", "建設"),
            "floors": f"地上{above_f}層 / 地下{below_f}層" if (above_f and below_f) else above_f,
            "total_units": pick_col(row, cols, "戶數", "棟戶"),
            "escrow_bank": pick_col(row, cols, "履約擔保", "信託"),
            "source_tag": "moi_176351",
            "updated_at": now_iso,
        }

    print(f"3. 準備寫入 {len(by_key)} 筆雙北預售屋備查資料至 Supabase...")
    upsert_projects_batch(list(by_key.values()))


if __name__ == "__main__":
    main()
