"""MapLibre GL JS 精品 2D → 3D 實登行情立體建築地圖元件（對標極簡冰藍灰白向量底圖＋紅綠玻璃立體大樓＋點捷運站畫走路路線）。

核心視覺與互動特色：
- 預設採用免金鑰 OpenFreeMap Positron 向量底圖並客製為極簡冰藍灰白配色（純白道路、柔和淡綠公園、清透水域、繁體中文路名、全區真實 3D 淺灰周遭建築灰模），並可切換國土測繪／衛星航照。
- 依行政區均價自動分色：高於區均價＝珊瑚紅（#EB6E5D）、低於區均價＝翡翠綠（#44B987）、無近期實登＝銀灰（#8699AC）。
- 採原生 WebGL 三層立體擠出（主體 + 白色玻璃樓板光帶 + 頂冠）確保 100% 清晰立體、絕不隱形；頂部附樓頂空心小圓點 ○ 與圓角實登價格牌。
- 內建雙北 8 條捷運彩線與主要捷運站可點擊彩色膠囊站牌；點擊任一捷運站立刻透過公開 OSRM 步行導航沿真實街道畫出「金黃白邊圓點走路路線示意」並顯示步行分鐘與公尺！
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

# 雙北主要可點擊捷運站（點選即畫出真實街道步行路線示意）
_MRT_STATIONS = [
    ("A2", "三重站", "機場捷運", "#8246AF", 121.482813, 25.054664),
    ("A3", "新北產業園區站", "機場捷運", "#8246AF", 121.460198, 25.061708),
    ("A4", "新莊副都心站", "機場捷運", "#8246AF", 121.446062, 25.059417),
    ("A5", "泰山站", "機場捷運", "#8246AF", 121.439679, 25.053027),
    ("A6", "泰山貴和站", "機場捷運", "#8246AF", 121.422703, 25.033315),
    ("A9", "林口站", "機場捷運", "#8246AF", 121.361823, 25.065836),
    ("O16", "先嗇宮站", "中和新蘆線", "#F89021", 121.471681, 25.046428),
    ("O15", "三重站", "中和新蘆線", "#F89021", 121.485377, 25.055978),
    ("O14", "菜寮站", "中和新蘆線", "#F89021", 121.4922, 25.0602),
    ("O13", "台北橋站", "中和新蘆線", "#F89021", 121.5003, 25.0630),
    ("O17", "頭前庄站", "中和新蘆線", "#F89021", 121.4617, 25.0397),
    ("O18", "新莊站", "中和新蘆線", "#F89021", 121.4525, 25.0361),
    ("O19", "輔大站", "中和新蘆線", "#F89021", 121.4355, 25.0327),
    ("O54", "蘆洲站", "中和新蘆線", "#F89021", 121.4645, 25.0915),
    ("O02", "景安站", "中和新蘆線", "#F89021", 121.5051, 24.9939),
    ("O03", "永安市場站", "中和新蘆線", "#F89021", 121.5112, 25.0028),
    ("O04", "頂溪站", "中和新蘆線", "#F89021", 121.5155, 25.0138),
    ("BL03", "土城站", "板南線", "#0070BD", 121.4443, 24.9731),
    ("BL04", "海山站", "板南線", "#0070BD", 121.4488, 24.9853),
    ("BL05", "亞東醫院站", "板南線", "#0070BD", 121.4525, 24.9981),
    ("BL06", "府中站", "板南線", "#0070BD", 121.4594, 25.0085),
    ("BL07", "板橋站", "板南線", "#0070BD", 121.4637, 25.0143),
    ("BL08", "新埔站", "板南線", "#0070BD", 121.4684, 25.0237),
    ("BL09", "江子翠站", "板南線", "#0070BD", 121.4724, 25.0301),
    ("BL11", "西門站", "板南線", "#0070BD", 121.5083, 25.0421),
    ("BL12", "台北車站", "板南線", "#0070BD", 121.5175, 25.0463),
    ("BL18", "市政府站", "板南線", "#0070BD", 121.5652, 25.0412),
    ("BL22", "南港站", "板南線", "#0070BD", 121.6067, 25.0521),
    ("BL23", "南港展覽館站", "板南線", "#0070BD", 121.6175, 25.0553),
    ("Y19", "幸福站", "環狀線", "#EAB308", 121.4601, 25.0497),
    ("Y17", "新埔民生站", "環狀線", "#EAB308", 121.4669, 25.0261),
    ("Y12", "中和站", "環狀線", "#EAB308", 121.4959, 25.0022),
    ("Y08", "十四張站", "環狀線", "#EAB308", 121.5284, 24.9830),
    ("G01", "新店站", "松山新店線", "#008659", 121.5376, 24.9579),
    ("G03", "七張站", "松山新店線", "#008659", 121.5430, 24.9752),
    ("G04", "大坪林站", "松山新店線", "#008659", 121.5413, 24.9829),
    ("G19", "松山站", "松山新店線", "#008659", 121.5777, 25.0501),
    ("R16", "士林站", "淡水信義線", "#E3002C", 121.5262, 25.0935),
    ("R17", "芝山站", "淡水信義線", "#E3002C", 121.5225, 25.1031),
    ("R18", "明德站", "淡水信義線", "#E3002C", 121.5188, 25.1098),
    ("R19", "石牌站", "淡水信義線", "#E3002C", 121.5156, 25.1145),
    ("R22", "北投站", "淡水信義線", "#E3002C", 121.4986, 25.1318),
    ("R27", "紅樹林站", "淡水信義線", "#E3002C", 121.4589, 25.1541),
    ("R28", "淡水站", "淡水信義線", "#E3002C", 121.4456, 25.1678),
    ("BR04", "萬芳醫院站", "文湖線", "#C48C31", 121.5581, 24.9994),
    ("BR16", "西湖站", "文湖線", "#C48C31", 121.5672, 25.0821),
    ("BR19", "內湖站", "文湖線", "#C48C31", 121.5944, 25.0837),
]

# 15 個官方精準道路邊界重劃區（與 Vercel 3D 前台 redev_zones.ts 完全同步）
# 格式：(名稱, 行政區, 專屬強調色, 標牌中心 [lon, lat], 建議縮放, 閉合道路邊界多邊形)
_REDEV_ZONES = [
    ("江翠北 AB區", "新北市板橋區", "#7C3AED", [121.4505, 25.0211], 15.1, [
        [121.445991, 25.018872], [121.447435, 25.021025], [121.448868, 25.022771], [121.449749, 25.023855],
        [121.451778, 25.025861], [121.45265, 25.02520], [121.45295, 25.02235], [121.45245, 25.01955],
        [121.45040, 25.01740], [121.44755, 25.01755], [121.445991, 25.018872],
    ]),
    ("江翠北 C區", "新北市板橋區", "#2563EB", [121.4581, 25.0294], 15.1, [
        [121.452663, 25.026766], [121.453564, 25.027474], [121.455219, 25.028525], [121.456182, 25.028903],
        [121.456778, 25.029614], [121.458917, 25.030816], [121.462536, 25.032689], [121.463174, 25.033055],
        [121.463473, 25.031369], [121.46070, 25.02965], [121.45755, 25.02810], [121.45470, 25.02520],
        [121.452663, 25.026766],
    ]),
    ("江翠北 DEF區", "新北市板橋區", "#0D9488", [121.4724, 25.0349], 15.0, [
        [121.463293, 25.033225], [121.468155, 25.035127], [121.471747, 25.036522], [121.476230, 25.037339],
        [121.480279, 25.037662], [121.481309, 25.035639], [121.479182, 25.035050], [121.476848, 25.034650],
        [121.471733, 25.033486], [121.467500, 25.032000], [121.463892, 25.031514], [121.463293, 25.033225],
    ]),
    ("江翠北 G區", "新北市板橋區", "#D97706", [121.4815, 25.0308], 15.2, [
        [121.481309, 25.035639], [121.481589, 25.033823], [121.482075, 25.031347], [121.483043, 25.029249],
        [121.483545, 25.027880], [121.483971, 25.026438], [121.481950, 25.026150], [121.480100, 25.029100],
        [121.479650, 25.032400], [121.479350, 25.035150], [121.481309, 25.035639],
    ]),
    ("新莊副都心重劃區", "新北市新莊區", "#2563EB", [121.4512, 25.0566], 14.8, [
        [121.442230, 25.056517], [121.451140, 25.060450], [121.459767, 25.060355],
        [121.459726, 25.054403], [121.451000, 25.054350], [121.442456, 25.054312],
        [121.442230, 25.056517],
    ]),
    ("新莊頭前重劃區", "新北市新莊區", "#0284C7", [121.4619, 25.0550], 15.0, [
        [121.459767, 25.060355], [121.463757, 25.060661], [121.464850, 25.054900],
        [121.464250, 25.049400], [121.460046, 25.049475], [121.459850, 25.054800],
        [121.459767, 25.060355],
    ]),
    ("二重重劃區（左岸）", "新北市三重區", "#059669", [121.4730, 25.0528], 14.9, [
        [121.468500, 25.059800], [121.478500, 25.060200], [121.477562, 25.054378], [121.476400, 25.048200],
        [121.475400, 25.044800], [121.469200, 25.043900], [121.468100, 25.049200], [121.471800, 25.053285],
        [121.468500, 25.059800],
    ]),
    ("二重重劃區（右岸）", "新北市三重區", "#10B981", [121.4840, 25.0558], 15.1, [
        [121.482000, 25.061200], [121.487100, 25.061050], [121.486589, 25.056451],
        [121.485700, 25.051200], [121.481200, 25.049400], [121.480800, 25.055600],
        [121.482000, 25.061200],
    ]),
    ("三重仁義重劃區", "新北市三重區", "#14B8A6", [121.4980, 25.0796], 15.2, [
        [121.494960, 25.082500], [121.499700, 25.083050], [121.501550, 25.078500],
        [121.501847, 25.075268], [121.495800, 25.076450], [121.494550, 25.079500],
        [121.494960, 25.082500],
    ]),
    ("塭仔圳重劃區（第一區）", "新北市泰山區", "#EA580C", [121.4355, 25.0455], 14.1, [
        [121.430200, 25.054500], [121.438700, 25.056200], [121.442230, 25.056517],
        [121.442456, 25.044200], [121.441600, 25.037500], [121.433500, 25.034200],
        [121.425200, 25.037200], [121.427200, 25.046200], [121.430200, 25.054500],
    ]),
    ("塭仔圳重劃區（第二區）", "新北市新莊區", "#F97316", [121.4330, 25.0285], 14.3, [
        [121.427500, 25.034000], [121.440800, 25.034500], [121.440500, 25.023500],
        [121.434200, 25.021800], [121.427800, 25.025200], [121.427500, 25.034000],
    ]),
    ("新店央北重劃區", "新北市新店區", "#0891B2", [121.5290, 24.9792], 15.1, [
        [121.524900, 24.982200], [121.531800, 24.983400], [121.533517, 24.978819],
        [121.531400, 24.975600], [121.527600, 24.975000], [121.524102, 24.979043],
        [121.524900, 24.982200],
    ]),
    ("土城暫緩重劃區", "新北市土城區", "#DB2777", [121.4525, 24.9804], 14.8, [
        [121.445800, 24.980800], [121.449583, 24.982428], [121.458784, 24.985600],
        [121.460800, 24.981500], [121.458200, 24.976600], [121.451800, 24.975600],
        [121.446424, 24.975177], [121.445800, 24.980800],
    ]),
    ("北士科重劃區", "台北市北投區", "#4F46E5", [121.5125, 25.1048], 14.6, [
        [121.503669, 25.101133], [121.505500, 25.108800], [121.510603, 25.111111],
        [121.518900, 25.105200], [121.519400, 25.102500], [121.512445, 25.100800],
        [121.503669, 25.101133],
    ]),
    ("林口新市鎮（A9核心）", "新北市林口區", "#B45309", [121.3715, 25.0755], 13.9, [
        [121.361043, 25.065679], [121.369648, 25.068416], [121.383800, 25.079500],
        [121.379200, 25.086500], [121.371500, 25.084200], [121.361043, 25.065679],
    ]),
]


def _point_in_ring(lon: float, lat: float, ring: List[List[float]]) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _make_building_polygon(
    lat: float,
    lon: float,
    bbox: Optional[List[float]] = None,
    units_count: int = 30,
) -> List[List[float]]:
    radius_m = min(max(18.0 + math.sqrt(max(units_count, 1)) * 0.85, 18.0), 26.0)
    dlat = radius_m / 111320.0
    dlon = radius_m / (111320.0 * max(math.cos(math.radians(lat)), 0.5))
    return [
        [lon - dlon * 0.85, lat - dlat * 0.72],
        [lon + dlon * 0.85, lat - dlat * 0.72],
        [lon + dlon * 0.85, lat + dlat * 0.72],
        [lon - dlon * 0.85, lat + dlat * 0.72],
        [lon - dlon * 0.85, lat - dlat * 0.72],
    ]


def build_maplibre_3d_html(
    cases: List[Dict[str, Any]],
    center: List[float],
    initial_zoom: float = 11.8,
    initial_3d: bool = False,
    height_px: int = 560,
    single_case_mode: bool = False,
) -> str:
    """產出對標極簡冰藍灰白向量底圖＋三層 3D 紅綠玻璃立體大樓＋點捷運站畫走路路線的 MapLibre GL JS HTML。"""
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

    body_features = []
    band_features = []
    roof_features = []
    point_features = []

    for idx, c in enumerate(cases):
        try:
            lat = float(c["lat"])
            lon = float(c["lon"])
        except Exception:
            continue
        floors = max(int(c.get("floors") or 14), 4)
        height_m = round(floors * 4.2, 1)
        avg_u = float(c.get("avg_unit") or 0)
        cnt = int(c.get("cnt") or 0)
        dist = str(c.get("district") or "").replace("臺", "台").strip()
        d_avg = dist_avg_map.get(dist, round(global_avg, 1))

        if avg_u <= 10 or cnt == 0:
            tier = "none"
            color = "#8699AC"
        elif avg_u >= d_avg:
            tier = "high"
            color = "#EB6E5D"
        else:
            tier = "low"
            color = "#44B987"

        diff_val = round(avg_u - d_avg, 1) if avg_u > 10 else 0.0
        src = str(c.get("source") or "unknown")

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
            "viewer_url": str(c.get("viewer_url") or ""),
            "land_no": str(c.get("land_no") or ""),
            "doorplate": str(c.get("doorplate") or ""),
        }

        ring = _make_building_polygon(lat, lon, c.get("bbox"), units_count=cnt)
        cx = sum(p[0] for p in ring[:4]) / 4.0
        cy = sum(p[1] for p in ring[:4]) / 4.0
        band_ring = [[cx + (p[0] - cx) * 1.04, cy + (p[1] - cy) * 1.04] for p in ring]

        body_features.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]}, "properties": props})
        roof_features.append({
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [band_ring]},
            "properties": {"base_m": max(height_m - 1.2, 1.0), "height_m": height_m + 1.0},
        })
        step = 5 if floors >= 24 else 4
        for f in range(step, floors, step):
            bm = round(f * 4.2, 1)
            band_features.append({
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [band_ring]},
                "properties": {"base_m": bm, "height_m": round(bm + 0.9, 1)},
            })
        point_features.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]}, "properties": props})

    mrt_features = [
        {"type": "Feature", "properties": {"id": lid, "name": lname, "color": lcol}, "geometry": {"type": "LineString", "coordinates": coords}}
        for lid, lname, lcol, coords in _MRT_LINES_DEF
    ]
    mrt_station_list = [
        {"code": code, "name": sname, "line": sline, "color": scol, "lon": slon, "lat": slat}
        for code, sname, sline, scol, slon, slat in _MRT_STATIONS
    ]
    zone_features = []
    for zname, zdist, zcolor, zctr, zzoom, zpoly in _REDEV_ZONES:
        in_zone_prices = []
        for pf in point_features:
            u = pf["properties"]["avg_unit"]
            if u > 15:
                plon, plat = pf["geometry"]["coordinates"]
                if _point_in_ring(plon, plat, zpoly):
                    in_zone_prices.append(u)
        z_avg = round(sum(in_zone_prices) / len(in_zone_prices), 1) if in_zone_prices else dist_avg_map.get(zdist)
        zone_features.append(
            {
                "type": "Feature",
                "properties": {
                    "name": zname,
                    "district": zdist,
                    "color": zcolor,
                    "avg": z_avg,
                    "center": zctr,
                    "zoom": zzoom,
                },
                "geometry": {"type": "Polygon", "coordinates": [zpoly]},
            }
        )

    body_geojson = json.dumps({"type": "FeatureCollection", "features": body_features}, ensure_ascii=False)
    band_geojson = json.dumps({"type": "FeatureCollection", "features": band_features}, ensure_ascii=False)
    roof_geojson = json.dumps({"type": "FeatureCollection", "features": roof_features}, ensure_ascii=False)
    pt_geojson = json.dumps({"type": "FeatureCollection", "features": point_features}, ensure_ascii=False)
    mrt_geojson = json.dumps({"type": "FeatureCollection", "features": mrt_features}, ensure_ascii=False)
    mrt_stations_json = json.dumps(mrt_station_list, ensure_ascii=False)
    zone_geojson = json.dumps({"type": "FeatureCollection", "features": zone_features}, ensure_ascii=False)

    center_lon, center_lat = float(center[1]), float(center[0])
    # 總覽與個案皆預設呈現帥氣 3D 俯角（若未鎖定 2D，直接看見紅綠立體大樓！）
    start_3d = True if (initial_3d or single_case_mode or initial_zoom >= 13.0) else False
    init_pitch = 58 if start_3d else 0
    init_bearing = -18 if start_3d else 0
    auto_3d_zoom = 13.3 if not single_case_mode else 14.0

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<link href="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css" rel="stylesheet" />
<script src="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js"></script>
<style>
  html, body {{ margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden; font-family: 'Noto Sans TC', 'Microsoft JhengHei', sans-serif; background: #EDF2F7; }}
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
  .hud-dot {{ width: 8px; height: 8px; border-radius: 50%; background: #EB6E5D; }}
  .hud-controls {{
    position: absolute; top: 12px; right: 52px; z-index: 10;
    display: flex; gap: 6px;
  }}
  .btn-mode {{
    border: 1px solid #CBD5E1; background: rgba(255,255,255,0.95); color: #0F172A;
    padding: 6px 12px; border-radius: 8px; font-size: 12px; font-weight: 700;
    cursor: pointer; box-shadow: 0 2px 8px rgba(15,23,42,0.12);
  }}
  .btn-mode.active {{ background: #1E3A5F; color: #FFFFFF; border-color: #1E3A5F; }}
  .walk-banner {{
    position: absolute; top: 52px; left: 12px; z-index: 12; display: none;
    align-items: center; gap: 10px; background: rgba(15,23,42,0.92); color: #fff;
    padding: 8px 13px; border-radius: 12px; box-shadow: 0 8px 22px rgba(15,23,42,0.28);
    font-size: 12px;
  }}
  .walk-banner b {{ color: #FDE047; }}
  .walk-close {{
    border: none; background: rgba(255,255,255,0.18); color: #fff;
    width: 22px; height: 22px; border-radius: 50%; cursor: pointer; font-weight: 900;
  }}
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
    display: inline-flex; flex-direction: column; align-items: center; gap: 3px;
    cursor: pointer; background: transparent; border: none; padding: 0;
  }}
  .mkt-badge-pill {{
    display: inline-flex; align-items: baseline; gap: 4px;
    padding: 4px 9px; border-radius: 8px; font-size: 11.5px; font-weight: 700;
    white-space: nowrap; box-shadow: 0 4px 12px rgba(15,23,42,0.16);
  }}
  .mkt-badge-pill b {{ font-size: 12.5px; font-weight: 900; }}
  .mkt-badge-pill small {{ font-size: 10px; font-weight: 600; opacity: 0.88; }}
  .mkt-badge-dot {{ width: 7px; height: 7px; border-radius: 50%; background: #ffffff; border: 2px solid #94A3B8; }}
  .mkt-high .mkt-badge-pill {{ background: rgba(249,214,209,0.96); color: #1F2937; border: 1.5px solid #E06152; }}
  .mkt-high .mkt-badge-dot  {{ border-color: #E06152; }}
  .mkt-low .mkt-badge-pill  {{ background: rgba(203,240,222,0.96); color: #143627; border: 1.5px solid #3EA877; }}
  .mkt-low .mkt-badge-dot   {{ border-color: #3EA877; }}
  .mkt-none .mkt-badge-pill {{ background: rgba(241,245,249,0.95); color: #334155; border: 1.5px solid #94A3B8; }}
  .mrt-pill {{
    display: inline-flex; align-items: center; gap: 4px;
    background: rgba(255,255,255,0.95); color: #1E293B;
    border: 1.5px solid #64748B; border-radius: 999px;
    padding: 2px 7px 2px 3px; font-size: 11px; font-weight: 800;
    cursor: pointer; white-space: nowrap;
    box-shadow: 0 3px 10px rgba(15,23,42,0.16);
  }}
  .mrt-code {{
    color: #fff; font-size: 10px; font-weight: 900;
    padding: 1px 5px; border-radius: 999px;
  }}
  .walk-pill {{
    background: #D97706; color: #fff; border: 2px solid #fff;
    padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 800;
    box-shadow: 0 4px 12px rgba(217,119,6,0.45); white-space: nowrap;
  }}
  .zone-badge {{
    display: inline-flex; align-items: center; gap: 5px;
    padding: 4px 10px; border-radius: 999px; font-size: 11.5px; font-weight: 800;
    background: rgba(255,255,255,0.95); color: #0F172A; border: 1.8px solid #2563EB;
    box-shadow: 0 4px 12px rgba(15,23,42,0.16); cursor: pointer; white-space: nowrap;
  }}
  .zone-dot {{ width: 7px; height: 7px; border-radius: 50%; display: inline-block; flex-shrink: 0; }}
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
  .pop-kpi-v {{ font-size: 13px; font-weight: 800; color: #1E3A5F; }}
  .pop-btn-row {{ display: flex; gap: 6px; }}
  .pop-btn {{
    flex: 1; text-align: center; text-decoration: none; display: inline-block;
    background: linear-gradient(135deg,#1E3A5F,#0F172A); color: #FFFFFF !important;
    padding: 7px 8px; border-radius: 8px; font-size: 11.5px; font-weight: 700;
    cursor: pointer; border: none;
  }}
  .pop-btn-walk {{ background: #FFFBEB; color: #92400E !important; border: 1px solid #F59E0B; }}
  .pop-btn-gold {{ background: linear-gradient(135deg,#C89B45,#9A7328); }}
</style>
</head>
<body>
<div id="map"></div>

<div class="hud-top-left">
  <span class="hud-pill"><span class="hud-dot"></span><span id="modeBadge">{"3D 實登立體大樓｜點捷運站看步行路線" if start_3d else "2D 雙北實登總覽｜放大變 3D・點捷運站看步行路線"}</span></span>
</div>

<div class="walk-banner" id="walkBanner">
  <div id="walkText"></div>
  <button class="walk-close" onclick="clearWalkRoute()">✕</button>
</div>

<div class="hud-controls">
  <button id="btn2d" class="btn-mode {'' if start_3d else 'active'}" onclick="setMode(false)">純 2D</button>
  <button id="btn3d" class="btn-mode {'active' if start_3d else ''}" onclick="setMode(true)">3D 大樓</button>
  <button id="btnStyle" class="btn-mode" onclick="cycleBasemap()">底圖：極簡清透</button>
  <button id="btnFs" class="btn-mode" onclick="toggleFullscreen()">⛶ 全螢幕</button>
</div>

<div class="legend-box">
  <span>低於區均價</span>
  <span class="legend-bar"></span>
  <span>高於區均價</span>
  <span style="color:#CBD5E1;">｜</span>
  <span style="color:#64748B;font-weight:600;">🚇 點捷運站看走路路線</span>
</div>

<script>
const BODY_DATA = {body_geojson};
const BAND_DATA = {band_geojson};
const ROOF_DATA = {roof_geojson};
const PT_DATA = {pt_geojson};
const MRT_DATA = {mrt_geojson};
const MRT_STATIONS = {mrt_stations_json};
const ZONE_DATA = {zone_geojson};
const AUTO_3D_ZOOM = {auto_3d_zoom};
const SINGLE_MODE = {'true' if single_case_mode else 'false'};
let is3D = {'true' if start_3d else 'false'};
let manualLocked2D = false;
let basemapIdx = 0;
let activeCaseFeat = PT_DATA.features[0] || null;
let badgeMks = [];
let mrtMks = [];
let zoneMks = [];
let walkerMk = null;
let walkRaf = 0;

const VECTOR_STYLE_URL = 'https://tiles.openfreemap.org/styles/positron';
const NLSC_STYLE = {{
  version: 8,
  sources: {{ nlsc: {{ type: 'raster', tiles: ['https://wmts.nlsc.gov.tw/wmts/EMAP/default/GoogleMapsCompatible/{{z}}/{{y}}/{{x}}'], tileSize: 256, attribution: '內政部國土測繪中心' }} }},
  layers: [{{ id: 'nlsc-base', type: 'raster', source: 'nlsc' }}]
}};
const SAT_STYLE = {{
  version: 8,
  sources: {{ sat: {{ type: 'raster', tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}'], tileSize: 256, attribution: 'Esri World Imagery' }} }},
  layers: [{{ id: 'sat-base', type: 'raster', source: 'sat' }}]
}};
const BASEMAPS = [
  {{ id: 'vector', label: '底圖：極簡清透', style: VECTOR_STYLE_URL }},
  {{ id: 'nlsc',   label: '底圖：國土測繪', style: NLSC_STYLE }},
  {{ id: 'sat',    label: '底圖：衛星航照', style: SAT_STYLE }}
];

function haversineM(lat1, lon1, lat2, lon2) {{
  const R = 6371000;
  const dLat = (lat2 - lat1) * Math.PI / 180;
  const dLon = (lon2 - lon1) * Math.PI / 180;
  const a = Math.sin(dLat/2)**2 + Math.cos(lat1*Math.PI/180)*Math.cos(lat2*Math.PI/180)*Math.sin(dLon/2)**2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}}

function beautifyVectorStyle(map) {{
  const st = map.getStyle();
  if (!st || !st.layers) return;
  const sp = (id, p, v) => {{ try {{ if (map.getLayer(id)) map.setPaintProperty(id, p, v); }} catch(e) {{}} }};
  const sl = (id, p, v) => {{ try {{ if (map.getLayer(id)) map.setLayoutProperty(id, p, v); }} catch(e) {{}} }};
  sp('background', 'background-color', '#EDF2F7');
  sp('landuse_residential', 'fill-color', '#E6EDF4');
  sp('park', 'fill-color', '#D3ECD7');
  sp('landcover_wood', 'fill-color', '#CBE6D0');
  sp('water', 'fill-color', '#C8E1F5');
  sp('waterway', 'line-color', '#C8E1F5');
  sp('highway_minor', 'line-color', '#FFFFFF');
  sp('highway_major_casing', 'line-color', '#D6DFEA');
  sp('highway_major_inner', 'line-color', '#FFFFFF');
  sp('highway_motorway_casing', 'line-color', '#CBD6E4');
  sp('highway_motorway_inner', 'line-color', '#FFFFFF');
  const zh = ['coalesce', ['get', 'name:zh-Hant'], ['get', 'name:zh'], ['get', 'name']];
  st.layers.forEach((l) => {{
    if (l.id.includes('shield')) {{ sl(l.id, 'visibility', 'none'); return; }}
    if (l.type === 'symbol' && (l.id.startsWith('highway-name') || l.id.startsWith('label_') || l.id.startsWith('water'))) {{
      sl(l.id, 'text-field', zh);
      sp(l.id, 'text-color', '#4B5D73');
      sp(l.id, 'text-halo-color', 'rgba(255,255,255,0.92)');
      sp(l.id, 'text-halo-width', 1.5);
    }}
  }});
  if (map.getSource('openmaptiles') && !map.getLayer('city-3d-buildings')) {{
    const firstSym = st.layers.find(l => l.type === 'symbol')?.id;
    try {{
      map.addLayer({{
        id: 'city-3d-buildings',
        type: 'fill-extrusion',
        source: 'openmaptiles',
        'source-layer': 'building',
        minzoom: 13.6,
        paint: {{
          'fill-extrusion-color': '#D4DCE6',
          'fill-extrusion-height': ['interpolate', ['linear'], ['zoom'], 13.6, 0, 14.2, ['coalesce', ['get', 'render_height'], 11]],
          'fill-extrusion-base': ['coalesce', ['get', 'render_min_height'], 0],
          'fill-extrusion-opacity': 0.78,
          'fill-extrusion-vertical-gradient': true
        }}
      }}, firstSym);
    }} catch(e) {{}}
  }}
  if (map.getSource('openmaptiles') && !map.getLayer('clean-park-labels')) {{
    try {{
      map.addLayer({{
        id: 'clean-park-labels', type: 'symbol', source: 'openmaptiles', 'source-layer': 'park', minzoom: 12.6,
        layout: {{ 'text-field': ['concat', '🌳 ', zh], 'text-font': ['Noto Sans Regular'], 'text-size': 11.5, 'text-max-width': 8 }},
        paint: {{ 'text-color': '#2D7A4F', 'text-halo-color': 'rgba(255,255,255,0.95)', 'text-halo-width': 1.6 }}
      }});
    }} catch(e) {{}}
  }}
  if (map.getSource('openmaptiles') && !map.getLayer('clean-poi-labels')) {{
    try {{
      map.addLayer({{
        id: 'clean-poi-labels', type: 'symbol', source: 'openmaptiles', 'source-layer': 'poi', minzoom: 13.4,
        filter: ['any',
          ['in', ['get', 'class'], ['literal', ['hospital','school','college','park','stadium','pitch','library']]],
          ['in', ['get', 'subclass'], ['literal', ['hospital','clinic','school','university','college','park','garden','stadium','sports_centre','pitch','library']]]
        ],
        layout: {{
          'text-field': ['concat', ['match', ['get', 'class'], 'hospital','🏥 ','school','🏫 ','college','🎓 ','park','🌳 ','stadium','🏟️ ','pitch','🏟️ ','library','📚 ','📍 '], zh],
          'text-font': ['Noto Sans Regular'], 'text-size': 11, 'text-max-width': 8
        }},
        paint: {{
          'text-color': ['match', ['get', 'class'], 'hospital','#B91C1C','school','#1D4ED8','college','#1D4ED8','park','#2D7A4F','stadium','#7C3AED','pitch','#7C3AED','#475569'],
          'text-halo-color': 'rgba(255,255,255,0.96)', 'text-halo-width': 1.7
        }}
      }});
    }} catch(e) {{}}
  }}
}}

const map = new maplibregl.Map({{
  container: 'map',
  style: VECTOR_STYLE_URL,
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
    ? '3D 實登立體大樓｜點捷運站看步行路線'
    : '2D 雙北實登總覽｜放大變 3D・點捷運站看步行路線';
}}

function setMode(want3D) {{
  is3D = want3D;
  manualLocked2D = !want3D;
  const v3 = want3D ? 'visible' : 'none';
  const v2 = want3D ? 'none' : 'visible';
  ['city-3d-buildings','cases-3d-body','cases-3d-band','cases-3d-roof'].forEach(id => {{
    try {{ if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', v3); }} catch(e) {{}}
  }});
  ['cases-2d-fill','cases-circle-2d'].forEach(id => {{
    try {{ if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', v2); }} catch(e) {{}}
  }});
  try {{ if (map.getLayer('cases-circle')) map.setLayoutProperty('cases-circle', 'visibility', v3); }} catch(e) {{}}
  if (want3D) {{ map.dragRotate.enable(); map.touchPitch.enable(); }} else {{ map.dragRotate.disable(); map.touchPitch.disable(); }}
  const opts = {{ pitch: want3D ? 58 : 0, bearing: want3D ? -18 : 0, duration: 600 }};
  if (want3D && map.getZoom() < 13.5) opts.zoom = 14.2;
  map.easeTo(opts);
  updateBadge();
}}
function toggleFullscreen() {{
  if (!document.fullscreenElement) {{
    document.documentElement.requestFullscreen?.().catch(() => {{}});
  }} else {{
    document.exitFullscreen?.().catch(() => {{}});
  }}
  setTimeout(() => map.resize(), 150);
}}
document.addEventListener('fullscreenchange', () => {{
  const btn = document.getElementById('btnFs');
  if (btn) btn.textContent = document.fullscreenElement ? '退出全螢幕' : '⛶ 全螢幕';
  setTimeout(() => map.resize(), 150);
}});

function clearWalkRoute() {{
  cancelAnimationFrame(walkRaf);
  if (walkerMk) {{ walkerMk.remove(); walkerMk = null; }}
  document.getElementById('walkBanner').style.display = 'none';
  if (map.getSource('walk-line')) map.getSource('walk-line').setData({{ type: 'FeatureCollection', features: [] }});
  if (map.getSource('walk-dots')) map.getSource('walk-dots').setData({{ type: 'FeatureCollection', features: [] }});
}}
window.clearWalkRoute = clearWalkRoute;

async function drawWalkRoute(caseFeat, station) {{
  if (!caseFeat || !station) return;
  cancelAnimationFrame(walkRaf);
  const [cLon, cLat] = caseFeat.geometry.coordinates;
  let coords = [[cLon, cLat], [station.lon, station.lat]];
  let distM = Math.round(haversineM(cLat, cLon, station.lat, station.lon) * 1.22);
  let walkMin = Math.max(1, Math.round(distM / 72));
  try {{
    const r = await fetch(`https://routing.openstreetmap.de/routed-foot/route/v1/foot/${{cLon}},${{cLat}};${{station.lon}},${{station.lat}}?overview=full&geometries=geojson`);
    const j = await r.json();
    if (j.routes && j.routes[0] && j.routes[0].geometry && j.routes[0].geometry.coordinates.length >= 2) {{
      coords = j.routes[0].geometry.coordinates;
      distM = Math.round(j.routes[0].distance || distM);
      walkMin = Math.max(1, Math.round(distM / 74));
    }}
  }} catch(e) {{}}

  const sampled = [];
  for (let i = 0; i < coords.length - 1; i++) {{
    const [x1, y1] = coords[i], [x2, y2] = coords[i+1];
    const steps = Math.max(1, Math.ceil(haversineM(y1, x1, y2, x2) / 26));
    for (let s = 0; s < steps; s++) {{
      const t = s / steps;
      sampled.push([x1 + (x2 - x1)*t, y1 + (y2 - y1)*t]);
    }}
  }}
  sampled.push(coords[coords.length - 1]);

  document.getElementById('walkText').innerHTML = `🚶 <strong>${{caseFeat.properties.name}} ➔ ${{station.line}} ${{station.name}}</strong><br/>步行約 <b>${{walkMin}} 分鐘</b>（${{distM.toLocaleString()}} 公尺）`;
  document.getElementById('walkBanner').style.display = 'inline-flex';

  const b = new maplibregl.LngLatBounds();
  coords.forEach(p => b.extend(p));
  map.fitBounds(b, {{ padding: 80, pitch: is3D ? 56 : 0, bearing: is3D ? -16 : 0, duration: 800 }});

  if (walkerMk) walkerMk.remove();
  const wEl = document.createElement('div');
  wEl.className = 'walk-pill';
  wEl.textContent = `🚶 走 ${{walkMin}} 分`;
  walkerMk = new maplibregl.Marker({{ element: wEl, anchor: 'bottom' }}).setLngLat(coords[0]).addTo(map);

  const t0 = performance.now();
  function anim(now) {{
    const dt = (now - t0) / 1000;
    const pct = Math.min(1, dt / 0.8);
    const partial = sampled.slice(0, Math.max(2, Math.floor(sampled.length * pct)));
    if (map.getSource('walk-line')) map.getSource('walk-line').setData({{ type: 'Feature', geometry: {{ type: 'LineString', coordinates: partial }}, properties: {{}} }});
    if (map.getSource('walk-dots')) map.getSource('walk-dots').setData({{ type: 'FeatureCollection', features: partial.map(pt => ({{ type: 'Feature', geometry: {{ type: 'Point', coordinates: pt }}, properties: {{}} }})) }});
    const idx = Math.min(sampled.length - 1, Math.floor(((dt / 6.0) % 1) * sampled.length));
    if (walkerMk) walkerMk.setLngLat(sampled[idx]);
    walkRaf = requestAnimationFrame(anim);
  }}
  walkRaf = requestAnimationFrame(anim);
}}

function nearestStation(lat, lon) {{
  let best = MRT_STATIONS[0], bestD = 1e9;
  MRT_STATIONS.forEach(s => {{
    const d = haversineM(lat, lon, s.lat, s.lon);
    if (d < bestD) {{ bestD = d; best = s; }}
  }});
  return best;
}}

function nearestCaseToStation(s) {{
  if (SINGLE_MODE && PT_DATA.features[0]) return PT_DATA.features[0];
  if (activeCaseFeat) {{
    const [lon, lat] = activeCaseFeat.geometry.coordinates;
    if (haversineM(lat, lon, s.lat, s.lon) <= 2500) return activeCaseFeat;
  }}
  let best = PT_DATA.features[0], bestD = 1e9;
  PT_DATA.features.forEach(f => {{
    const [lon, lat] = f.geometry.coordinates;
    const d = haversineM(lat, lon, s.lat, s.lon) - (f.properties.avg_unit > 10 ? 120 : 0);
    if (d < bestD) {{ bestD = d; best = f; }}
  }});
  return best;
}}

function openCasePopup(feat) {{
  activeCaseFeat = feat;
  const props = feat.properties;
  const lngLat = feat.geometry.coordinates;
  const st = nearestStation(lngLat[1], lngLat[0]);
  const approxMin = Math.max(1, Math.round(haversineM(lngLat[1], lngLat[0], st.lat, st.lon) * 1.2 / 72));
  const viewerBtn = props.viewer_url
    ? `<a class="pop-btn pop-btn-gold" href="${{props.viewer_url}}" target="_blank" rel="noopener">🏠 3D 賞屋</a>`
    : '';
  const diffBadge = props.avg_unit > 10
    ? (props.diff >= 0 ? `<span style="color:#D9483B;font-weight:800;">高於區均價 +${{props.diff}}萬</span>` : `<span style="color:#2B996B;font-weight:800;">低於區均價 ${{props.diff}}萬</span>`)
    : `<span style="color:#64748B;">新預售案</span>`;
  const wrap = document.createElement('div');
  wrap.innerHTML = `
    <div class="pop-title">${{props.name}}</div>
    <div class="pop-sub">${{props.district}} · ${{diffBadge}}</div>
    <div class="pop-grid">
      <div class="pop-kpi"><div class="pop-kpi-l">實登均價</div><div class="pop-kpi-v" style="color:${{props.color}}">${{props.avg_unit > 10 ? props.avg_unit + '萬' : '待更新'}}</div></div>
      <div class="pop-kpi"><div class="pop-kpi-l">真實樓高</div><div class="pop-kpi-v">${{props.floors}}F</div></div>
      <div class="pop-kpi"><div class="pop-kpi-l">實登筆數</div><div class="pop-kpi-v">${{props.cnt}}筆</div></div>
    </div>
    <div style="font-size:11px;color:#475569;margin-bottom:8px;">🚇 最近捷運：<b>${{st.line}} ${{st.name}}</b>（約走 ${{approxMin}} 分）</div>
    <div class="pop-btn-row">
      <button class="pop-btn pop-btn-walk" data-act="walk">🚶 步行至捷運</button>
      ${{viewerBtn}}
    </div>
  `;
  wrap.querySelector('[data-act="walk"]').onclick = () => drawWalkRoute(feat, st);
  new maplibregl.Popup({{ offset: 18, maxWidth: '305px' }}).setLngLat(lngLat).setDOMContent(wrap).addTo(map);
}}

function syncOverlays() {{
  const z = map.getZoom();
  const b = map.getBounds();

  zoneMks.forEach(mk => {{ mk.getElement().style.display = (!SINGLE_MODE && z < 13.85) ? 'inline-flex' : 'none'; }});

  badgeMks.forEach(m => m.remove());
  badgeMks = [];
  if (SINGLE_MODE || z >= 12.6 || PT_DATA.features.length <= 20) {{
    const limit = SINGLE_MODE ? 1 : (z >= 14.3 ? 22 : 14);
    PT_DATA.features.filter(f => b.contains(f.geometry.coordinates)).slice(0, limit).forEach(feat => {{
      const p = feat.properties;
      const el = document.createElement('button');
      el.className = 'mkt-badge mkt-' + p.tier;
      el.innerHTML = p.avg_unit > 10
        ? `<div class="mkt-badge-pill"><span>${{p.name}}</span><b>${{p.avg_unit.toFixed(1)}}</b><small>萬/坪</small></div><i class="mkt-badge-dot"></i>`
        : `<div class="mkt-badge-pill"><span>${{p.name}}</span><small>新預售案</small></div><i class="mkt-badge-dot"></i>`;
      el.onclick = (ev) => {{
        ev.stopPropagation();
        manualLocked2D = false; is3D = true;
        map.flyTo({{ center: feat.geometry.coordinates, zoom: Math.max(map.getZoom(), 15.5), pitch: 60, bearing: -18, duration: 700 }});
        updateBadge();
        openCasePopup(feat);
      }};
      badgeMks.push(new maplibregl.Marker({{ element: el, anchor: 'bottom', offset: [0, -14] }}).setLngLat(feat.geometry.coordinates).addTo(map));
    }});
  }}

  mrtMks.forEach(m => m.remove());
  mrtMks = [];
  if (z >= 12.6) {{
    MRT_STATIONS.filter(s => b.contains([s.lon, s.lat])).slice(0, 12).forEach(st => {{
      const el = document.createElement('button');
      el.className = 'mrt-pill';
      el.style.borderColor = st.color;
      el.innerHTML = `<span class="mrt-code" style="background:${{st.color}}">${{st.code}}</span><span>${{st.name.replace(/站$/, '')}}</span>`;
      el.onclick = (ev) => {{
        ev.stopPropagation();
        const origin = nearestCaseToStation(st);
        if (origin) drawWalkRoute(origin, st);
      }};
      mrtMks.push(new maplibregl.Marker({{ element: el, anchor: 'center' }}).setLngLat([st.lon, st.lat]).addTo(map));
    }});
  }}
}}

function attachLayers(modeId) {{
  if (modeId === 'vector') beautifyVectorStyle(map);

  zoneMks.forEach(m => m.remove());
  zoneMks = [];
  if (!SINGLE_MODE) {{
    map.addSource('zones', {{ type: 'geojson', data: ZONE_DATA }});
    map.addLayer({{ id: 'zones-fill', type: 'fill', source: 'zones', paint: {{ 'fill-color': ['get', 'color'], 'fill-opacity': 0.13 }} }});
    map.addLayer({{ id: 'zones-line', type: 'line', source: 'zones', paint: {{ 'line-color': ['get', 'color'], 'line-width': 2.2, 'line-dasharray': [2.2, 1.4], 'line-opacity': 0.88 }} }});
    ZONE_DATA.features.forEach(zf => {{
      const zp = zf.properties;
      const el = document.createElement('div');
      el.className = 'zone-badge';
      el.style.borderColor = zp.color || '#2563EB';
      el.innerHTML = `<i class="zone-dot" style="background:${{zp.color || '#2563EB'}}"></i><span>${{zp.name}}</span>${{zp.avg ? ` <b>${{zp.avg}}</b><small>萬</small>` : ''}}`;
      el.onclick = () => {{
        manualLocked2D = false; is3D = true;
        map.flyTo({{ center: zp.center, zoom: zp.zoom || 15.0, pitch: 60, bearing: -18, duration: 850 }});
        updateBadge();
      }};
      zoneMks.push(new maplibregl.Marker({{ element: el, anchor: 'bottom' }}).setLngLat(zp.center).addTo(map));
    }});
  }}

  map.addSource('mrt-lines', {{ type: 'geojson', data: MRT_DATA }});
  map.addLayer({{ id: 'mrt-casing', type: 'line', source: 'mrt-lines', paint: {{ 'line-color': '#FFFFFF', 'line-width': 7, 'line-opacity': 0.92 }} }});
  map.addLayer({{ id: 'mrt-color',  type: 'line', source: 'mrt-lines', paint: {{ 'line-color': ['get', 'color'], 'line-width': 3.8, 'line-opacity': 0.94 }} }});

  map.addSource('walk-line', {{ type: 'geojson', data: {{ type: 'FeatureCollection', features: [] }} }});
  map.addSource('walk-dots', {{ type: 'geojson', data: {{ type: 'FeatureCollection', features: [] }} }});
  map.addLayer({{ id: 'walk-casing', type: 'line', source: 'walk-line', paint: {{ 'line-color': '#FFFFFF', 'line-width': 9, 'line-opacity': 0.9 }} }});
  map.addLayer({{ id: 'walk-core', type: 'line', source: 'walk-line', paint: {{ 'line-color': '#F59E0B', 'line-width': 4, 'line-dasharray': [1.2, 1.2] }} }});
  map.addLayer({{ id: 'walk-dots-l', type: 'circle', source: 'walk-dots', paint: {{ 'circle-radius': 4.4, 'circle-color': '#FBBF24', 'circle-stroke-color': '#FFFFFF', 'circle-stroke-width': 2.2 }} }});

  map.addSource('cases-body', {{ type: 'geojson', data: BODY_DATA }});
  map.addSource('cases-band', {{ type: 'geojson', data: BAND_DATA }});
  map.addSource('cases-roof', {{ type: 'geojson', data: ROOF_DATA }});
  map.addSource('cases-pt',   {{ type: 'geojson', data: PT_DATA }});

  map.addLayer({{
    id: 'cases-2d-fill',
    type: 'fill',
    source: 'cases-body',
    layout: {{ visibility: is3D ? 'none' : 'visible' }},
    paint: {{ 'fill-color': ['get', 'color'], 'fill-opacity': 0.45, 'fill-outline-color': ['get', 'color'] }}
  }});
  map.addLayer({{
    id: 'cases-3d-body',
    type: 'fill-extrusion',
    source: 'cases-body',
    layout: {{ visibility: is3D ? 'visible' : 'none' }},
    paint: {{
      'fill-extrusion-color': ['get', 'color'],
      'fill-extrusion-height': ['get', 'height_m'],
      'fill-extrusion-base': 0,
      'fill-extrusion-opacity': 0.91,
      'fill-extrusion-vertical-gradient': true
    }}
  }});
  map.addLayer({{
    id: 'cases-3d-band',
    type: 'fill-extrusion',
    source: 'cases-band',
    minzoom: 13.4,
    layout: {{ visibility: is3D ? 'visible' : 'none' }},
    paint: {{
      'fill-extrusion-color': '#FFFFFF',
      'fill-extrusion-base': ['get', 'base_m'],
      'fill-extrusion-height': ['get', 'height_m'],
      'fill-extrusion-opacity': 0.42
    }}
  }});
  map.addLayer({{
    id: 'cases-3d-roof',
    type: 'fill-extrusion',
    source: 'cases-roof',
    minzoom: 13.2,
    layout: {{ visibility: is3D ? 'visible' : 'none' }},
    paint: {{
      'fill-extrusion-color': '#F8FAFC',
      'fill-extrusion-base': ['get', 'base_m'],
      'fill-extrusion-height': ['get', 'height_m'],
      'fill-extrusion-opacity': 0.78
    }}
  }});
  map.addLayer({{
    id: 'cases-circle-2d',
    type: 'circle',
    source: 'cases-pt',
    layout: {{ visibility: is3D ? 'none' : 'visible' }},
    paint: {{
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 5, 14, 7.5],
      'circle-color': ['get', 'color'],
      'circle-stroke-width': 2.2,
      'circle-stroke-color': '#FFFFFF',
      'circle-opacity': 0.96
    }}
  }});
  map.addLayer({{
    id: 'cases-circle',
    type: 'circle',
    source: 'cases-pt',
    maxzoom: 13.1,
    layout: {{ visibility: is3D ? 'visible' : 'none' }},
    paint: {{
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 5, 13, 7],
      'circle-color': ['get', 'color'],
      'circle-stroke-width': 2,
      'circle-stroke-color': '#FFFFFF',
      'circle-opacity': 0.95
    }}
  }});

  syncOverlays();
}}

function cycleBasemap() {{
  basemapIdx = (basemapIdx + 1) % BASEMAPS.length;
  const bm = BASEMAPS[basemapIdx];
  document.getElementById('btnStyle').textContent = bm.label;
  clearWalkRoute();
  map.once('style.load', () => attachLayers(bm.id));
  map.setStyle(bm.style);
}}

map.on('load', () => {{
  attachLayers('vector');
  map.on('moveend', syncOverlays);
  ['cases-3d-body', 'cases-2d-fill', 'cases-circle', 'cases-circle-2d'].forEach(lid => {{
    map.on('mouseenter', lid, () => {{ map.getCanvas().style.cursor = 'pointer'; }});
    map.on('mouseleave', lid, () => {{ map.getCanvas().style.cursor = ''; }});
    map.on('click', lid, (e) => {{
      if (!e.features || !e.features.length) return;
      const feat = PT_DATA.features[e.features[0].properties.id];
      if (!feat) return;
      manualLocked2D = false; is3D = true;
      map.flyTo({{ center: feat.geometry.coordinates, zoom: Math.max(map.getZoom(), 15.6), pitch: 60, bearing: -18, duration: 750 }});
      updateBadge();
      openCasePopup(feat);
    }});
  }});
  map.on('zoomend', () => {{
    const z = map.getZoom();
    if (!manualLocked2D && !is3D && z >= AUTO_3D_ZOOM) {{
      setMode(true); manualLocked2D = false;
    }} else if (is3D && z < AUTO_3D_ZOOM - 1.4) {{
      setMode(false); manualLocked2D = false;
    }}
  }});
}});
</script>
</body>
</html>
"""
