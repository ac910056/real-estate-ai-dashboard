"""全雙北建案批次精準定位與樓高修復腳本。

流程：
1. 從 Supabase 讀取所有 `projects`（約 1,494 案）、既有 `case_geo_cache`、以及 `lvr_transactions` 預售案地址與總樓層。
2. 跳過 `case_geo_cache` 中已經是精準定位（manual / nlsc_landno / nlsc_doorplate / arcgis / nominatim / nlsc_road）的建案。
3. 以多執行緒呼叫 `geo_engine.resolve_case_location`（優先國土測繪 176351 地號 -> 門牌 -> ArcGIS -> 路名），
   每完成一批立即 upsert 寫入 Supabase `case_geo_cache` 並回寫 `projects.lat / lon / land_bbox`。
4. 同步修正 `projects.floors` 誤存 `total_units` 的歷史紀錄（以實登 `total_floors` 眾數為準）。
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from geo_engine import resolve_case_location, in_taipei_bounds

_CN_DIG = {"零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}

def parse_cn_floor(raw):
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    m = re.search(r"(\d+)", s)
    if m:
        v = int(m.group(1))
        return v if 2 <= v <= 55 else None
    mc = re.search(r"([一二三四五六七八九十]+)", s)
    if mc:
        tok = mc.group(1)
        if tok == "十":
            v = 10
        elif "十" in tok:
            l, r = tok.split("十", 1)
            v = (_CN_DIG.get(l, 1) if l else 1) * 10 + (_CN_DIG.get(r, 0) if r else 0)
        else:
            v = _CN_DIG.get(tok, 0)
        return v if 2 <= v <= 55 else None
    return None

SB_URL = os.environ.get("SUPABASE_URL", "https://iosspxwozxchvpvjxyug.supabase.co").rstrip("/")
SB_KEY = os.environ.get(
    "SUPABASE_KEY",
    "sb_publishable_8Hnn_pmeNpXOylbikCJHCQ_JzDmj7U1",
)

DIST_CENTERS = {
    "台北市中正區": [25.0324, 121.5183], "台北市大同區": [25.0631, 121.5133],
    "台北市中山區": [25.0644, 121.5335], "台北市松山區": [25.0500, 121.5577],
    "台北市大安區": [25.0264, 121.5435], "台北市萬華區": [25.0345, 121.4998],
    "台北市信義區": [25.0306, 121.5720], "台北市士林區": [25.0928, 121.5250],
    "台北市北投區": [25.1324, 121.5013], "台北市內湖區": [25.0697, 121.5890],
    "台北市南港區": [25.0547, 121.6070], "台北市文山區": [24.9890, 121.5705],
    "新北市板橋區": [25.0114, 121.4628], "新北市三重區": [25.0615, 121.4881],
    "新北市中和區": [24.9994, 121.4988], "新北市永和區": [25.0080, 121.5159],
    "新北市新莊區": [25.0359, 121.4504], "新北市新店區": [24.9676, 121.5418],
    "新北市土城區": [24.9722, 121.4434], "新北市蘆洲區": [25.0849, 121.4737],
    "新北市汐止區": [25.0621, 121.6416], "新北市樹林區": [24.9908, 121.4205],
    "新北市鶯歌區": [24.9554, 121.3545], "新北市三峽區": [24.9344, 121.3689],
    "新北市淡水區": [25.1695, 121.4408], "新北市林口區": [25.0775, 121.3916],
    "新北市五股區": [25.0827, 121.4382], "新北市泰山區": [25.0589, 121.4308],
    "新北市八里區": [25.1455, 121.3982], "新北市瑞芳區": [25.1091, 121.8112],
    "新北市深坑區": [25.0023, 121.6159], "新北市金山區": [25.2219, 121.6378],
    "新北市三芝區": [25.2581, 121.5008], "新北市萬里區": [25.1806, 121.6892],
    "新北市石門區": [25.2904, 121.5667], "新北市石碇區": [24.9913, 121.6587],
    "新北市坪林區": [24.9373, 121.7112], "新北市平溪區": [25.0259, 121.7393],
    "新北市雙溪區": [25.0335, 121.8657], "新北市貢寮區": [25.0218, 121.9082],
    "新北市烏來區": [24.8653, 121.5513],
}


def sb_get_all(table: str, select: str, extra: str = "", page_size: int = 1000):
    out = []
    offset = 0
    while True:
        sep = "&" if extra else ""
        url = f"{SB_URL}/rest/v1/{table}?select={urllib.parse.quote(select, safe=',*')}{sep}{extra}&limit={page_size}&offset={offset}"
        req = urllib.request.Request(
            url,
            headers={
                "apikey": SB_KEY,
                "Authorization": f"Bearer {SB_KEY}",
                "Accept": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            batch = json.loads(r.read().decode("utf-8"))
        if not batch:
            break
        out.extend(batch)
        if len(batch) < page_size:
            break
        offset += page_size
    return out


def sb_upsert(table: str, rows: list, on_conflict: str):
    if not rows:
        return True
    url = f"{SB_URL}/rest/v1/{table}?on_conflict={urllib.parse.quote(on_conflict)}"
    body = json.dumps(rows, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "apikey": SB_KEY,
            "Authorization": f"Bearer {SB_KEY}",
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates,return=minimal",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status in (200, 201, 204)
    except Exception as e:
        print(f"[upsert {table} err] {e}", flush=True)
        return False


def sb_patch_project(case_key: str, payload: dict):
    url = f"{SB_URL}/rest/v1/projects?case_key=eq.{urllib.parse.quote(case_key)}"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="PATCH",
        headers={
            "apikey": SB_KEY,
            "Authorization": f"Bearer {SB_KEY}",
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status in (200, 204)
    except Exception:
        return False


def clean_city_dist(city: str, dist: str) -> str:
    c = (city or "").replace("臺", "台").strip()
    d = (dist or "").replace("臺", "台").strip()
    if d.startswith("台北市") or d.startswith("新北市"):
        return d
    if c in ("台北市", "新北市") and d:
        return f"{c}{d}"
    return d or c


def main():
    t0 = time.time()
    print("1) 載入 Supabase projects / case_geo_cache / lvr_transactions(預售)...", flush=True)
    projects = sb_get_all(
        "projects",
        "case_key,city,district,land_no,floors,total_units,lat,lon",
    )
    existing_geo = sb_get_all("case_geo_cache", "case_key,district,lat,lon,bbox,source,query_text")
    geo_map = {r["case_key"]: r for r in existing_geo}

    # 讀取所有預售實登的 case_name, district, address, total_floors（分頁拉取）
    lvr_presale = sb_get_all(
        "lvr_transactions",
        "case_name,district,address,total_floors",
        extra="deal_type=eq." + urllib.parse.quote("預售"),
        page_size=1000,
    )
    print(
        f"   projects={len(projects)}, existing_geo={len(existing_geo)}, lvr_presale_rows={len(lvr_presale)}",
        flush=True,
    )

    lvr_addr = {}
    lvr_dist = {}
    lvr_floors = defaultdict(Counter)
    lvr_counts = Counter()
    for r in lvr_presale:
        cn = str(r.get("case_name") or "").strip()
        if not cn or cn == "None":
            continue
        lvr_counts[cn] += 1
        if cn not in lvr_addr and r.get("address"):
            lvr_addr[cn] = str(r["address"]).strip()
        if cn not in lvr_dist and r.get("district"):
            lvr_dist[cn] = str(r["district"]).replace("臺", "台").strip()
        tf = parse_cn_floor(r.get("total_floors"))
        if tf and 2 <= tf <= 55:
            lvr_floors[cn][tf] += 1

    # 2) 先修正 projects.floors 誤存 total_units 的紀錄，順便把已有精準座標回寫 projects.lat/lon
    proj_by_key = {str(p["case_key"]).strip(): p for p in projects if p.get("case_key")}
    floor_fix_cnt = 0
    for ck, p in proj_by_key.items():
        patch = {}
        # 修正 floors
        f_raw = str(p.get("floors") or "").strip()
        u_raw = str(p.get("total_units") or "").strip()
        if lvr_floors.get(ck):
            real_f = lvr_floors[ck].most_common(1)[0][0]
            if (not f_raw) or (f_raw == u_raw and int(re.sub(r"\D", "", f_raw) or 0) > 45) or (
                f_raw.isdigit() and int(f_raw) > 55
            ):
                patch["floors"] = f"{real_f}F"
        # 同步既有精準座標到 projects
        g = geo_map.get(ck)
        if g and g.get("source") in ("manual", "nlsc_landno", "nlsc_doorplate", "arcgis", "nominatim", "nlsc_road"):
            if not p.get("lat") or not p.get("lon"):
                patch["lat"] = g["lat"]
                patch["lon"] = g["lon"]
                if g.get("bbox"):
                    patch["land_bbox"] = g["bbox"]
        if patch:
            if sb_patch_project(ck, patch):
                floor_fix_cnt += 1
    print(f"2) 已同步修正 projects 樓高/既有座標：{floor_fix_cnt} 筆", flush=True)

    # 3) 組合待定位清單（優先：有實登成交量多的案子，其次所有 projects）
    GOOD_SOURCES = {"manual", "nlsc_landno", "nlsc_doorplate", "arcgis", "nominatim", "nlsc_road"}
    todo_keys = []
    seen = set()

    # 先放有預售實登的案子（依筆數由高到低）
    for cn, _ in lvr_counts.most_common():
        if cn in seen:
            continue
        seen.add(cn)
        g = geo_map.get(cn)
        if g and g.get("source") in GOOD_SOURCES and in_taipei_bounds(g.get("lat", 0), g.get("lon", 0)):
            continue
        p = proj_by_key.get(cn, {})
        dist = clean_city_dist(p.get("city", ""), p.get("district", "")) or lvr_dist.get(cn, "")
        land_no = str(p.get("land_no") or "").strip()
        door = lvr_addr.get(cn, "")
        if dist or land_no or door:
            todo_keys.append((cn, dist, land_no, door))

    # 再放所有 projects 剩餘案子（都有 176351 地號！）
    for ck, p in proj_by_key.items():
        if ck in seen:
            continue
        seen.add(ck)
        g = geo_map.get(ck)
        if g and g.get("source") in GOOD_SOURCES and in_taipei_bounds(g.get("lat", 0), g.get("lon", 0)):
            continue
        dist = clean_city_dist(p.get("city", ""), p.get("district", ""))
        land_no = str(p.get("land_no") or "").strip()
        door = lvr_addr.get(ck, "")
        if land_no or door:
            todo_keys.append((ck, dist, land_no, door))

    print(f"3) 待精準定位建案總計：{len(todo_keys)} 案（開始 12 併發定位）...", flush=True)

    lock = threading.Lock()
    geo_batch = []
    done_cnt = 0
    exact_cnt = 0
    src_counter = Counter()

    def flush_batch(force=False):
        nonlocal geo_batch
        with lock:
            if not geo_batch or (not force and len(geo_batch) < 40):
                return
            to_send = geo_batch
            geo_batch = []
        sb_upsert("case_geo_cache", to_send, "case_key")
        for row in to_send:
            if row["case_key"] in proj_by_key and row["source"] in GOOD_SOURCES:
                sb_patch_project(
                    row["case_key"],
                    {
                        "lat": row["lat"],
                        "lon": row["lon"],
                        **({"land_bbox": row["bbox"]} if row.get("bbox") else {}),
                    },
                )

    def worker(item):
        nonlocal done_cnt, exact_cnt
        ck, dist, land_no, door = item
        rec = resolve_case_location(
            case_key=ck,
            district=dist,
            land_no=land_no,
            doorplate=door,
            geo_cache={},
            dist_centers=DIST_CENTERS,
            on_save=None,
            force_refresh=True,
        )
        src = rec.get("source", "miss")
        with lock:
            done_cnt += 1
            src_counter[src] += 1
            if src in GOOD_SOURCES:
                exact_cnt += 1
                geo_batch.append(
                    {
                        "case_key": ck,
                        "district": dist,
                        "lat": rec["lat"],
                        "lon": rec["lon"],
                        "bbox": rec.get("bbox"),
                        "source": src,
                        "query_text": rec.get("query_text", ""),
                        "is_manual": False,
                    }
                )
            d = done_cnt
            ex = exact_cnt
        if d % 40 == 0:
            flush_batch(force=True)
            elapsed = time.time() - t0
            print(
                f"   [進度 {d}/{len(todo_keys)}] 精準成功 {ex} 案 | 耗時 {elapsed:.0f}s | {dict(src_counter)}",
                flush=True,
            )

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(worker, todo_keys))

    flush_batch(force=True)
    print(
        f"=== 批次定位完成！處理 {done_cnt} 案，精準寫入 {exact_cnt} 案，總耗時 {time.time()-t0:.1f}s ===",
        flush=True,
    )
    print("來源分布：", dict(src_counter), flush=True)


if __name__ == "__main__":
    main()
