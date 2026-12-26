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


def safe_str(val) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    s = str(val).strip()
    return "" if s.lower() in ("nan", "none", "<na>") else s


def sb_headers(prefer: str = ""):
    h = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
    }
    if prefer:
        h["Prefer"] = prefer
    return h


def verify_supabase_count():
    if not SUPABASE_KEY:
        print("   ⚠️ 缺少 SUPABASE_KEY，無法回查筆數")
        return
    try:
        r = requests.get(
            f"{SUPABASE_REST_URL}/projects",
            params={"select": "case_key", "limit": "5"},
            headers=sb_headers("count=exact"),
            timeout=20,
        )
        print(f"   回查狀態: HTTP {r.status_code}")
        print(f"   Content-Range: {r.headers.get('Content-Range', '無')}")
        if r.status_code == 200:
            sample = [row.get("case_key") for row in r.json()]
            print(f"   抽樣案名: {sample}")
        else:
            print(f"   回查失敗訊息: {r.text[:250]}")
    except Exception as e:
        print(f"   回查例外: {e}")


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
    names = [n for n in z.namelist() if n.lower().endswith("buildcase.csv")]
    target_names = [n for n in names if n.lower().startswith(("a_", "f_"))]
    print(f"   雙北 buildcase CSV: {target_names}")
    frames = []
    for name in target_names:
        raw = z.read(name)
        for enc in ("utf-8-sig", "cp950", "big5"):
            try:
                tmp = pd.read_csv(
                    io.BytesIO(raw),
                    encoding=enc,
                    dtype=str,
                    engine="python",
                    on_bad_lines="skip",
                )
                if not tmp.empty:
                    tmp.columns = [str(c).strip() for c in tmp.columns]
                    tmp["__src_file"] = name.lower()
                    frames.append(tmp)
                    break
            except Exception:
                continue
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def pick_col(row, cols, *kws) -> str:
    for c in cols:
        if any(k in str(c) for k in kws):
            v = safe_str(row.get(c, ""))
            if v:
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
    print(f"目標 Supabase: {SUPABASE_REST_URL}")
    print("1. 讀取已鎖定的建案清單...")
    locked_keys = fetch_locked_keys()
    print(f"   已鎖定 {len(locked_keys)} 案（將跳過不覆蓋）")

    print("2. 下載內政部 176351 預售屋備查...")
    df_176 = fetch_176351_df()
    if df_176.empty:
        print("   176351 無資料（本次略過寫入）")
        return

    cols = list(df_176.columns)
    print(f"   雙北 buildcase 原始筆數: {len(df_176)}")

    now_iso = datetime.now(timezone.utc).isoformat()
    by_key = {}
    for _, row in df_176.iterrows():
        raw_name = pick_col(row, cols, "建案名稱", "案名", "社區名稱")
        if not raw_name:
            continue
        ck = norm_case_key(raw_name)
        if not ck or ck in locked_keys:
            continue

        src = safe_str(row.get("__src_file", ""))
        city = "臺北市" if src.startswith("a_") else ("新北市" if src.startswith("f_") else "")
        layers_info = pick_col(row, cols, "地上層數", "總樓層", "樓層", "層棟戶數")
        total_units = pick_col(row, cols, "總戶數", "戶數", "棟戶")

        by_key[ck] = {
            "case_key": ck,
            "city": city,
            "district": pick_col(row, cols, "鄉鎮市區", "行政區"),
            "license_no": fmt_license_no(pick_col(row, cols, "建造執照", "使用執照", "執照號碼", "建照")),
            "land_no": pick_col(row, cols, "坐落基地", "基地坐落", "地號", "土地位置"),
            "builder": pick_col(row, cols, "起造人", "投資興建", "建設"),
            "floors": layers_info,
            "total_units": total_units,
            "escrow_bank": pick_col(row, cols, "履約擔保", "信託"),
            "source_tag": "moi_176351",
            "updated_at": now_iso,
        }

    print(f"3. 準備寫入 {len(by_key)} 筆雙北預售屋備查資料至 Supabase...")
    upsert_projects_batch(list(by_key.values()))

    print("4. 回查 Supabase projects 確認是否入庫...")
    verify_supabase_count()


if __name__ == "__main__":
    main()
