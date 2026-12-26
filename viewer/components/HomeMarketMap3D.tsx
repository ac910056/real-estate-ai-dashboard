"use client";

import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { Compass, Footprints, Layers, Search, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  beautifyCleanVectorStyle,
  buildLayeredBuildingFeatures,
  CLEAN_VECTOR_STYLE_URL,
  ensureMapLibreWorker,
  NLSC_RASTER_STYLE,
  SAT_RASTER_STYLE,
} from "@/lib/map_style";
import {
  buildMrtLinesGeoJson,
  buildMrtStationsGeoJson,
  TAIPEI_MRT_STATIONS,
  type MrtStation,
} from "@/lib/taipei_mrt";
import type { MarketCase3D } from "@/lib/types";

type Props = {
  cases: MarketCase3D[];
  districtAvg: Record<string, number>;
};

type WalkRouteState = {
  caseKey: string;
  stationName: string;
  lineColor: string;
  walkMin: number;
  distanceM: number;
};

// 雙北重點重劃區多邊形（對標參考圖粉紅／藍線重劃區框與區均價浮標）
const REDEV_ZONES: Array<{
  name: string;
  district: string;
  center: [number, number];
  polygon: Array<[number, number]>;
}> = [
  {
    name: "三重二重疏洪道",
    district: "新北市三重區",
    center: [121.4745, 25.0545],
    polygon: [
      [121.4665, 25.0485],
      [121.482, 25.0485],
      [121.4828, 25.0608],
      [121.467, 25.0605],
      [121.4665, 25.0485],
    ],
  },
  {
    name: "新莊副都心・頭前",
    district: "新北市新莊區",
    center: [121.4515, 25.0558],
    polygon: [
      [121.4405, 25.049],
      [121.4628, 25.049],
      [121.4628, 25.063],
      [121.4405, 25.063],
      [121.4405, 25.049],
    ],
  },
  {
    name: "泰山塭仔圳重劃區",
    district: "新北市泰山區",
    center: [121.434, 25.048],
    polygon: [
      [121.4235, 25.037],
      [121.4435, 25.037],
      [121.4435, 25.0585],
      [121.4235, 25.0585],
      [121.4235, 25.037],
    ],
  },
  {
    name: "板橋江翠北側",
    district: "新北市板橋區",
    center: [121.4645, 25.0345],
    polygon: [
      [121.452, 25.0285],
      [121.4785, 25.0295],
      [121.478, 25.0398],
      [121.4515, 25.0385],
      [121.452, 25.0285],
    ],
  },
  {
    name: "新店央北重劃區",
    district: "新北市新店區",
    center: [121.5295, 24.9785],
    polygon: [
      [121.5235, 24.9735],
      [121.536, 24.9735],
      [121.536, 24.9838],
      [121.5235, 24.9838],
      [121.5235, 24.9735],
    ],
  },
  {
    name: "土城暫緩重劃區",
    district: "新北市土城區",
    center: [121.4465, 24.98],
    polygon: [
      [121.4385, 24.9735],
      [121.4545, 24.9735],
      [121.4545, 24.987],
      [121.4385, 24.987],
      [121.4385, 24.9735],
    ],
  },
  {
    name: "北士科重劃區",
    district: "台北市北投區",
    center: [121.511, 25.1055],
    polygon: [
      [121.503, 25.0985],
      [121.5195, 25.0985],
      [121.5195, 25.1125],
      [121.503, 25.1125],
      [121.503, 25.0985],
    ],
  },
  {
    name: "林口新市鎮",
    district: "新北市林口區",
    center: [121.372, 25.074],
    polygon: [
      [121.356, 25.064],
      [121.389, 25.064],
      [121.389, 25.084],
      [121.356, 25.084],
      [121.356, 25.064],
    ],
  },
];

function haversineM(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const R = 6371000;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLon = ((lon2 - lon1) * Math.PI) / 180;
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos((lat1 * Math.PI) / 180) *
      Math.cos((lat2 * Math.PI) / 180) *
      Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function makeBuildingRing(c: MarketCase3D): Array<[number, number]> {
  // 採修長方塔比例（對標參考圖 1 現代高層玻璃大樓，避免大塊扁盒子）
  const r = Math.min(Math.max(18 + Math.sqrt(Math.max(c.tx_count, 1)) * 0.85, 18), 26);
  const dLat = r / 111320;
  const dLon = r / (111320 * Math.max(Math.cos((c.lat * Math.PI) / 180), 0.5));
  return [
    [c.lon - dLon * 0.85, c.lat - dLat * 0.72],
    [c.lon + dLon * 0.85, c.lat - dLat * 0.72],
    [c.lon + dLon * 0.85, c.lat + dLat * 0.72],
    [c.lon - dLon * 0.85, c.lat + dLat * 0.72],
    [c.lon - dLon * 0.85, c.lat - dLat * 0.72],
  ];
}

function tierColor(tier: MarketCase3D["price_tier"]): string {
  if (tier === "high") return "#EB6E5D"; // 珊瑚紅（高於區均價）
  if (tier === "low") return "#44B987"; // 翡翠綠（低於區均價）
  return "#8699AC"; // 銀灰（無近期預售實登）
}

const BASEMAP_MODES = [
  { id: "vector", label: "極簡清透" },
  { id: "nlsc", label: "國土測繪" },
  { id: "sat", label: "衛星航照" },
] as const;

export default function HomeMarketMap3D({ cases, districtAvg }: Props) {
  const router = useRouter();
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const badgeMarkersRef = useRef<maplibregl.Marker[]>([]);
  const zoneMarkersRef = useRef<maplibregl.Marker[]>([]);
  const mrtMarkersRef = useRef<maplibregl.Marker[]>([]);
  const walkerMarkerRef = useRef<maplibregl.Marker | null>(null);
  const walkerRafRef = useRef<number>(0);
  const activeCaseRef = useRef<MarketCase3D | null>(null);

  const [selectedDist, setSelectedDist] = useState<string>("全部雙北");
  const [keyword, setKeyword] = useState("");
  const [is3D, setIs3D] = useState(true);
  const [basemapIdx, setBasemapIdx] = useState(0);
  const [styleSeq, setStyleSeq] = useState(0);
  const [walkRoute, setWalkRoute] = useState<WalkRouteState | null>(null);

  const districts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const c of cases) {
      if (c.district) counts.set(c.district, (counts.get(c.district) ?? 0) + 1);
    }
    return [
      "全部雙北",
      ...Array.from(counts.entries())
        .sort((a, b) => b[1] - a[1])
        .map(([d]) => d),
    ];
  }, [cases]);

  const filteredCases = useMemo(() => {
    const kw = keyword.trim().toLowerCase();
    return cases.filter((c) => {
      if (selectedDist !== "全部雙北" && c.district !== selectedDist) return false;
      if (
        kw &&
        !c.case_key.toLowerCase().includes(kw) &&
        !c.district.toLowerCase().includes(kw)
      ) {
        return false;
      }
      return true;
    });
  }, [cases, selectedDist, keyword]);

  const clearWalkRoute = useCallback(() => {
    cancelAnimationFrame(walkerRafRef.current);
    walkerMarkerRef.current?.remove();
    walkerMarkerRef.current = null;
    setWalkRoute(null);
    const map = mapRef.current;
    if (!map) return;
    const lineSrc = map.getSource("home-walk-line") as maplibregl.GeoJSONSource | undefined;
    const dotSrc = map.getSource("home-walk-dots") as maplibregl.GeoJSONSource | undefined;
    lineSrc?.setData({ type: "FeatureCollection", features: [] });
    dotSrc?.setData({ type: "FeatureCollection", features: [] });
  }, []);

  /**
   * 點選任一捷運站（或在建案 Popup 點「看最近捷運步行路線」）時：
   * 沿真實馬路呼叫 /api/poi?mode=route，動態逐步繪製「金黃白邊圓點步行路線示意」＋移動行人標記！
   */
  const drawWalkRouteBetween = useCallback(
    async (originCase: MarketCase3D, station: MrtStation) => {
      const map = mapRef.current;
      if (!map) return;

      cancelAnimationFrame(walkerRafRef.current);
      activeCaseRef.current = originCase;

      try {
        const res = await fetch(
          `/api/poi?mode=route&fromLat=${originCase.lat}&fromLon=${originCase.lon}&toLat=${station.lat}&toLon=${station.lon}`,
        );
        const data = (await res.json()) as {
          coordinates?: Array<[number, number]>;
          distanceM?: number;
          walkMin?: number;
        };
        const coords: Array<[number, number]> =
          Array.isArray(data.coordinates) && data.coordinates.length >= 2
            ? data.coordinates
            : [
                [originCase.lon, originCase.lat],
                [station.lon, station.lat],
              ];
        const distM =
          data.distanceM ??
          Math.round(haversineM(originCase.lat, originCase.lon, station.lat, station.lon) * 1.22);
        const walkMin = data.walkMin ?? Math.max(1, Math.round(distM / 72));

        setWalkRoute({
          caseKey: originCase.case_key,
          stationName: `${station.line} ${station.name}`,
          lineColor: station.lineColor,
          walkMin,
          distanceM: distM,
        });

        // 沿路線平均採樣圓點（做出影片裡白邊金黃圓點虛線效果！）
        const sampledDots: Array<[number, number]> = [];
        for (let i = 0; i < coords.length - 1; i++) {
          const [x1, y1] = coords[i];
          const [x2, y2] = coords[i + 1];
          const segM = haversineM(y1, x1, y2, x2);
          const steps = Math.max(1, Math.ceil(segM / 28));
          for (let s = 0; s < steps; s++) {
            const t = s / steps;
            sampledDots.push([x1 + (x2 - x1) * t, y1 + (y2 - y1) * t]);
          }
        }
        sampledDots.push(coords[coords.length - 1]);

        const lineSrc = map.getSource("home-walk-line") as maplibregl.GeoJSONSource | undefined;
        const dotSrc = map.getSource("home-walk-dots") as maplibregl.GeoJSONSource | undefined;

        const bounds = new maplibregl.LngLatBounds();
        for (const p of coords) bounds.extend(p);
        map.fitBounds(bounds, {
          padding: { top: 96, bottom: 96, left: 72, right: 72 },
          pitch: 56,
          bearing: -16,
          duration: 850,
        });

        // 建立沿步行路線走動的行人標記
        walkerMarkerRef.current?.remove();
        const wEl = document.createElement("div");
        wEl.className = "walk-live-pill";
        wEl.textContent = `🚶 走 ${walkMin} 分`;
        walkerMarkerRef.current = new maplibregl.Marker({ element: wEl, anchor: "bottom" })
          .setLngLat(coords[0])
          .addTo(map);

        // 逐步延伸路線動畫（0.8 秒畫完 + 之後行人沿路徑往返示範）
        const t0 = performance.now();
        const animate = (now: number) => {
          const dt = (now - t0) / 1000;
          const drawPct = Math.min(1, dt / 0.85);
          const dotCount = Math.max(2, Math.floor(sampledDots.length * drawPct));
          const partialDots = sampledDots.slice(0, dotCount);

          lineSrc?.setData({
            type: "Feature",
            geometry: { type: "LineString", coordinates: partialDots },
            properties: {},
          });
          dotSrc?.setData({
            type: "FeatureCollection",
            features: partialDots.map((pt) => ({
              type: "Feature",
              geometry: { type: "Point", coordinates: pt },
              properties: {},
            })),
          });

          const loopT = (dt / 6.5) % 1;
          const idx = Math.min(sampledDots.length - 1, Math.floor(loopT * sampledDots.length));
          walkerMarkerRef.current?.setLngLat(sampledDots[idx]);

          walkerRafRef.current = requestAnimationFrame(animate);
        };
        walkerRafRef.current = requestAnimationFrame(animate);
      } catch {
        // fallback ignored
      }
    },
    [],
  );

  const findNearestStation = useCallback((c: MarketCase3D): MrtStation => {
    let best = TAIPEI_MRT_STATIONS[0];
    let bestD = Infinity;
    for (const s of TAIPEI_MRT_STATIONS) {
      const d = haversineM(c.lat, c.lon, s.lat, s.lon);
      if (d < bestD) {
        bestD = d;
        best = s;
      }
    }
    return best;
  }, []);

  const findNearestCaseToStation = useCallback(
    (s: MrtStation): MarketCase3D | null => {
      const pool = filteredCases.length > 0 ? filteredCases : cases;
      if (pool.length === 0) return null;
      // 若使用者剛點過某個距離 2.5km 內的建案，優先從該建案出發；否則選離該捷運站最近的有實登建案
      if (activeCaseRef.current) {
        const dCur = haversineM(activeCaseRef.current.lat, activeCaseRef.current.lon, s.lat, s.lon);
        if (dCur <= 2500) return activeCaseRef.current;
      }
      let best: MarketCase3D | null = null;
      let bestScore = Infinity;
      for (const c of pool) {
        const d = haversineM(c.lat, c.lon, s.lat, s.lon);
        const score = d - (c.avg_unit_price ? 120 : 0);
        if (score < bestScore) {
          bestScore = score;
          best = c;
        }
      }
      return best;
    },
    [cases, filteredCases],
  );

  const openCasePopup = useCallback(
    (map: maplibregl.Map, c: MarketCase3D) => {
      activeCaseRef.current = c;
      const col = tierColor(c.price_tier);
      const nearestMrt = findNearestStation(c);
      const approxM = Math.round(haversineM(c.lat, c.lon, nearestMrt.lat, nearestMrt.lon) * 1.2);
      const approxMin = Math.max(1, Math.round(approxM / 72));

      const diffText =
        c.avg_unit_price && c.district_avg_price
          ? (() => {
              const diff = Number((c.avg_unit_price - c.district_avg_price).toFixed(1));
              return diff >= 0
                ? `<span style="color:#d9483b;font-weight:700;">高於區均價 +${diff} 萬</span>`
                : `<span style="color:#2b996b;font-weight:700;">低於區均價 ${diff} 萬</span>`;
            })()
          : `<span style="color:#64748b;">新預售案 / 行情待更新</span>`;

      const wrap = document.createElement("div");
      wrap.style.cssText = "font-family:'Noto Sans TC',sans-serif;min-width:236px;color:#0f172a;";
      wrap.innerHTML = `
        <div style="display:flex;align-items:center;gap:6px;margin-bottom:4px;">
          <span style="width:10px;height:10px;border-radius:3px;background:${col};display:inline-block;"></span>
          <strong style="font-size:15px;">${c.case_key}</strong>
        </div>
        <div style="font-size:11.5px;color:#64748b;margin-bottom:8px;">${c.district} · ${diffText}</div>
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-bottom:8px;">
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:5px;text-align:center;">
            <div style="font-size:10px;color:#64748b;">實登均價</div>
            <div style="font-size:13px;font-weight:800;color:${col};">${c.avg_unit_price ? `${c.avg_unit_price}萬` : "待更新"}</div>
          </div>
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:5px;text-align:center;">
            <div style="font-size:10px;color:#64748b;">真實樓高</div>
            <div style="font-size:13px;font-weight:800;color:#1e3a5f;">${c.floors}F</div>
          </div>
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:5px;text-align:center;">
            <div style="font-size:10px;color:#64748b;">實登筆數</div>
            <div style="font-size:13px;font-weight:800;color:#1e3a5f;">${c.tx_count}筆</div>
          </div>
        </div>
        <div style="font-size:11px;color:#475569;margin-bottom:8px;">
          🚇 最近捷運：<b>${nearestMrt.line} ${nearestMrt.name}</b>（約走 ${approxMin} 分）
        </div>
        <div style="display:flex;gap:6px;">
          <button type="button" data-act="walk" style="flex:1;border:1px solid #f59e0b;background:#fffbeb;color:#92400e;padding:7px 8px;border-radius:8px;font-size:12px;font-weight:800;cursor:pointer;">
            🚶 步行至捷運
          </button>
          <a href="/view/${encodeURIComponent(c.case_key)}" style="flex:1.15;text-align:center;text-decoration:none;background:linear-gradient(135deg,#1e3a5f,#0f172a);color:#fff;padding:7px 8px;border-radius:8px;font-size:12px;font-weight:800;">
            🏠 3D 賞屋 →
          </a>
        </div>
      `;
      const walkBtn = wrap.querySelector('[data-act="walk"]');
      walkBtn?.addEventListener("click", () => {
        void drawWalkRouteBetween(c, nearestMrt);
      });

      new maplibregl.Popup({ offset: 18, maxWidth: "305px" })
        .setLngLat([c.lon, c.lat])
        .setDOMContent(wrap)
        .addTo(map);
    },
    [drawWalkRouteBetween, findNearestStation],
  );

  // 安裝所有自訂圖層（重劃區 + 雙北捷運彩線 + 3D 三層紅綠大樓 + 金黃圓點步行路線）
  const attachOverlayLayers = useCallback(
    (map: maplibregl.Map, mode: (typeof BASEMAP_MODES)[number]["id"]) => {
      if (mode === "vector") {
        beautifyCleanVectorStyle(map);
      }

      // 1. 重劃區區塊
      const zoneFeats = REDEV_ZONES.map((z) => ({
        type: "Feature" as const,
        properties: { name: z.name, avg: districtAvg[z.district] ?? null },
        geometry: { type: "Polygon" as const, coordinates: [z.polygon] },
      }));
      if (!map.getSource("redev-zones")) {
        map.addSource("redev-zones", {
          type: "geojson",
          data: { type: "FeatureCollection", features: zoneFeats },
        });
      }
      if (!map.getLayer("redev-fill")) {
        map.addLayer({
          id: "redev-fill",
          type: "fill",
          source: "redev-zones",
          paint: { "fill-color": "#E57373", "fill-opacity": 0.08 },
        });
      }
      if (!map.getLayer("redev-line")) {
        map.addLayer({
          id: "redev-line",
          type: "line",
          source: "redev-zones",
          paint: { "line-color": "#3B82F6", "line-width": 1.8, "line-opacity": 0.72 },
        });
      }

      // 重劃區均價浮標（拉遠 zoom < 13.7 時顯示，近看自動收起不搶 3D 大樓風采）
      zoneMarkersRef.current.forEach((m) => m.remove());
      zoneMarkersRef.current = [];
      for (const z of REDEV_ZONES) {
        const avg = districtAvg[z.district];
        const el = document.createElement("div");
        el.className = "redev-zone-badge";
        el.innerHTML = `${z.name}${avg ? ` <b>${avg.toFixed(1)}</b> <small>萬/坪</small>` : ""}`;
        el.onclick = () => {
          map.flyTo({ center: z.center, zoom: 15.0, pitch: 60, bearing: -18, duration: 900 });
        };
        const mk = new maplibregl.Marker({ element: el, anchor: "bottom" })
          .setLngLat(z.center)
          .addTo(map);
        zoneMarkersRef.current.push(mk);
      }

      // 2. 雙北完整 8 條捷運彩線 + 車站小圓點
      if (!map.getSource("mrt-lines")) {
        map.addSource("mrt-lines", { type: "geojson", data: buildMrtLinesGeoJson() });
      }
      if (!map.getSource("mrt-stations")) {
        map.addSource("mrt-stations", { type: "geojson", data: buildMrtStationsGeoJson() });
      }
      if (!map.getLayer("mrt-lines-casing")) {
        map.addLayer({
          id: "mrt-lines-casing",
          type: "line",
          source: "mrt-lines",
          paint: { "line-color": "#ffffff", "line-width": 7, "line-opacity": 0.92 },
        });
      }
      if (!map.getLayer("mrt-lines-color")) {
        map.addLayer({
          id: "mrt-lines-color",
          type: "line",
          source: "mrt-lines",
          paint: { "line-color": ["get", "color"], "line-width": 3.8, "line-opacity": 0.94 },
        });
      }
      if (!map.getLayer("mrt-stations-dot")) {
        map.addLayer({
          id: "mrt-stations-dot",
          type: "circle",
          source: "mrt-stations",
          paint: {
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 11, 3.5, 15, 6],
            "circle-color": "#ffffff",
            "circle-stroke-color": ["get", "color"],
            "circle-stroke-width": 2.6,
          },
        });
      }

      // 3. 金黃白邊圓點步行路線示意圖層（點擊捷運站立刻呈現！）
      if (!map.getSource("home-walk-line")) {
        map.addSource("home-walk-line", {
          type: "geojson",
          data: { type: "FeatureCollection", features: [] },
        });
      }
      if (!map.getSource("home-walk-dots")) {
        map.addSource("home-walk-dots", {
          type: "geojson",
          data: { type: "FeatureCollection", features: [] },
        });
      }
      if (!map.getLayer("home-walk-casing")) {
        map.addLayer({
          id: "home-walk-casing",
          type: "line",
          source: "home-walk-line",
          paint: { "line-color": "#ffffff", "line-width": 9, "line-opacity": 0.9 },
        });
      }
      if (!map.getLayer("home-walk-core")) {
        map.addLayer({
          id: "home-walk-core",
          type: "line",
          source: "home-walk-line",
          paint: {
            "line-color": "#F59E0B",
            "line-width": 4,
            "line-dasharray": [1.2, 1.2],
          },
        });
      }
      if (!map.getLayer("home-walk-dots-layer")) {
        map.addLayer({
          id: "home-walk-dots-layer",
          type: "circle",
          source: "home-walk-dots",
          paint: {
            "circle-radius": 4.4,
            "circle-color": "#FBBF24",
            "circle-stroke-color": "#FFFFFF",
            "circle-stroke-width": 2.2,
          },
        });
      }

      // 4. 真正 100% 清晰可見的 3D 三層玻璃立體大樓（主體 + 白色玻璃腰帶 + 頂冠）
      if (!map.getSource("market-bodies")) {
        map.addSource("market-bodies", {
          type: "geojson",
          data: { type: "FeatureCollection", features: [] },
        });
      }
      if (!map.getSource("market-bands")) {
        map.addSource("market-bands", {
          type: "geojson",
          data: { type: "FeatureCollection", features: [] },
        });
      }
      if (!map.getSource("market-roofs")) {
        map.addSource("market-roofs", {
          type: "geojson",
          data: { type: "FeatureCollection", features: [] },
        });
      }
      if (!map.getSource("market-pts")) {
        map.addSource("market-pts", {
          type: "geojson",
          data: { type: "FeatureCollection", features: [] },
        });
      }

      if (!map.getLayer("market-3d-body")) {
        map.addLayer({
          id: "market-3d-body",
          type: "fill-extrusion",
          source: "market-bodies",
          paint: {
            "fill-extrusion-color": ["get", "color"],
            "fill-extrusion-height": ["get", "height_m"],
            "fill-extrusion-base": 0,
            "fill-extrusion-opacity": 0.91,
            "fill-extrusion-vertical-gradient": true,
          },
        });
      }
      if (!map.getLayer("market-3d-bands")) {
        map.addLayer({
          id: "market-3d-bands",
          type: "fill-extrusion",
          source: "market-bands",
          minzoom: 13.4,
          paint: {
            "fill-extrusion-color": "#FFFFFF",
            "fill-extrusion-base": ["get", "base_m"],
            "fill-extrusion-height": ["get", "height_m"],
            "fill-extrusion-opacity": 0.42,
          },
        });
      }
      if (!map.getLayer("market-3d-roof")) {
        map.addLayer({
          id: "market-3d-roof",
          type: "fill-extrusion",
          source: "market-roofs",
          minzoom: 13.2,
          paint: {
            "fill-extrusion-color": "#F8FAFC",
            "fill-extrusion-base": ["get", "base_m"],
            "fill-extrusion-height": ["get", "height_m"],
            "fill-extrusion-opacity": 0.78,
          },
        });
      }
      if (!map.getLayer("market-dots")) {
        map.addLayer({
          id: "market-dots",
          type: "circle",
          source: "market-pts",
          maxzoom: 13.1,
          paint: {
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 10, 4.5, 13, 6.5],
            "circle-color": ["get", "color"],
            "circle-stroke-color": "#ffffff",
            "circle-stroke-width": 1.8,
            "circle-opacity": 0.95,
          },
        });
      }

      setStyleSeq((n) => n + 1);
    },
    [districtAvg],
  );

  // 初始化 MapLibre GL 3D 向量大地圖
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    ensureMapLibreWorker();

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: CLEAN_VECTOR_STYLE_URL,
      center: [121.4745, 25.0545], // 開頁直擊三重二重疏洪道・新莊副都心 3D 紅綠大樓群
      zoom: 14.35,
      pitch: 60,
      bearing: -18,
      canvasContextAttributes: { antialias: true, preserveDrawingBuffer: true },
      maxPitch: 74,
    });

    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");

    let initialAttached = false;
    const onInitialReady = () => {
      if (initialAttached) return;
      initialAttached = true;
      attachOverlayLayers(map, "vector");
    };
    map.once("style.load", onInitialReady);
    map.once("load", onInitialReady);

    map.on("click", "market-3d-body", (e) => {
      const feat = e.features?.[0];
      if (!feat) return;
      const ck = String(feat.properties?.case_key ?? "");
      const hit = cases.find((x) => x.case_key === ck);
      if (hit) {
        map.flyTo({
          center: [hit.lon, hit.lat],
          zoom: Math.max(map.getZoom(), 15.6),
          pitch: 62,
          duration: 700,
        });
        openCasePopup(map, hit);
      }
    });

    map.on("click", "market-dots", (e) => {
      const feat = e.features?.[0];
      if (!feat) return;
      const ck = String(feat.properties?.case_key ?? "");
      const hit = cases.find((x) => x.case_key === ck);
      if (hit) {
        map.flyTo({ center: [hit.lon, hit.lat], zoom: 15.5, pitch: 60, duration: 750 });
        openCasePopup(map, hit);
      }
    });

    map.on("click", "mrt-stations-dot", (e) => {
      const feat = e.features?.[0];
      if (!feat) return;
      const sName = String(feat.properties?.name ?? "");
      const st = TAIPEI_MRT_STATIONS.find((x) => x.name === sName);
      if (!st) return;
      const origin = findNearestCaseToStation(st);
      if (origin) void drawWalkRouteBetween(origin, st);
    });

    ["market-3d-body", "market-dots", "mrt-stations-dot"].forEach((lid) => {
      map.on("mouseenter", lid, () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", lid, () => {
        map.getCanvas().style.cursor = "";
      });
    });

    mapRef.current = map;
    return () => {
      cancelAnimationFrame(walkerRafRef.current);
      badgeMarkersRef.current.forEach((m) => m.remove());
      zoneMarkersRef.current.forEach((m) => m.remove());
      mrtMarkersRef.current.forEach((m) => m.remove());
      walkerMarkerRef.current?.remove();
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 寫入 1,485 棟三層 3D 玻璃大樓 + 動態渲染視窗內紅綠價格牌與可點擊捷運站膠囊
  useEffect(() => {
    const map = mapRef.current;
    if (!map || styleSeq === 0) return;

    const bodySrc = map.getSource("market-bodies") as maplibregl.GeoJSONSource | undefined;
    const bandSrc = map.getSource("market-bands") as maplibregl.GeoJSONSource | undefined;
    const roofSrc = map.getSource("market-roofs") as maplibregl.GeoJSONSource | undefined;
    const ptSrc = map.getSource("market-pts") as maplibregl.GeoJSONSource | undefined;
    if (!bodySrc || !bandSrc || !roofSrc || !ptSrc) return;

    const layered = buildLayeredBuildingFeatures(
      filteredCases.map((c) => ({
        case_key: c.case_key,
        ring: makeBuildingRing(c),
        floors: c.floors,
        price_tier: c.price_tier,
        color: tierColor(c.price_tier),
      })),
    );
    bodySrc.setData(layered.bodies);
    bandSrc.setData(layered.bands);
    roofSrc.setData(layered.roofs);

    ptSrc.setData({
      type: "FeatureCollection",
      features: filteredCases.map((c) => ({
        type: "Feature",
        geometry: { type: "Point", coordinates: [c.lon, c.lat] },
        properties: { case_key: c.case_key, color: tierColor(c.price_tier) },
      })),
    });

    const syncViewportOverlays = () => {
      const z = map.getZoom();
      const bounds = map.getBounds();

      // 重劃區均價標記只在拉遠總覽顯示，拉近看 3D 大樓時收起避免遮擋
      const showZones = z < 13.85;
      zoneMarkersRef.current.forEach((mk) => {
        mk.getElement().style.display = showZones ? "inline-flex" : "none";
      });

      // 1) 視窗內紅／綠／灰圓角行情價格牌（帶樓頂空心圓點 ○）
      badgeMarkersRef.current.forEach((m) => m.remove());
      badgeMarkersRef.current = [];
      if (z >= 12.6 || filteredCases.length <= 20) {
        const inView = filteredCases
          .filter((c) => bounds.contains([c.lon, c.lat]))
          .slice(0, z >= 14.4 ? 22 : 14);
        for (const c of inView) {
          const el = document.createElement("button");
          el.type = "button";
          el.className = `mkt-badge mkt-${c.price_tier}`;
          el.innerHTML = c.avg_unit_price
            ? `<div class="mkt-badge-pill"><span>${c.case_key}</span><b>${c.avg_unit_price.toFixed(1)}</b><small>萬/坪</small></div><i class="mkt-badge-dot"></i>`
            : `<div class="mkt-badge-pill"><span>${c.case_key}</span><small>新預售案</small></div><i class="mkt-badge-dot"></i>`;
          el.onclick = (ev) => {
            ev.stopPropagation();
            if (map.getZoom() >= 15.6 && activeCaseRef.current?.case_key === c.case_key) {
              router.push(`/view/${encodeURIComponent(c.case_key)}`);
            } else {
              map.flyTo({
                center: [c.lon, c.lat],
                zoom: Math.max(map.getZoom(), 15.6),
                pitch: 62,
                bearing: -18,
                duration: 750,
              });
              openCasePopup(map, c);
            }
          };
          const mk = new maplibregl.Marker({ element: el, anchor: "bottom", offset: [0, -14] })
            .setLngLat([c.lon, c.lat])
            .addTo(map);
          badgeMarkersRef.current.push(mk);
        }
      }

      // 2) 視窗內可點擊彩色捷運站牌（像參考圖的 🚇 A2 三重 — 點一下馬上畫出走路路線示意！）
      mrtMarkersRef.current.forEach((m) => m.remove());
      mrtMarkersRef.current = [];
      if (z >= 12.8) {
        const visibleMrts = TAIPEI_MRT_STATIONS.filter((s) =>
          bounds.contains([s.lon, s.lat]),
        ).slice(0, 14);
        for (const st of visibleMrts) {
          const el = document.createElement("button");
          el.type = "button";
          el.className = "mrt-station-pill";
          el.style.borderColor = st.lineColor;
          el.innerHTML = `<span class="mrt-code" style="background:${st.lineColor}">${st.code}</span><span>${st.name.replace(/站$/, "")}</span>`;
          el.title = `點擊查看步行至「${st.line} ${st.name}」路線示意`;
          el.onclick = (ev) => {
            ev.stopPropagation();
            const origin = findNearestCaseToStation(st);
            if (origin) void drawWalkRouteBetween(origin, st);
          };
          const mk = new maplibregl.Marker({ element: el, anchor: "center" })
            .setLngLat([st.lon, st.lat])
            .addTo(map);
          mrtMarkersRef.current.push(mk);
        }
      }
    };

    syncViewportOverlays();
    map.on("moveend", syncViewportOverlays);

    // 篩選行政區或搜尋建案時自動飛過去
    if ((selectedDist !== "全部雙北" || keyword.trim().length >= 2) && filteredCases.length > 0) {
      if (filteredCases.length === 1) {
        map.flyTo({
          center: [filteredCases[0].lon, filteredCases[0].lat],
          zoom: 15.8,
          pitch: 62,
          duration: 850,
        });
      } else {
        const top = filteredCases.slice(0, 15);
        const avgLon = top.reduce((s, x) => s + x.lon, 0) / top.length;
        const avgLat = top.reduce((s, x) => s + x.lat, 0) / top.length;
        map.flyTo({ center: [avgLon, avgLat], zoom: 14.3, pitch: 60, duration: 850 });
      }
    }

    return () => {
      map.off("moveend", syncViewportOverlays);
    };
  }, [
    styleSeq,
    filteredCases,
    selectedDist,
    keyword,
    router,
    openCasePopup,
    findNearestCaseToStation,
    drawWalkRouteBetween,
  ]);

  const toggle3D = () => {
    const map = mapRef.current;
    if (!map) return;
    const next = !is3D;
    setIs3D(next);
    map.easeTo({ pitch: next ? 60 : 0, bearing: next ? -18 : 0, duration: 650 });
  };

  const cycleBasemap = () => {
    const map = mapRef.current;
    if (!map) return;
    const nextIdx = (basemapIdx + 1) % BASEMAP_MODES.length;
    const nextMode = BASEMAP_MODES[nextIdx].id;
    setBasemapIdx(nextIdx);
    clearWalkRoute();
    const targetStyle =
      nextMode === "vector"
        ? CLEAN_VECTOR_STYLE_URL
        : nextMode === "nlsc"
        ? NLSC_RASTER_STYLE
        : SAT_RASTER_STYLE;
    map.once("style.load", () => {
      attachOverlayLayers(map, nextMode);
    });
    map.setStyle(targetStyle);
  };

  return (
    <section className="home-map-wrap">
      <div className="home-map-toolbar">
        <div className="home-map-search">
          <Search size={15} />
          <input
            type="text"
            placeholder="搜尋雙北建案名稱或行政區（如：義泰信、新濠漾、三重）"
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
          />
        </div>
        <select
          className="home-map-select"
          value={selectedDist}
          onChange={(e) => setSelectedDist(e.target.value)}
          aria-label="選擇行政區"
        >
          {districts.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </select>
        <div className="home-map-count">
          已建置 <b>{filteredCases.length}</b> 棟 3D 實登大樓 · 點任一捷運站看步行路線
        </div>
      </div>

      <div className="home-map-stage">
        <div ref={containerRef} className="home-map-canvas" />

        <div className="home-map-fabs">
          <button type="button" onClick={toggle3D}>
            <Compass size={14} />
            {is3D ? "3D 視角" : "2D 平面"}
          </button>
          <button type="button" onClick={cycleBasemap}>
            <Layers size={14} />
            {BASEMAP_MODES[basemapIdx].label}
          </button>
        </div>

        {/* 點擊捷運站後彈出的真實街道步行路線示意卡片 */}
        {walkRoute ? (
          <div className="home-walk-banner">
            <div className="home-walk-info">
              <div className="home-walk-title">
                <Footprints size={15} />
                <span>
                  {walkRoute.caseKey} ➔ {walkRoute.stationName}
                </span>
              </div>
              <div className="home-walk-sub">
                步行約 <b>{walkRoute.walkMin} 分鐘</b>（{walkRoute.distanceM.toLocaleString()} 公尺）· 依真實街道導航繪製
              </div>
            </div>
            <div className="home-walk-actions">
              <button
                type="button"
                className="home-walk-go"
                onClick={() => router.push(`/view/${encodeURIComponent(walkRoute.caseKey)}`)}
              >
                進入 3D 賞屋 →
              </button>
              <button
                type="button"
                className="home-walk-close"
                onClick={clearWalkRoute}
                aria-label="關閉步行路線"
              >
                <X size={14} />
              </button>
            </div>
          </div>
        ) : null}

        {/* 左下角：對標參考圖的「低於區均價 ━━━ 高於區均價」紅綠漸層色條圖例 */}
        <div className="mkt-legend">
          <span>低於區均價</span>
          <i className="mkt-legend-bar" />
          <span>高於區均價</span>
          <span className="mkt-legend-sep">｜</span>
          <span className="mkt-legend-gray">■ 無近期實登</span>
          <span className="mkt-legend-sep">｜</span>
          <span className="mkt-legend-gray">🚇 點捷運站看走路路線</span>
        </div>
      </div>
    </section>
  );
}
