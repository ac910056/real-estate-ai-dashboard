"""MapLibre GL JS 精品 2D → 3D 實登行情立體建築地圖元件（對標雙北實登紅綠玻璃大樓風格）。

核心視覺與互動特色：
- 柔和淡藍白灰清透底圖（CARTO Voyager 清透色調），可切換國土測繪／衛星航照。
- 依行政區均價自動分色：高於區均價＝珊瑚紅玻璃大樓（#E76D5E）、低於區均價＝翡翠綠玻璃大樓（#4BB787）、
  無近期實登＝冷銀灰大樓（#8397A8），並使用 Canvas 動態繪製半透明建築玻璃窗格立面貼圖（fill-extrusion-pattern）。
- 樓高依各案真實地上樓層 × 3.5m 擠出，搭配頂部紅／綠／灰圓角行情氣泡標籤與左下漸層色條圖例。
- 內建雙北 8 條捷運彩色軌跡線（板南藍、新蘆橘、淡信紅、松新綠、文湖棕、環狀黃、機捷紫）與 8 大熱門重劃區多邊形及區均價浮標。
- 點選任何一棟 3D 大樓可看實登均價、與區均價價差、樓高、筆數、地號／定位來源，並一鍵進入「🏠 3D 自主賞屋」。
"""

from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional

# 雙北捷運 8 條主線關鍵節點（[lon, lat]）與標準路線色
_MRT_LINES_DEF = [
    ("BL", "板南線", "#0070BD", [
        [121.4195, 24.9601], [121.4361, 24.9668], [121.4443, 24.9731], [121.4488, 24.9853],
        [121.4525, 24.9981], [121.4594, 25.0085], [121.4637, 25.0143], [121.4684, 25.0237],
        [121.4724, 25.0301], [121.5000, 25.0353], [121.5083, 25.0421], [121.5175, 25.0463],
        [121.5329, 25.0424], [121.5438, 25.0416], [121.5652, 25.0412], [121.5825, 25.0444],
        [121.6067, 25.0521], [121.6175, 25.0553],
    ]),
    ("O-main", "中和新蘆線", "#F89021", [
        [121.5092, 24.9901], [121.5051, 24.9939], [121.5112, 25.0028], [121.5155, 25.0138],
        [121.5229, 25.0264], [121.5287, 25.0338], [121.5329, 25.0424], [121.5331, 25.0520],
        [121.5332, 25.0597], [121.5193, 25.0629], [121.5129, 25.0633], [121.5003, 25.0630],
        [121.4922, 25.0602], [121.4836, 25.0558], [121.4720, 25.0465], [121.4617, 25.0397],
        [121.4525, 25.0361], [121.4355, 25.0327], [121.4227, 25.0289], [121.4119, 25.0219],
    ]),
    ("O-lz", "中和新蘆線(蘆洲)", "#F89021", [
        [121.5129, 25.0633], [121.4968, 25.0704], [121.4864, 25.0769],
        [121.4797, 25.0808], [121.4734, 25.0853], [121.4645, 25.0915],
    ]),
    ("R", "淡水信義線", "#E3002C", [
        [121.5696, 25.0328], [121.5637, 25.0330], [121.5436, 25.0330], [121.5183, 25.0327],
        [121.5175, 25.0463], [121.5204, 25.0527], [121.5193, 25.0629], [121.5201, 25.0713],
        [121.5251, 25.0849], [121.5262, 25.0935], [121.5225, 25.1031], [121.5156, 25.1145],
        [121.4986, 25.1318], [121.4671, 25.1256], [121.4589, 25.1541], [121.4456, 25.1678],
    ]),
    ("G", "松山新店線", "#008659", [
        [121.5376, 24.9579], [121.5413, 24.9673], [121.5430, 24.9752], [121.5413, 24.9829],
        [121.5410, 24.9932], [121.5342, 25.0149], [121.5229, 25.0264], [121.5183, 25.0327],
        [121.5083, 25.0421], [121.5103, 25.0496], [121.5204, 25.0527], [121.5331, 25.0520],
        [121.5440, 25.0523], [121.5642, 25.0517], [121.5777, 25.0501],
    ]),
    ("BR", "文湖線", "#C48C31", [
        [121.5793, 24.9982], [121.5581, 24.9994], [121.5571, 25.0055], [121.5531, 25.0238],
        [121.5436, 25.0330], [121.5438, 25.0416], [121.5440, 25.0523], [121.5442, 25.0609],
        [121.5469, 25.0795], [121.5556, 25.0848], [121.5751, 25.0800], [121.5944, 25.0837],
        [121.6072, 25.0727], [121.6175, 25.0553],
    ]),
    ("Y", "環狀線", "#EAB308", [
        [121.5413, 24.9829], [121.5284, 24.9830], [121.5162, 24.9919], [121.5051, 24.9939],
        [121.4959, 25.0022], [121.4841, 25.0083], [121.4723, 25.0144], [121.4637, 25.0143],
        [121.4669, 25.0261], [121.4617, 25.0397], [121.4601, 25.0497], [121.4599, 25.0616],
    ]),
    ("A", "機場捷運", "#8246AF", [
        [121.5138, 25.0486], [121.4842, 25.0558], [121.4599, 25.0616], [121.4458, 25.0593],
        [121.4398, 25.0531], [121.4227, 25.0332], [121.3853, 25.0411], [121.3704, 25.0605],
        [121.3616, 25.0658],
    ]),
]

_REDEV_ZONES = [
    ("三重二重疏洪道", "新北市三重區", [121.4745, 25.0545], [[121.4665, 25.0485], [121.4820, 25.0485], [121.4828, 25.0608], [121.4670, 25.0605], [121.4665, 25.0485]]),
    ("新莊副都心・頭前", "新北市新莊區", [121.4515, 25.0558], [[121.4405, 25.0490], [121.4628, 25.0490], [121.4628, 25.0630], [121.4405, 25.0630], [121.4405, 25.0490]]),
    ("泰山塭仔圳重劃區", "新北市泰山區", [121.4340, 25.0480], [[121.4235, 25.0370], [121.4435, 25.0370], [121.4435, 25.0585], [121.4235, 25.0585], [121.4235, 25.0370]]),
    ("板橋江翠北側", "新北市板橋區", [121.4645, 25.0345], [[121.4520, 25.0285], [121.4785, 25.0295], [121.4780, 25.0398], [121.4515, 25.0385], [121.4520, 25.0285]]),
    ("新店央北重劃區", "新北市新店區", [121.5295, 24.9785], [[121.5235, 24.9735], [121.5360, 24.9735], [121.5360, 24.9838], [121.5235, 24.9838], [121.5235, 24.9735]]),
    ("土城暫緩重劃區", "新北市土城區", [121.4465, 24.9800], [[121.4385, 24.9735], [121.4545, 24.9735], [121.4545, 24.9870], [121.4385, 24.9870], [121.4385, 24.9735]]),
    ("北士科重劃區", "台北市北投區", [121.5110, 25.1055], [[121.5030, 25.0985], [121.5195, 25.0985], [121.5195, 25.1125], [121.5030, 25.1125], [121.5030, 25.0985]]),
    ("林口新市鎮", "新北市林口區", [121.3720, 25.0740], [[121.3560, 25.0640], [121.3890, 25.0640], [121.3890, 25.0840], [121.3560, 25.0840], [121.3560, 25.0640]]),
]


def _make_building_polygon(
    lat: float,
    lon: float,
    bbox: Optional[List[float]] = None,
    units_count: int = 30,
) -> List[List[float]]:
    if isinstance(bbox, (list, tuple)) and len(bbox) == 4:
        try:
            ldx, ldy, rux, ruy = map(float, bbox)
            w = abs(rux - ldx)
            h = abs(ruy - ldy)
            if 0.00010 <= w <= 0.0018 and 0.00010 <= h <= 0.0018:
                cx, cy = (ldx + rux) / 2.0, (ldy + ruy) / 2.0
                hw = max(w * 0.34, 0.00012)
                hh = max(h * 0.34, 0.00010)
                return [
                    [cx - hw, cy - hh],
                    [cx + hw, cy - hh],
                    [cx + hw, cy + hh],
                    [cx - hw, cy + hh],
                    [cx - hw, cy - hh],
                ]
        except Exception:
            pass

    radius_m = min(max(17.0 + math.sqrt(max(units_count, 1)) * 1.2, 17.0), 32.0)
    dlat = radius_m / 111320.0
    dlon = radius_m / (111320.0 * max(math.cos(math.radians(lat)), 0.5))
    return [
        [lon - dlon, lat - dlat * 0.84],
        [lon + dlon, lat - dlat * 0.84],
        [lon + dlon, lat + dlat * 0.84],
        [lon - dlon, lat + dlat * 0.84],
        [lon - dlon, lat - dlat * 0.84],
    ]


def build_maplibre_3d_html(
    cases: List[Dict[str, Any]],
    center: List[float],
    initial_zoom: float = 11.8,
    initial_3d: bool = False,
    height_px: int = 560,
    single_case_mode: bool = False,
) -> str:
    """產出對標精品 3D 紅綠玻璃實登行情地圖的 MapLibre GL JS HTML。"""
    # 先依行政區計算區均價（讓每案精準對照「高於區均價=紅 / 低於區均價=綠 / 無實登=灰」）
    dist_sums: Dict[str, List[float]] = {}
    all_prices: List[float] = []
    for c in cases:
        u = float(c.get("avg_unit") or 0)
        d = str(c.get("district") or "").replace("臺", "台").strip()
        if u > 15:
            all_prices.append(u)
            if d:
                dist_sums.setdefault(d, []).append(u)

    global_avg = (sum(all_prices) / len(all_prices)) if all_prices else 75.0
    dist_avg_map = {d: round(sum(v) / len(v), 1) for d, v in dist_sums.items() if v}

    poly_features = []
    point_features = []

    for idx, c in enumerate(cases):
        try:
            lat = float(c["lat"])
            lon = float(c["lon"])
        except Exception:
            continue
        floors = max(int(c.get("floors") or 14), 2)
        height_m = round(floors * 3.5, 1)
        avg_u = float(c.get("avg_unit") or 0)
        cnt = int(c.get("cnt") or 0)
        dist = str(c.get("district") or "").replace("臺", "台").strip()
        d_avg = dist_avg_map.get(dist, round(global_avg, 1))

        if avg_u <= 10 or cnt == 0:
            tier = "none"
            color = "#8397A8"
        elif avg_u >= d_avg:
            tier = "high"
            color = "#E76D5E"
        else:
            tier = "low"
            color = "#4BB787"

        diff_val = round(avg_u - d_avg, 1) if avg_u > 10 else 0.0
        src = str(c.get("source") or "unknown")
        is_exact = src in ("manual", "nlsc_landno", "nlsc_doorplate", "arcgis", "nominatim", "nlsc_road")

        props = {
            "id": idx,
            "name": str(c.get("name") or ""),
            "district": dist,
            "floors": floors,
            "height_m": height_m,
            "avg_unit": round(avg_u, 1),
            "dist_avg": d_avg,
            "diff": diff_val,
            "cnt": cnt,
            "tier": tier,
            "color": color,
            "source": src,
            "is_exact": is_exact,
            "query_text": str(c.get("query_text") or ""),
            "viewer_url": str(c.get("viewer_url") or ""),
            "land_no": str(c.get("land_no") or ""),
            "doorplate": str(c.get("doorplate") or ""),
        }

        ring = _make_building_polygon(lat, lon, c.get("bbox"), units_count=cnt)
        poly_features.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]}, "properties": props})
        point_features.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]}, "properties": props})

    mrt_features = [
        {
            "type": "Feature",
            "properties": {"id": lid, "name": lname, "color": lcol},
            "geometry": {"type": "LineString", "coordinates": coords},
        }
        for lid, lname, lcol, coords in _MRT_LINES_DEF
    ]
    zone_features = [
        {
            "type": "Feature",
            "properties": {
                "name": zname,
                "district": zdist,
                "avg": dist_avg_map.get(zdist),
                "center": zctr,
            },
            "geometry": {"type": "Polygon", "coordinates": [zpoly]},
        }
        for zname, zdist, zctr, zpoly in _REDEV_ZONES
    ]

    poly_geojson = json.dumps({"type": "FeatureCollection", "features": poly_features}, ensure_ascii=False)
    pt_geojson = json.dumps({"type": "FeatureCollection", "features": point_features}, ensure_ascii=False)
    mrt_geojson = json.dumps({"type": "FeatureCollection", "features": mrt_features}, ensure_ascii=False)
    zone_geojson = json.dumps({"type": "FeatureCollection", "features": zone_features}, ensure_ascii=False)

    center_lon, center_lat = float(center[1]), float(center[0])
    init_pitch = 58 if initial_3d else 0
    init_bearing = -16 if initial_3d else 0
    auto_3d_zoom = 13.5 if not single_case_mode else 14.2

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<link href="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css" rel="stylesheet" />
<script src="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js"></script>
<style>
  html, body {{ margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden; font-family: 'Noto Sans TC', 'Microsoft JhengHei', sans-serif; background: #EEF4F8; }}
  #map {{ position: fixed; inset: 0; width: 100vw; height: 100vh; border-radius: 12px; }}
  .hud-top-left {{
    position: absolute; top: 12px; left: 12px; z-index: 10;
    display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  }}
  .hud-pill {{
    background: rgba(255, 255, 255, 0.94); color: #0F172A; backdrop-filter: blur(8px);
    padding: 6px 13px; border-radius: 999px; font-size: 12px; font-weight: 800;
    border: 1px solid #CBD5E1; box-shadow: 0 4px 14px rgba(15,23,42,0.12);
    display: inline-flex; align-items: center; gap: 6px;
  }}
  .hud-dot {{ width: 8px; height: 8px; border-radius: 50%; background: #E76D5E; }}
  .hud-controls {{
    position: absolute; top: 12px; right: 52px; z-index: 10;
    display: flex; gap: 6px;
  }}
  .btn-mode {{
    border: 1px solid #CBD5E1; background: rgba(255,255,255,0.95); color: #0F172A;
    padding: 6px 12px; border-radius: 8px; font-size: 12px; font-weight: 700;
    cursor: pointer; box-shadow: 0 2px 8px rgba(15,23,42,0.12); transition: all .18s ease;
  }}
  .btn-mode:hover {{ border-color: #B89758; color: #1E3A5F; }}
  .btn-mode.active {{ background: #1E3A5F; color: #FFFFFF; border-color: #1E3A5F; }}
  .legend-box {{
    position: absolute; bottom: 14px; left: 12px; z-index: 10;
    background: rgba(255,255,255,0.95); backdrop-filter: blur(8px);
    border: 1px solid #E2E8F0; border-radius: 999px; padding: 7px 14px;
    font-size: 11.5px; color: #334155; font-weight: 700;
    box-shadow: 0 4px 14px rgba(15,23,42,0.12);
    display: inline-flex; align-items: center; gap: 8px;
  }}
  .legend-bar {{
    width: 78px; height: 7px; border-radius: 999px; display: inline-block;
    background: linear-gradient(90deg, #3EA877 0%, #C8E6D7 48%, #F6C2BA 56%, #E06152 100%);
  }}
  .mkt-badge {{
    display: inline-flex; align-items: baseline; gap: 4px;
    padding: 4px 9px; border-radius: 8px; font-size: 11.5px; font-weight: 700;
    white-space: nowrap; cursor: pointer;
    box-shadow: 0 4px 12px rgba(15,23,42,0.16);
  }}
  .mkt-badge b {{ font-size: 12.5px; font-weight: 900; }}
  .mkt-badge small {{ font-size: 10px; font-weight: 600; opacity: 0.88; }}
  .mkt-high {{ background: rgba(249,214,209,0.95); color: #1F2937; border: 1.5px solid #E06152; }}
  .mkt-low  {{ background: rgba(203,240,222,0.95); color: #143627; border: 1.5px solid #3EA877; }}
  .mkt-none {{ background: rgba(241,245,249,0.94); color: #334155; border: 1.5px solid #94A3B8; }}
  .zone-badge {{
    display: inline-flex; align-items: baseline; gap: 4px;
    padding: 4px 10px; border-radius: 8px; font-size: 12px; font-weight: 800;
    background: rgba(246,204,202,0.94); color: #1F2937; border: 1.5px solid #C94A43;
    box-shadow: 0 4px 12px rgba(201,74,67,0.2); cursor: pointer; white-space: nowrap;
  }}
  .maplibregl-popup-content {{
    border-radius: 12px !important; padding: 12px 14px !important;
    box-shadow: 0 10px 28px rgba(15,23,42,0.22) !important;
    border: 1px solid #E2E8F0; min-width: 235px;
  }}
  .pop-title {{ font-size: 15px; font-weight: 800; color: #0F172A; margin-bottom: 3px; }}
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
    padding: 7px 8px; border-radius: 8px; font-size: 11.5px; font-weight: 700;
    cursor: pointer; border: none;
  }}
  .pop-btn-gold {{ background: linear-gradient(135deg,#C89B45,#9A7328); }}
</style>
</head>
<body>
<div id="map"></div>

<div class="hud-top-left">
  <span class="hud-pill"><span class="hud-dot"></span><span id="modeBadge">{"3D 實登行情立體大樓" if initial_3d else "2D 雙北實登總覽｜放大或點大樓變 3D"}</span></span>
</div>

<div class="hud-controls">
  <button id="btn2d" class="btn-mode {'' if initial_3d else 'active'}" onclick="setMode(false)">2D 平面</button>
  <button id="btn3d" class="btn-mode {'active' if initial_3d else ''}" onclick="setMode(true)">3D 大樓</button>
  <button id="btnStyle" class="btn-mode" onclick="cycleBasemap()">底圖：清透灰白</button>
</div>

<div class="legend-box">
  <span>低於區均價</span>
  <span class="legend-bar"></span>
  <span>高於區均價</span>
  <span style="color:#CBD5E1;">｜</span>
  <span style="color:#64748B;font-weight:600;">樓高＝真實地上樓層</span>
</div>

<script>
const POLY_DATA = {poly_geojson};
const PT_DATA = {pt_geojson};
const MRT_DATA = {mrt_geojson};
const ZONE_DATA = {zone_geojson};
const AUTO_3D_ZOOM = {auto_3d_zoom};
const SINGLE_MODE = {'true' if single_case_mode else 'false'};
let is3D = {'true' if initial_3d else 'false'};
let manualLocked2D = false;
let basemapIdx = 0;
const BASEMAPS = [
  {{ id: 'emap2-layer', label: '底圖：清透灰白' }},
  {{ id: 'nlsc-layer', label: '底圖：標準電子' }},
  {{ id: 'sat-layer',  label: '底圖：衛星航照' }}
];

function makeWindowPattern(baseHex, lightHex) {{
  const size = 64;
  const c = document.createElement('canvas');
  c.width = size; c.height = size;
  const ctx = c.getContext('2d');
  ctx.fillStyle = baseHex;
  ctx.fillRect(0, 0, size, size);
  for (let y = 2; y < size; y += 8) {{
    ctx.fillStyle = 'rgba(255,255,255,0.28)';
    ctx.fillRect(0, y, size, 1.5);
    for (let x = 3; x < size; x += 10) {{
      ctx.fillStyle = lightHex;
      ctx.fillRect(x, y + 2, 6, 4.5);
    }}
  }}
  const img = ctx.getImageData(0, 0, size, size);
  return {{ width: size, height: size, data: new Uint8Array(img.data.buffer) }};
}}

const mapStyle = {{
  version: 8,
  sources: {{
    emap2: {{
      type: 'raster',
      tiles: ['https://wmts.nlsc.gov.tw/wmts/EMAP2/default/GoogleMapsCompatible/{{z}}/{{y}}/{{x}}'],
      tileSize: 256,
      attribution: '內政部國土測繪中心'
    }},
    nlsc: {{
      type: 'raster',
      tiles: ['https://wmts.nlsc.gov.tw/wmts/EMAP/default/GoogleMapsCompatible/{{z}}/{{y}}/{{x}}'],
      tileSize: 256,
      attribution: '內政部國土測繪中心'
    }},
    sat: {{
      type: 'raster',
      tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}'],
      tileSize: 256,
      attribution: 'Esri World Imagery'
    }}
  }},
  layers: [
    {{ id: 'emap2-layer', type: 'raster', source: 'emap2', layout: {{ visibility: 'visible' }}, paint: {{ 'raster-brightness-min': 0.06, 'raster-contrast': -0.06 }} }},
    {{ id: 'nlsc-layer', type: 'raster', source: 'nlsc', layout: {{ visibility: 'none' }} }},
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
    ? '3D 實登行情立體大樓（紅＝高於區均價・綠＝低於區均價）'
    : '2D 雙北實登總覽｜放大或點任一大樓切換 3D';
}}

function setMode(want3D, targetCenter) {{
  is3D = want3D;
  manualLocked2D = !want3D;
  const opts = {{ pitch: want3D ? 58 : 0, bearing: want3D ? -16 : 0, duration: 750 }};
  if (targetCenter) {{
    opts.center = targetCenter;
    opts.zoom = Math.max(map.getZoom(), 15.6);
  }} else if (want3D && map.getZoom() < 13.4) {{
    opts.zoom = 14.0;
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
  const flyBtn = `<button class="pop-btn" onclick="flyTo3D(${{lngLat[0]}}, ${{lngLat[1]}})">🔍 3D 近看</button>`;
  const locInfo = props.land_no ? `地號：${{props.land_no}}` : (props.doorplate ? `門牌：${{props.doorplate}}` : '');
  const diffBadge = props.avg_unit > 10
    ? (props.diff >= 0
      ? `<span style="color:#D9483B;font-weight:800;">高於區均價 +${{props.diff}}萬</span>`
      : `<span style="color:#2B996B;font-weight:800;">低於區均價 ${{props.diff}}萬</span>`)
    : `<span style="color:#64748B;">新預售案</span>`;
  const html = `
    <div class="pop-title">${{props.name}}</div>
    <div class="pop-sub">${{props.district}} · ${{diffBadge}}</div>
    <div class="pop-grid">
      <div class="pop-kpi"><div class="pop-kpi-l">實登均價</div><div class="pop-kpi-v" style="color:${{props.color}}">${{props.avg_unit > 10 ? props.avg_unit + '萬' : '待更新'}}</div></div>
      <div class="pop-kpi"><div class="pop-kpi-l">真實樓高</div><div class="pop-kpi-v">${{props.floors}}F</div></div>
      <div class="pop-kpi"><div class="pop-kpi-l">實登筆數</div><div class="pop-kpi-v">${{props.cnt}}筆</div></div>
    </div>
    <div class="pop-meta">區均價參考：${{props.dist_avg}} 萬/坪<br/>定位：${{sourceLabel(props.source)}}<br/>${{locInfo}}</div>
    <div class="pop-btn-row">${{flyBtn}}${{viewerBtn}}</div>
  `;
  new maplibregl.Popup({{ offset: 16, maxWidth: '305px' }}).setLngLat(lngLat).setHTML(html).addTo(map);
}}

window.flyTo3D = function(lon, lat) {{
  manualLocked2D = false;
  is3D = true;
  map.flyTo({{ center: [lon, lat], zoom: 16.2, pitch: 62, bearing: -20, duration: 850 }});
  updateBadge();
}};

map.on('load', () => {{
  let hasPattern = false;
  try {{
    map.addImage('win-high', makeWindowPattern('#E76D5E', 'rgba(255,235,230,0.48)'));
    map.addImage('win-low',  makeWindowPattern('#4BB787', 'rgba(225,255,242,0.46)'));
    map.addImage('win-none', makeWindowPattern('#8397A8', 'rgba(235,244,252,0.42)'));
    hasPattern = true;
  }} catch (e) {{
    hasPattern = false;
  }}

  // 1. 重劃區區塊與均價標籤
  if (!SINGLE_MODE) {{
    map.addSource('zones', {{ type: 'geojson', data: ZONE_DATA }});
    map.addLayer({{ id: 'zones-fill', type: 'fill', source: 'zones', paint: {{ 'fill-color': '#E57373', 'fill-opacity': 0.11 }} }});
    map.addLayer({{ id: 'zones-line', type: 'line', source: 'zones', paint: {{ 'line-color': '#3B82F6', 'line-width': 1.6, 'line-opacity': 0.65 }} }});

    const zoneMks = [];
    ZONE_DATA.features.forEach((zf) => {{
      const zp = zf.properties;
      const el = document.createElement('div');
      el.className = 'zone-badge';
      el.innerHTML = zp.avg ? `${{zp.name}} <b>${{zp.avg}}</b> <small>萬/坪</small>` : zp.name;
      el.onclick = () => {{
        manualLocked2D = false; is3D = true;
        map.flyTo({{ center: zp.center, zoom: 14.8, pitch: 58, bearing: -16, duration: 900 }});
        updateBadge();
      }};
      const mk = new maplibregl.Marker({{ element: el, anchor: 'bottom' }}).setLngLat(zp.center).addTo(map);
      zoneMks.push(mk);
    }});
    const syncZone = () => {{
      const show = map.getZoom() < 14.0;
      zoneMks.forEach(mk => {{ mk.getElement().style.display = show ? 'inline-flex' : 'none'; }});
    }};
    syncZone();
    map.on('zoom', syncZone);
  }}

  // 2. 雙北 8 條捷運彩線
  map.addSource('mrt-lines', {{ type: 'geojson', data: MRT_DATA }});
  map.addLayer({{ id: 'mrt-casing', type: 'line', source: 'mrt-lines', paint: {{ 'line-color': '#FFFFFF', 'line-width': 6, 'line-opacity': 0.88 }} }});
  map.addLayer({{ id: 'mrt-color',  type: 'line', source: 'mrt-lines', paint: {{ 'line-color': ['get', 'color'], 'line-width': 3.2, 'line-opacity': 0.94 }} }});

  // 3. 3D 玻璃窗格實登立體大樓（紅 / 綠 / 灰）
  map.addSource('cases-poly', {{ type: 'geojson', data: POLY_DATA }});
  map.addSource('cases-pt',   {{ type: 'geojson', data: PT_DATA }});

  ['high', 'low', 'none'].forEach((tier) => {{
    const fallbackHex = tier === 'high' ? '#E76D5E' : (tier === 'low' ? '#4BB787' : '#8397A8');
    const paintObj = {{
      'fill-extrusion-height': ['get', 'height_m'],
      'fill-extrusion-base': 0,
      'fill-extrusion-opacity': 0.90,
      'fill-extrusion-vertical-gradient': true
    }};
    if (hasPattern) {{ paintObj['fill-extrusion-pattern'] = 'win-' + tier; }}
    else {{ paintObj['fill-extrusion-color'] = fallbackHex; }}
    map.addLayer({{
      id: 'cases-3d-' + tier,
      type: 'fill-extrusion',
      source: 'cases-poly',
      filter: ['==', ['get', 'tier'], tier],
      paint: paintObj
    }});
  }});

  map.addLayer({{
    id: 'cases-circle',
    type: 'circle',
    source: 'cases-pt',
    maxzoom: 14.4,
    paint: {{
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 5.5, 13, 8.5, 14.4, 6],
      'circle-color': ['get', 'color'],
      'circle-stroke-width': 2,
      'circle-stroke-color': '#FFFFFF',
      'circle-opacity': 0.95
    }}
  }});

  // 視窗內動態渲染紅／綠／灰圓角實登氣泡標籤（支援上千棟建案順暢無卡頓）
  let badgeMks = [];
  function renderBadges() {{
    badgeMks.forEach(m => m.remove());
    badgeMks = [];
    const z = map.getZoom();
    if (!SINGLE_MODE && z < 12.1 && PT_DATA.features.length > 20) return;
    const b = map.getBounds();
    const limit = SINGLE_MODE ? 1 : (z >= 14.2 ? 30 : 18);
    const inView = PT_DATA.features.filter(f => b.contains(f.geometry.coordinates)).slice(0, limit);
    inView.forEach((feat) => {{
      const p = feat.properties;
      const el = document.createElement('div');
      el.className = 'mkt-badge mkt-' + p.tier;
      el.innerHTML = p.avg_unit > 10
        ? `<span>${{p.name}}</span><b>${{p.avg_unit.toFixed(1)}}</b><small>萬/坪</small>`
        : `<span>${{p.name}}</span><small>新預售案</small>`;
      el.onclick = (ev) => {{
        ev.stopPropagation();
        const pt = feat.geometry.coordinates;
        manualLocked2D = false; is3D = true;
        map.flyTo({{ center: pt, zoom: Math.max(map.getZoom(), 15.6), pitch: 58, bearing: -16, duration: 750 }});
        updateBadge();
        openCasePopup(p, pt);
      }};
      const mk = new maplibregl.Marker({{ element: el, anchor: 'bottom', offset: [0, -10] }})
        .setLngLat(feat.geometry.coordinates)
        .addTo(map);
      badgeMks.push(mk);
    }});
  }}
  renderBadges();
  map.on('moveend', renderBadges);

  ['cases-circle', 'cases-3d-high', 'cases-3d-low', 'cases-3d-none'].forEach(layerId => {{
    map.on('mouseenter', layerId, () => {{ map.getCanvas().style.cursor = 'pointer'; }});
    map.on('mouseleave', layerId, () => {{ map.getCanvas().style.cursor = ''; }});
    map.on('click', layerId, (e) => {{
      if (!e.features || !e.features.length) return;
      const props = e.features[0].properties;
      const pt = PT_DATA.features[props.id]?.geometry?.coordinates || [e.lngLat.lng, e.lngLat.lat];
      manualLocked2D = false; is3D = true;
      map.flyTo({{ center: pt, zoom: Math.max(map.getZoom(), 15.6), pitch: 58, bearing: -16, duration: 750 }});
      updateBadge();
      openCasePopup(props, pt);
    }});
  }});

  map.on('zoomend', () => {{
    const z = map.getZoom();
    if (!manualLocked2D && !is3D && z >= AUTO_3D_ZOOM) {{
      is3D = true;
      map.easeTo({{ pitch: 56, bearing: -16, duration: 600 }});
      updateBadge();
    }} else if (is3D && z < AUTO_3D_ZOOM - 1.2) {{
      is3D = false; manualLocked2D = false;
      map.easeTo({{ pitch: 0, bearing: 0, duration: 600 }});
      updateBadge();
    }}
  }});
}});
</script>
</body>
</html>
"""
