"""MapLibre GL JS 2D → 3D 互動建築地圖元件（零 API Key、WebGL 原生擠出 3D 大樓）。

特性：
- 預設 2D 總覽視角（pitch = 0），一眼看清全雙北建案分佈與單價分色。
- 滾輪放大超過 Zoom 13.8、點擊任一建案卡片／量體，或點右上角「3D 視角」按鈕，
  地圖會流暢傾斜成 3D 視角（pitch = 58°），所有建案依基本資料真實樓高（樓層 × 3.4m）
  與地籍外框／基地量體立體呈現。
- 點選任何一棟 3D 建築可看均價、樓高、筆數、定位來源，並附「🏠 進入 3D 逐戶賞屋」按鈕。
"""

from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional


def _make_building_polygon(
    lat: float,
    lon: float,
    bbox: Optional[List[float]] = None,
    units_count: int = 30,
) -> List[List[float]]:
    """產生建築物基地多邊形（WGS84）；若有 176351 地號 bbox 則優先用真實地籍塊縮小成建築基地。"""
    if isinstance(bbox, (list, tuple)) and len(bbox) == 4:
        try:
            ldx, ldy, rux, ruy = map(float, bbox)
            w = abs(rux - ldx)
            h = abs(ruy - ldy)
            # 合理地籍大小（約 12m ~ 160m）直接做 72% 建蔽率內縮成建築底座
            if 0.00010 <= w <= 0.0018 and 0.00010 <= h <= 0.0018:
                cx, cy = (ldx + rux) / 2.0, (ldy + ruy) / 2.0
                hw = max(w * 0.36, 0.00011)
                hh = max(h * 0.36, 0.00009)
                return [
                    [cx - hw, cy - hh],
                    [cx + hw, cy - hh],
                    [cx + hw, cy + hh],
                    [cx - hw, cy + hh],
                    [cx - hw, cy - hh],
                ]
        except Exception:
            pass

    # 無地籍外框時，依交易規模估算合理底座半徑（約 16m ~ 34m）
    radius_m = min(max(16.0 + math.sqrt(max(units_count, 1)) * 1.4, 16.0), 34.0)
    dlat = radius_m / 111320.0
    dlon = radius_m / (111320.0 * max(math.cos(math.radians(lat)), 0.5))
    return [
        [lon - dlon, lat - dlat * 0.82],
        [lon + dlon, lat - dlat * 0.82],
        [lon + dlon, lat + dlat * 0.82],
        [lon - dlon, lat + dlat * 0.82],
        [lon - dlon, lat - dlat * 0.82],
    ]


def _price_tier_color(avg_unit: float) -> str:
    if avg_unit >= 120:
        return "#B91C1C"  # 頂級豪宅紅
    if avg_unit >= 85:
        return "#D97706"  # 精品琥珀金
    if avg_unit >= 60:
        return "#1D4ED8"  # 主流深藍
    return "#0F766E"      # 親民翡翠綠


def build_maplibre_3d_html(
    cases: List[Dict[str, Any]],
    center: List[float],
    initial_zoom: float = 11.4,
    initial_3d: bool = False,
    height_px: int = 560,
    single_case_mode: bool = False,
) -> str:
    """產出內嵌於 st.components.v1.html 的 MapLibre GL JS 2D↔3D 建築地圖 HTML。

    cases 每一項欄位：
      name, district, lat, lon, bbox, floors, avg_unit, cnt, source, query_text, viewer_url, land_no, doorplate
    """
    poly_features = []
    point_features = []

    for idx, c in enumerate(cases):
        try:
            lat = float(c["lat"])
            lon = float(c["lon"])
        except Exception:
            continue
        floors = max(int(c.get("floors") or 12), 2)
        height_m = round(floors * 3.4, 1)  # 每層約 3.4 公尺
        avg_u = float(c.get("avg_unit") or 0)
        cnt = int(c.get("cnt") or 0)
        color = _price_tier_color(avg_u)
        src = str(c.get("source") or "unknown")
        is_exact = src in ("manual", "nlsc_landno", "nlsc_doorplate", "arcgis", "nominatim", "nlsc_road")

        props = {
            "id": idx,
            "name": str(c.get("name") or ""),
            "district": str(c.get("district") or ""),
            "floors": floors,
            "height_m": height_m,
            "avg_unit": round(avg_u, 1),
            "cnt": cnt,
            "color": color,
            "source": src,
            "is_exact": is_exact,
            "query_text": str(c.get("query_text") or ""),
            "viewer_url": str(c.get("viewer_url") or ""),
            "land_no": str(c.get("land_no") or ""),
            "doorplate": str(c.get("doorplate") or ""),
            "label": f"{c.get('name', '')} {avg_u:.0f}萬 · {floors}F",
        }

        ring = _make_building_polygon(lat, lon, c.get("bbox"), units_count=cnt)
        poly_features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": props,
            }
        )
        point_features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": props,
            }
        )

    poly_geojson = json.dumps({"type": "FeatureCollection", "features": poly_features}, ensure_ascii=False)
    pt_geojson = json.dumps({"type": "FeatureCollection", "features": point_features}, ensure_ascii=False)
    center_lon, center_lat = float(center[1]), float(center[0])
    init_pitch = 56 if initial_3d else 0
    init_bearing = -18 if initial_3d else 0
    auto_3d_zoom = 13.8 if not single_case_mode else 14.5

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<link href="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css" rel="stylesheet" />
<script src="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js"></script>
<style>
  html, body {{ margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden; font-family: 'Noto Sans TC', 'Microsoft JhengHei', sans-serif; background: #F1F5F9; }}
  #map {{ position: fixed; inset: 0; width: 100vw; height: 100vh; border-radius: 12px; }}
  .hud-top-left {{
    position: absolute; top: 12px; left: 12px; z-index: 10;
    display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  }}
  .hud-pill {{
    background: rgba(15, 23, 42, 0.88); color: #F8FAFC; backdrop-filter: blur(8px);
    padding: 6px 12px; border-radius: 999px; font-size: 12px; font-weight: 700;
    border: 1px solid rgba(184, 151, 88, 0.55); box-shadow: 0 4px 14px rgba(15,23,42,0.18);
    display: inline-flex; align-items: center; gap: 6px;
  }}
  .hud-dot {{ width: 8px; height: 8px; border-radius: 50%; background: #B89758; }}
  .hud-controls {{
    position: absolute; top: 12px; right: 52px; z-index: 10;
    display: flex; gap: 6px;
  }}
  .btn-mode {{
    border: 1px solid #CBD5E1; background: rgba(255,255,255,0.95); color: #0F172A;
    padding: 6px 13px; border-radius: 8px; font-size: 12px; font-weight: 700;
    cursor: pointer; box-shadow: 0 2px 8px rgba(15,23,42,0.12); transition: all .18s ease;
  }}
  .btn-mode:hover {{ border-color: #B89758; color: #1E3A5F; }}
  .btn-mode.active {{
    background: #1E3A5F; color: #FFFFFF; border-color: #1E3A5F;
  }}
  .legend-box {{
    position: absolute; bottom: 14px; left: 12px; z-index: 10;
    background: rgba(255,255,255,0.93); backdrop-filter: blur(6px);
    border: 1px solid #E2E8F0; border-radius: 10px; padding: 8px 12px;
    font-size: 11px; color: #334155; box-shadow: 0 4px 14px rgba(15,23,42,0.1);
    display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  }}
  .lg-item {{ display: inline-flex; align-items: center; gap: 4px; font-weight: 600; }}
  .lg-sw {{ width: 10px; height: 10px; border-radius: 3px; display: inline-block; }}
  .maplibregl-popup-content {{
    border-radius: 12px !important; padding: 12px 14px !important;
    box-shadow: 0 10px 28px rgba(15,23,42,0.22) !important;
    border: 1px solid #E2E8F0; min-width: 220px;
  }}
  .pop-title {{ font-size: 14.5px; font-weight: 800; color: #0F172A; margin-bottom: 3px; }}
  .pop-sub {{ font-size: 11.5px; color: #64748B; margin-bottom: 8px; }}
  .pop-grid {{ display: grid; grid-template-columns: repeat(3,1fr); gap: 6px; margin-bottom: 8px; }}
  .pop-kpi {{ background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 7px; padding: 5px 6px; text-align: center; }}
  .pop-kpi-l {{ font-size: 10px; color: #64748B; }}
  .pop-kpi-v {{ font-size: 13px; font-weight: 800; color: #1E3A5F; font-variant-numeric: tabular-nums; }}
  .pop-meta {{ font-size: 10.5px; color: #475569; line-height: 1.45; margin-bottom: 8px; }}
  .pop-btn-row {{ display: flex; gap: 6px; }}
  .pop-btn {{
    flex: 1; text-align: center; text-decoration: none; display: inline-block;
    background: linear-gradient(135deg,#1E3A5F,#0F172A); color: #FFFFFF !important;
    padding: 6px 8px; border-radius: 7px; font-size: 11.5px; font-weight: 700;
    cursor: pointer; border: none;
  }}
  .pop-btn-gold {{
    background: linear-gradient(135deg,#B89758,#9A7B3E);
  }}
</style>
</head>
<body>
<div id="map"></div>

<div class="hud-top-left">
  <span class="hud-pill"><span class="hud-dot"></span><span id="modeBadge">{"3D 建築量體視角" if initial_3d else "2D 雙北總覽｜放大或點案自動變 3D"}</span></span>
</div>

<div class="hud-controls">
  <button id="btn2d" class="btn-mode {'' if initial_3d else 'active'}" onclick="setMode(false)">2D 平面</button>
  <button id="btn3d" class="btn-mode {'active' if initial_3d else ''}" onclick="setMode(true)">3D 大樓</button>
  <button id="btnStyle" class="btn-mode" onclick="cycleBasemap()">底圖：國土測繪</button>
</div>

<div class="legend-box">
  <span class="lg-item"><span class="lg-sw" style="background:#B91C1C;"></span>120萬+</span>
  <span class="lg-item"><span class="lg-sw" style="background:#D97706;"></span>85–120萬</span>
  <span class="lg-item"><span class="lg-sw" style="background:#1D4ED8;"></span>60–85萬</span>
  <span class="lg-item"><span class="lg-sw" style="background:#0F766E;"></span>60萬以下</span>
  <span style="color:#64748B;">｜樓高＝基本資料地上樓層 × 3.4m</span>
</div>

<script>
const POLY_DATA = {poly_geojson};
const PT_DATA = {pt_geojson};
const AUTO_3D_ZOOM = {auto_3d_zoom};
let is3D = {'true' if initial_3d else 'false'};
let manualLocked2D = false;
let basemapIdx = 0;
const BASEMAPS = [
  {{ id: 'nlsc-layer', label: '底圖：國土測繪' }},
  {{ id: 'gray-layer', label: '底圖：極簡灰白' }},
  {{ id: 'sat-layer',  label: '底圖：衛星航照' }}
];

const mapStyle = {{
  version: 8,
  sources: {{
    nlsc: {{
      type: 'raster',
      tiles: ['https://wmts.nlsc.gov.tw/wmts/EMAP/default/GoogleMapsCompatible/{{z}}/{{y}}/{{x}}'],
      tileSize: 256,
      attribution: '內政部國土測繪中心'
    }},
    gray: {{
      type: 'raster',
      tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{{z}}/{{y}}/{{x}}'],
      tileSize: 256,
      attribution: 'Esri Light Gray'
    }},
    sat: {{
      type: 'raster',
      tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}'],
      tileSize: 256,
      attribution: 'Esri World Imagery'
    }}
  }},
  layers: [
    {{ id: 'nlsc-layer', type: 'raster', source: 'nlsc', layout: {{ visibility: 'visible' }} }},
    {{ id: 'gray-layer', type: 'raster', source: 'gray', layout: {{ visibility: 'none' }} }},
    {{ id: 'sat-layer',  type: 'raster', source: 'sat',  layout: {{ visibility: 'none' }} }}
  ]
}};

const map = new maplibregl.Map({{
  container: 'map',
  style: mapStyle,
  center: [{center_lon}, {center_lat}],
  zoom: {initial_zoom},
  pitch: {init_pitch},
  bearing: {init_bearing},
  antialias: true,
  maxPitch: 75
}});

map.addControl(new maplibregl.NavigationControl({{ visualizePitch: true }}), 'top-right');

function updateBadge() {{
  document.getElementById('btn2d').classList.toggle('active', !is3D);
  document.getElementById('btn3d').classList.toggle('active', is3D);
  document.getElementById('modeBadge').textContent = is3D
    ? '3D 建築量體視角（樓高自動依基本資料匯入）'
    : '2D 總覽視角｜放大或點選建案自動切 3D';
}}

function setMode(want3D, targetCenter) {{
  is3D = want3D;
  manualLocked2D = !want3D;
  const opts = {{
    pitch: want3D ? 58 : 0,
    bearing: want3D ? -18 : 0,
    duration: 750
  }};
  if (targetCenter) {{
    opts.center = targetCenter;
    opts.zoom = Math.max(map.getZoom(), 15.8);
  }} else if (want3D && map.getZoom() < 13.5) {{
    opts.zoom = 14.2;
  }}
  map.easeTo(opts);
  updateBadge();
}}

function cycleBasemap() {{
  basemapIdx = (basemapIdx + 1) % BASEMAPS.length;
  BASEMAPS.forEach((bm, idx) => {{
    map.setLayoutProperty(bm.id, 'visibility', idx === basemapIdx ? 'visible' : 'none');
  }});
  document.getElementById('btnStyle').textContent = BASEMAPS[basemapIdx].label;
}}

function sourceLabel(src) {{
  const m = {{
    manual: '手動鎖定座標',
    nlsc_landno: '176351 地號（國土測繪精準）',
    nlsc_doorplate: '實登門牌（國土測繪精準）',
    arcgis: 'ArcGIS 門牌精準定位',
    nominatim: 'OSM 門牌定位',
    nlsc_road: '國土測繪路名定位',
    dist_fallback: '行政區中心（待補精準座標）'
  }};
  return m[src] || src;
}}

function openCasePopup(props, lngLat) {{
  const viewerBtn = props.viewer_url
    ? `<a class="pop-btn pop-btn-gold" href="${{props.viewer_url}}" target="_blank" rel="noopener">🏠 3D 自主賞屋</a>`
    : '';
  const flyBtn = `<button class="pop-btn" onclick="flyTo3D(${{lngLat[0]}}, ${{lngLat[1]}})">🔍 3D 近看大樓</button>`;
  const locInfo = props.land_no ? `地號：${{props.land_no}}` : (props.doorplate ? `門牌：${{props.doorplate}}` : '');
  const html = `
    <div class="pop-title">${{props.name}}</div>
    <div class="pop-sub">${{props.district}}</div>
    <div class="pop-grid">
      <div class="pop-kpi"><div class="pop-kpi-l">成交均價</div><div class="pop-kpi-v">${{props.avg_unit}}萬</div></div>
      <div class="pop-kpi"><div class="pop-kpi-l">建築樓高</div><div class="pop-kpi-v">${{props.floors}}F</div></div>
      <div class="pop-kpi"><div class="pop-kpi-l">實登筆數</div><div class="pop-kpi-v">${{props.cnt}}筆</div></div>
    </div>
    <div class="pop-meta">定位：${{sourceLabel(props.source)}}<br/>${{locInfo}}</div>
    <div class="pop-btn-row">${{flyBtn}}${{viewerBtn}}</div>
  `;
  new maplibregl.Popup({{ offset: 16, maxWidth: '300px' }})
    .setLngLat(lngLat)
    .setHTML(html)
    .addTo(map);
}}

window.flyTo3D = function(lon, lat) {{
  manualLocked2D = false;
  is3D = true;
  map.flyTo({{ center: [lon, lat], zoom: 16.4, pitch: 62, bearing: -22, duration: 900 }});
  updateBadge();
}};

map.on('load', () => {{
  map.addSource('cases-poly', {{ type: 'geojson', data: POLY_DATA }});
  map.addSource('cases-pt', {{ type: 'geojson', data: PT_DATA }});

  // 2D 基地填色與邊框
  map.addLayer({{
    id: 'cases-footprint',
    type: 'fill',
    source: 'cases-poly',
    paint: {{
      'fill-color': ['get', 'color'],
      'fill-opacity': 0.25
    }}
  }});

  // 3D 建築量體擠出（樓高直接由基本資料 floors * 3.4m 匯入）
  map.addLayer({{
    id: 'cases-3d',
    type: 'fill-extrusion',
    source: 'cases-poly',
    paint: {{
      'fill-extrusion-color': ['get', 'color'],
      'fill-extrusion-height': ['get', 'height_m'],
      'fill-extrusion-base': 0,
      'fill-extrusion-opacity': 0.88,
      'fill-extrusion-vertical-gradient': true
    }}
  }});

  // 2D 圓點標記（遠景清晰可見）
  map.addLayer({{
    id: 'cases-circle',
    type: 'circle',
    source: 'cases-pt',
    maxzoom: 16.0,
    paint: {{
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 6.5, 13, 9.5, 15.5, 7],
      'circle-color': ['get', 'color'],
      'circle-stroke-width': 2.2,
      'circle-stroke-color': '#FFFFFF',
      'circle-opacity': 0.96
    }}
  }});

  // HTML 中文浮動標籤（前 25 案或單案模式，零字型檔相依、繁體中文最清晰）
  const labelMarkers = [];
  const maxLabels = {'1' if single_case_mode else '25'};
  PT_DATA.features.slice(0, maxLabels).forEach((feat) => {{
    const p = feat.properties;
    const el = document.createElement('div');
    el.style.cssText = 'background:rgba(255,255,255,0.92);color:#0F172A;border:1px solid #CBD5E1;border-left:3px solid ' + p.color + ';border-radius:6px;padding:2px 6px;font-size:11px;font-weight:700;white-space:nowrap;box-shadow:0 2px 6px rgba(15,23,42,0.16);cursor:pointer;pointer-events:auto;';
    el.textContent = p.name + ' ' + p.avg_unit + '萬';
    el.onclick = (ev) => {{
      ev.stopPropagation();
      const pt = feat.geometry.coordinates;
      manualLocked2D = false;
      is3D = true;
      map.flyTo({{ center: pt, zoom: Math.max(map.getZoom(), 15.8), pitch: 58, bearing: -18, duration: 800 }});
      updateBadge();
      openCasePopup(p, pt);
    }};
    const mk = new maplibregl.Marker({{ element: el, anchor: 'bottom', offset: [0, -10] }})
      .setLngLat(feat.geometry.coordinates)
      .addTo(map);
    labelMarkers.push(mk);
  }});
  function syncLabelVis() {{
    const show = {'true' if single_case_mode else 'map.getZoom() >= 12.2'};
    labelMarkers.forEach(mk => {{ mk.getElement().style.display = show ? 'block' : 'none'; }});
  }}
  syncLabelVis();
  map.on('zoom', syncLabelVis);

  // 點選圓點或 3D 大樓：自動飛近切換 3D 並展開資訊卡
  ['cases-circle', 'cases-3d'].forEach(layerId => {{
    map.on('mouseenter', layerId, () => {{ map.getCanvas().style.cursor = 'pointer'; }});
    map.on('mouseleave', layerId, () => {{ map.getCanvas().style.cursor = ''; }});
    map.on('click', layerId, (e) => {{
      if (!e.features || !e.features.length) return;
      const feat = e.features[0];
      const props = feat.properties;
      const pt = PT_DATA.features[props.id]?.geometry?.coordinates || [e.lngLat.lng, e.lngLat.lat];
      manualLocked2D = false;
      is3D = true;
      map.flyTo({{ center: pt, zoom: Math.max(map.getZoom(), 15.8), pitch: 58, bearing: -18, duration: 800 }});
      updateBadge();
      openCasePopup(props, pt);
    }});
  }});

  // 滾輪放大自動切換 3D，縮小回遠景自動回 2D
  map.on('zoomend', () => {{
    const z = map.getZoom();
    if (!manualLocked2D && !is3D && z >= AUTO_3D_ZOOM) {{
      is3D = true;
      map.easeTo({{ pitch: 56, bearing: -16, duration: 600 }});
      updateBadge();
    }} else if (is3D && z < AUTO_3D_ZOOM - 1.2) {{
      is3D = false;
      manualLocked2D = false;
      map.easeTo({{ pitch: 0, bearing: 0, duration: 600 }});
      updateBadge();
    }}
  }});
}});
</script>
</body>
</html>
"""
