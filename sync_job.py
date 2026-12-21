def fetch_176351_df() -> pd.DataFrame:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://plvr.land.moi.gov.tw/",
    }
    resp = requests.get(MOI_176351_ZIP_URL, headers=headers, timeout=90)
    print(f"   176351 HTTP {resp.status_code}, bytes={len(resp.content)}")
    resp.raise_for_status()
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
                    tmp["__src_file"] = name
                    frames.append(tmp)
                    break
            except Exception:
                continue
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
