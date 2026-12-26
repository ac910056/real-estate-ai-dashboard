"""銷售用「電子表板」模組（Streamlit + Supabase 雲端同步）。

四大銷售模組：
  1. 地段環境（交通／學區／商圈／重大建設空拍圖與生活圈圖）
  2. 卡司團隊（建設品牌／建築師／公設景觀／結構燈光大師簡介）
  3. 平面圖（全區配置圖／標準層平面圖／各房型家配圖）
  4. 建材配備（廚具／衛浴／結構制震／智慧家居與工法亮點）

支援：
- 🎬 現場帶客「簡報播放模式」：大圖輪播、上下頁切換、頁碼縮圖條、右側重點講稿卡。
- 📥 「素材匯入與管理」：一次上傳多張圖片（PNG/JPG/WEBP）或整份 PDF（自動用 pdftoppm 轉高解析圖頁），
  直接存進 Supabase Storage (`case-media`) 並寫入 `sales_boards` 資料表，全團隊同步即時簡報。
"""

from __future__ import annotations

import html
import os
import re
import subprocess
import tempfile
import time
import urllib.parse
from typing import Any, Callable, Dict, List, Optional

import requests
import streamlit as st

BOARD_CATEGORIES = [
    ("地段環境", "📍", "生活圈空拍、捷運交通、學區公園與重大建設"),
    ("卡司團隊", "🏛️", "建設品牌、建築設計、景觀公設與營造結構團隊"),
    ("平面圖", "📐", "基地配置、標準層與各房型家配圖說"),
    ("建材配備", "✨", "廚具衛浴品牌、結構工法、隔音制震與智慧配備"),
]


def _safe_slug(text: str) -> str:
    s = re.sub(r"[^\w\-]", "_", str(text or "").strip())
    if not s.strip("_"):
        s = f"case_{abs(hash(text)) % 10**8}"
    return s[:64]


def fetch_sales_boards(
    supabase_rest_url: str,
    headers: Dict[str, str],
    case_key: str,
) -> List[Dict[str, Any]]:
    if not supabase_rest_url or not case_key:
        return []
    try:
        r = requests.get(
            f"{supabase_rest_url}/sales_boards",
            params={
                "select": "*",
                "case_key": f"eq.{case_key}",
                "order": "category.asc,sort_order.asc,created_at.asc",
            },
            headers=headers,
            timeout=12,
        )
        if r.status_code == 200:
            return r.json() or []
    except Exception:
        pass
    return []


def insert_sales_board_item(
    supabase_rest_url: str,
    write_headers: Dict[str, str],
    row: Dict[str, Any],
) -> tuple[bool, str]:
    if not supabase_rest_url:
        return False, "尚未設定 Supabase 連線"
    try:
        h = dict(write_headers)
        h["Prefer"] = "return=representation"
        r = requests.post(
            f"{supabase_rest_url}/sales_boards",
            headers=h,
            json=row,
            timeout=15,
        )
        if r.status_code in (200, 201):
            return True, "已寫入雲端電子表板"
        return False, f"HTTP {r.status_code}: {r.text[:160]}"
    except Exception as exc:
        return False, str(exc)


def delete_sales_board_item(
    supabase_rest_url: str,
    write_headers: Dict[str, str],
    item_id: str,
) -> bool:
    if not supabase_rest_url or not item_id:
        return False
    try:
        r = requests.delete(
            f"{supabase_rest_url}/sales_boards",
            params={"id": f"eq.{item_id}"},
            headers=write_headers,
            timeout=12,
        )
        return r.status_code in (200, 204)
    except Exception:
        return False


def update_sales_board_item(
    supabase_rest_url: str,
    write_headers: Dict[str, str],
    item_id: str,
    patch: Dict[str, Any],
) -> bool:
    if not supabase_rest_url or not item_id:
        return False
    try:
        r = requests.patch(
            f"{supabase_rest_url}/sales_boards",
            params={"id": f"eq.{item_id}"},
            headers=write_headers,
            json=patch,
            timeout=12,
        )
        return r.status_code in (200, 204)
    except Exception:
        return False


def _upload_board_bytes(
    project_url: str,
    bucket: str,
    write_headers: Dict[str, str],
    case_key: str,
    category: str,
    raw_bytes: bytes,
    ext: str,
    mime: str,
) -> Optional[str]:
    if not project_url or not raw_bytes:
        return None
    slug_case = _safe_slug(case_key)
    cat_idx = {c[0]: f"c{i+1}" for i, c in enumerate(BOARD_CATEGORIES)}.get(category, "c0")
    fname = f"{int(time.time() * 1000)}_{abs(hash(raw_bytes[:64])) % 10000}{ext}"
    obj_path = f"sales_boards/{slug_case}/{cat_idx}/{fname}"
    upload_url = f"{project_url}/storage/v1/object/{bucket}/{obj_path}"
    h = dict(write_headers)
    h["Content-Type"] = mime
    h["x-upsert"] = "true"
    try:
        r = requests.post(upload_url, headers=h, data=raw_bytes, timeout=30)
        if r.status_code in (200, 201):
            return f"{project_url}/storage/v1/object/public/{bucket}/{obj_path}"
    except Exception:
        pass
    return None


def _convert_pdf_to_png_pages(pdf_bytes: bytes, max_pages: int = 20) -> List[bytes]:
    """若系統有 pdftoppm，自動將 PDF 每一頁轉成高解析 PNG 方便現場直接翻頁簡報。"""
    pages: List[bytes] = []
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = os.path.join(tmpdir, "input.pdf")
            out_prefix = os.path.join(tmpdir, "page")
            with open(pdf_path, "wb") as f:
                f.write(pdf_bytes)
            subprocess.run(
                ["pdftoppm", "-png", "-r", "150", "-f", "1", "-l", str(max_pages), pdf_path, out_prefix],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=60,
            )
            pngs = sorted(
                [os.path.join(tmpdir, fn) for fn in os.listdir(tmpdir) if fn.endswith(".png")]
            )
            for p in pngs:
                with open(p, "rb") as f:
                    pages.append(f.read())
    except Exception:
        return []
    return pages


def render_sales_board_tab(
    *,
    is_area_view: bool,
    case_key: str,
    display_name: str,
    district: str,
    supabase_rest_url: str,
    supabase_project_url: str,
    supabase_bucket: str,
    read_headers: Dict[str, str],
    write_headers: Dict[str, str],
    theme: Dict[str, Any],
    viewer_url: str = "",
    fallback_persp_url: str = "",
    fallback_floorplan_url: str = "",
):
    """在 Streamlit 主分頁渲染完整「銷售電子表板」系統。"""
    accent = theme.get("accent", "#B89758")
    spec_title = theme.get("spec_title", "#1E3A5F")
    border = theme.get("border", "#E2E8F0")

    if is_area_view:
        st.markdown(
            f"""
            <div style="background:linear-gradient(135deg,#0F172A 0%,#1E3A5F 100%);
                        color:#F8FAFC;border-radius:14px;padding:22px 26px;margin-bottom:14px;
                        border-bottom:3px solid {accent};">
              <div style="font-size:0.75rem;letter-spacing:0.18em;color:{accent};font-weight:700;">
                DIGITAL SALES PRESENTATION BOARD
              </div>
              <div style="font-size:1.38rem;font-weight:800;margin-top:4px;">
                銷售電子表板｜地段環境・卡司團隊・平面圖・建材配備
              </div>
              <div style="font-size:0.9rem;color:#CBD5E1;margin-top:6px;">
                請先從上方下拉選單（或戰情總覽排行）點選一個建案，即可進入該案的「現場簡報播放模式」或批次上傳表板檔案（圖片 / PDF 自動轉簡報頁）。
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        cols = st.columns(4)
        for col, (cat, icon, desc) in zip(cols, BOARD_CATEGORIES):
            with col:
                st.markdown(
                    f"""
                    <div style="background:#FFFFFF;border:1px solid {border};border-top:3px solid {accent};
                                border-radius:12px;padding:16px 18px;min-height:132px;">
                      <div style="font-size:1.35rem;margin-bottom:6px;">{icon}</div>
                      <div style="font-size:1.02rem;font-weight:800;color:{spec_title};">{cat}</div>
                      <div style="font-size:0.82rem;color:#64748B;margin-top:4px;line-height:1.5;">{desc}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        return

    # 讀取此建案雲端電子表板素材
    items = fetch_sales_boards(supabase_rest_url, read_headers, case_key)
    by_cat: Dict[str, List[Dict[str, Any]]] = {c[0]: [] for c in BOARD_CATEGORIES}
    for it in items:
        cat = it.get("category")
        if cat in by_cat:
            by_cat[cat].append(it)

    # 頂部橫幅＋模式切換
    hdr_l, hdr_r = st.columns([2.6, 1.4])
    with hdr_l:
        st.markdown(
            f"""
            <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:4px 0 8px 0;">
              <span style="font-size:1.35rem;font-weight:800;color:{spec_title};">🖼️ {html.escape(display_name)}｜銷售電子表板</span>
              <span style="background:#F1F5F9;color:#334155;border:1px solid {border};border-radius:999px;
                           padding:3px 11px;font-size:0.8rem;font-weight:700;">{html.escape(district)} · 已建置 {len(items)} 頁</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with hdr_r:
        mode = st.radio(
            "電子表板模式",
            ["🎬 客戶簡報播放", "📥 匯入與管理素材"],
            horizontal=True,
            label_visibility="collapsed",
            key=f"sb_mode_{case_key}",
        )

    # 四大主題分類導覽列
    cat_labels = [f"{icon} {name}（{len(by_cat[name])}）" for name, icon, _ in BOARD_CATEGORIES]
    sel_cat_label = st.radio(
        "表板章節",
        cat_labels,
        horizontal=True,
        label_visibility="collapsed",
        key=f"sb_cat_{case_key}",
    )
    sel_idx = cat_labels.index(sel_cat_label)
    active_cat, active_icon, active_desc = BOARD_CATEGORIES[sel_idx]
    cat_items = by_cat[active_cat]

    # 若平面圖尚無表板但個案已上傳平面圖／外觀圖，自動帶入快速預覽提醒
    if mode == "🎬 客戶簡報播放":
        if not cat_items:
            with st.container(border=True):
                st.markdown(f"#### {active_icon} {active_cat}")
                st.caption(active_desc)
                if active_cat == "平面圖" and fallback_floorplan_url:
                    st.info("此章節尚未新增專屬表板，先為您帶出已上傳之建案標準層平面圖：")
                    st.image(fallback_floorplan_url, use_container_width=True)
                elif active_cat == "地段環境" and fallback_persp_url:
                    st.info("此章節尚未新增專屬表板，先為您帶出建案外觀透視圖：")
                    st.image(fallback_persp_url, use_container_width=True)
                else:
                    st.info(
                        f"「{active_cat}」目前尚未匯入表板素材。之後您直接將圖片或 PDF 簡報交給我，"
                        "或切到右上方「📥 匯入與管理素材」上傳，就能直接在這邊帶客翻頁介紹！"
                    )
            return

        # 頁碼狀態
        slide_key = f"sb_slide_{case_key}_{active_cat}"
        cur_i = int(st.session_state.get(slide_key, 0))
        if cur_i >= len(cat_items) or cur_i < 0:
            cur_i = 0
        cur_item = cat_items[cur_i]

        # 導覽控制列
        nav1, nav2, nav3, nav4 = st.columns([0.8, 3.0, 0.8, 1.2])
        with nav1:
            if st.button("◀ 上一頁", key=f"prev_{slide_key}", use_container_width=True, disabled=(cur_i == 0)):
                st.session_state[slide_key] = max(0, cur_i - 1)
                st.rerun()
        with nav2:
            st.markdown(
                f"<div style='text-align:center;padding-top:6px;font-weight:800;color:{spec_title};'>"
                f"{active_icon} {active_cat} — 第 {cur_i + 1} / {len(cat_items)} 頁：{html.escape(cur_item.get('title') or '')}"
                f"</div>",
                unsafe_allow_html=True,
            )
        with nav3:
            if st.button("下一頁 ▶", key=f"next_{slide_key}", use_container_width=True, disabled=(cur_i >= len(cat_items) - 1)):
                st.session_state[slide_key] = min(len(cat_items) - 1, cur_i + 1)
                st.rerun()
        with nav4:
            if viewer_url:
                st.link_button("🏠 切至 3D 賞屋", viewer_url, use_container_width=True)

        # 主展示舞台：左大圖、右銷售講稿卡片
        has_notes = bool((cur_item.get("subtitle") or "").strip() or (cur_item.get("description") or "").strip())
        if has_notes:
            stage_l, stage_r = st.columns([2.4, 1.0], gap="medium")
        else:
            stage_l, stage_r = st.columns([1.0, 0.001])

        with stage_l:
            with st.container(border=True):
                m_url = cur_item.get("media_url") or ""
                if m_url:
                    if str(cur_item.get("media_type")) == "pdf" or m_url.lower().split("?")[0].endswith(".pdf"):
                        st.markdown(
                            f'<iframe src="{html.escape(m_url)}" width="100%" height="580" style="border:none;border-radius:8px;"></iframe>',
                            unsafe_allow_html=True,
                        )
                    else:
                        st.image(m_url, use_container_width=True)
                else:
                    st.caption("（此頁為純文字重點卡）")

        if has_notes:
            with stage_r:
                bullets = [
                    ln.strip()
                    for ln in str(cur_item.get("description") or "").splitlines()
                    if ln.strip()
                ]
                bullet_html = (
                    "<ul style='margin:10px 0 0 18px;padding:0;line-height:1.8;font-size:0.92rem;color:#1E293B;'>"
                    + "".join(f"<li>{html.escape(b)}</li>" for b in bullets)
                    + "</ul>"
                    if bullets
                    else ""
                )
                sub_html = (
                    f"<div style='font-size:0.86rem;color:{accent};font-weight:700;margin-top:4px;'>"
                    f"{html.escape(cur_item.get('subtitle') or '')}</div>"
                    if cur_item.get("subtitle")
                    else ""
                )
                st.markdown(
                    f"""
                    <div style="background:#FFFFFF;border:1px solid {border};border-top:4px solid {accent};
                                border-radius:12px;padding:20px 22px;box-shadow:0 4px 16px rgba(15,23,42,0.05);">
                      <div style="font-size:0.72rem;letter-spacing:0.14em;color:#64748B;font-weight:700;">
                        SALES TALKING POINTS
                      </div>
                      <div style="font-size:1.18rem;font-weight:800;color:{spec_title};margin-top:4px;">
                        {html.escape(cur_item.get('title') or '')}
                      </div>
                      {sub_html}
                      {bullet_html}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        # 下方頁碼快速跳轉條
        if len(cat_items) > 1:
            st.caption("快速跳頁：")
            qcols = st.columns(min(len(cat_items), 6))
            for idx_it, it in enumerate(cat_items):
                c_btn = qcols[idx_it % len(qcols)]
                label_short = f"{idx_it + 1}. {(it.get('title') or '表板')[:8]}"
                btn_type = "primary" if idx_it == cur_i else "secondary"
                if c_btn.button(label_short, key=f"jmp_{slide_key}_{idx_it}", type=btn_type, use_container_width=True):
                    st.session_state[slide_key] = idx_it
                    st.rerun()

    else:
        # === 素材匯入與管理模式 ===
        with st.container(border=True):
            st.markdown(f"#### 📥 新增「{active_icon} {active_cat}」表板素材（同步至 Supabase）")
            st.caption("支援一次多選圖片（PNG / JPG / WEBP）或直接上傳整份 PDF 簡報（將自動拆頁轉成高解析圖頁）。")

            with st.form(key=f"form_sb_upload_{case_key}_{active_cat}"):
                f_title = st.text_input("標題（若一次上傳多檔將自動加頁碼）", placeholder=f"例如：{active_cat}介紹")
                f_sub = st.text_input("副標題 / 亮點標籤（選填）", placeholder="例如：步行 3 分鐘達捷運站・明星雙語學區")
                f_desc = st.text_area("現場銷售講稿重點（一行一點，選填）", height=90, placeholder="例如：\n鄰近環狀線與綠線交會\n全棟 SRC 制震搭配中空樓板")
                f_order = st.number_input("排序編號（越小越前面）", min_value=0, max_value=999, value=len(cat_items) * 10)
                f_files = st.file_uploader(
                    "選擇表板圖片或 PDF（可多選）",
                    type=["png", "jpg", "jpeg", "webp", "pdf"],
                    accept_multiple_files=True,
                )
                submitted = st.form_submit_button("☁️ 上傳並同步至 Supabase 電子表板", type="primary", use_container_width=True)

            if submitted:
                if not f_files and not f_title.strip():
                    st.warning("請至少選擇檔案或填寫標題。")
                else:
                    added = 0
                    errs = []
                    base_title = f_title.strip() or active_cat
                    if not f_files:
                        ok, msg = insert_sales_board_item(
                            supabase_rest_url,
                            write_headers,
                            {
                                "case_key": case_key,
                                "category": active_cat,
                                "title": base_title,
                                "subtitle": f_sub.strip(),
                                "description": f_desc.strip(),
                                "media_url": "",
                                "media_type": "text",
                                "sort_order": int(f_order),
                            },
                        )
                        if ok:
                            added += 1
                        else:
                            errs.append(msg)
                    else:
                        seq = 0
                        with st.spinner("正在上傳素材至 Supabase Storage 並寫入資料庫..."):
                            for uf in f_files:
                                ext = os.path.splitext(uf.name)[1].lower() or ".png"
                                raw = uf.getvalue()
                                if ext == ".pdf":
                                    png_pages = _convert_pdf_to_png_pages(raw)
                                    if png_pages:
                                        for pi, p_bytes in enumerate(png_pages, start=1):
                                            url = _upload_board_bytes(
                                                supabase_project_url, supabase_bucket, write_headers,
                                                case_key, active_cat, p_bytes, ".png", "image/png",
                                            )
                                            if not url:
                                                errs.append(f"{uf.name} 第 {pi} 頁上傳失敗")
                                                continue
                                            seq += 1
                                            ok, msg = insert_sales_board_item(
                                                supabase_rest_url, write_headers,
                                                {
                                                    "case_key": case_key,
                                                    "category": active_cat,
                                                    "title": f"{base_title} P.{pi}",
                                                    "subtitle": f_sub.strip(),
                                                    "description": f_desc.strip() if pi == 1 else "",
                                                    "media_url": url,
                                                    "media_type": "image",
                                                    "sort_order": int(f_order) + seq,
                                                },
                                            )
                                            if ok:
                                                added += 1
                                            else:
                                                errs.append(msg)
                                    else:
                                        # 無法轉圖時直接存 PDF 原檔
                                        url = _upload_board_bytes(
                                            supabase_project_url, supabase_bucket, write_headers,
                                            case_key, active_cat, raw, ".pdf", "application/pdf",
                                        )
                                        if url:
                                            seq += 1
                                            ok, msg = insert_sales_board_item(
                                                supabase_rest_url, write_headers,
                                                {
                                                    "case_key": case_key,
                                                    "category": active_cat,
                                                    "title": base_title if len(f_files) == 1 else f"{base_title} ({seq})",
                                                    "subtitle": f_sub.strip(),
                                                    "description": f_desc.strip(),
                                                    "media_url": url,
                                                    "media_type": "pdf",
                                                    "sort_order": int(f_order) + seq,
                                                },
                                            )
                                            if ok:
                                                added += 1
                                            else:
                                                errs.append(msg)
                                else:
                                    mime = uf.type or "image/png"
                                    url = _upload_board_bytes(
                                        supabase_project_url, supabase_bucket, write_headers,
                                        case_key, active_cat, raw, ext, mime,
                                    )
                                    if not url:
                                        errs.append(f"{uf.name} 上傳 Storage 失敗")
                                        continue
                                    seq += 1
                                    page_title = base_title if len(f_files) == 1 else f"{base_title} ({seq})"
                                    ok, msg = insert_sales_board_item(
                                        supabase_rest_url, write_headers,
                                        {
                                            "case_key": case_key,
                                            "category": active_cat,
                                            "title": page_title,
                                            "subtitle": f_sub.strip(),
                                            "description": f_desc.strip() if seq == 1 else "",
                                            "media_url": url,
                                            "media_type": "image",
                                            "sort_order": int(f_order) + seq,
                                        },
                                    )
                                    if ok:
                                        added += 1
                                    else:
                                        errs.append(msg)
                    if added:
                        st.success(f"已成功新增並同步 {added} 頁至「{active_cat}」！")
                    for e in errs[:5]:
                        st.error(e)
                    if added:
                        st.rerun()

        # 已建立清單管理（預覽／刪除）
        if cat_items:
            st.markdown(f"#### 已建立之「{active_cat}」頁面（共 {len(cat_items)} 頁）")
            for idx_it, it in enumerate(cat_items):
                with st.container(border=True):
                    c1, c2, c3 = st.columns([1.0, 2.6, 0.7])
                    with c1:
                        if it.get("media_url") and it.get("media_type") != "pdf":
                            st.image(it["media_url"], use_container_width=True)
                        else:
                            st.caption(f"類型：{it.get('media_type', 'text')}")
                    with c2:
                        st.markdown(f"**#{idx_it + 1}｜{it.get('title', '')}**（排序：`{it.get('sort_order', 0)}`）")
                        if it.get("subtitle"):
                            st.caption(it["subtitle"])
                        if it.get("description"):
                            st.text(it["description"][:160])
                    with c3:
                        if st.button("🗑️ 刪除", key=f"del_sb_{it['id']}", use_container_width=True):
                            if delete_sales_board_item(supabase_rest_url, write_headers, it["id"]):
                                st.success("已刪除")
                                st.rerun()
                            else:
                                st.error("刪除失敗")
