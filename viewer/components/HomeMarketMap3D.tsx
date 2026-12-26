"use client";

import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import {
  Building2,
  Compass,
  Footprints,
  Layers,
  Map as MapIcon,
  Maximize2,
  Minimize2,
  ReceiptText,
  Search,
  X,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  applyMapDimensionMode,
  beautifyCleanVectorStyle,
  buildLayeredBuildingFeatures,
  CLEAN_VECTOR_STYLE_URL,
  ensureMapLibreWorker,
  NLSC_RASTER_STYLE,
  SAT_RASTER_STYLE,
} from "@/lib/map_style";
import { findRedevZoneForPoint, pointInRing, REDEV_ZONES } from "@/lib/redev_zones";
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
  availableYears?: string[];
};

type WalkRouteState = {
  caseKey: string;
  targetName: string;
  targetIcon: string;
  lineColor: string;
  walkMin: number;
  distanceM: number;
};

type NearestAmenity = {
  key: "park" | "hospital" | "elementary" | "junior" | "pxmart" | "seven11";
  label: string;
  icon: string;
  color: string;
  name: string;
  lat: number;
  lon: number;
  distanceM: number;
  walkMin: number;
};

type CaseDetailPayload = {
  year: string;
  dealType: string;
  basic: {
    case_key: string;
    district: string;
    builder: string | null;
    architect: string | null;
    contractor: string | null;
    site_area_ping: string | null;
    floors: string | null;
    total_units: string | null;
    public_ratio: string | null;
    completion_date: string | null;
    license_no: string | null;
    land_no: string | null;
    structure: string | null;
    zoning: string | null;
    address: string | null;
    geo_source_label: string;
    redev_zone_name: string | null;
    redev_zone_color: string | null;
  };
  summary: {
    tx_count: number;
    avg_unit_price: number | null;
    min_unit_price: number | null;
    max_unit_price: number | null;
    avg_total_wan: number | null;
    avg_area_ping: number | null;
    layout_stats: Array<{ label: string; count: number; pct: number }>;
    recent_date: string | null;
  };
  transactions: Array<{
    deal_type: string;
    tx_date: string;
    floor: string;
    total_floors: string;
    area_ping: number | null;
    total_price_wan: number | null;
    net_unit_price: number | null;
    layout: string;
    unit_no: string;
  }>;
};

type DealTypeFilter = "presale" | "existing" | "all";

const HOME_3D_LAYERS = ["market-3d-body", "market-3d-bands", "market-3d-roof"];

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
  const r = Math.min(Math.max(18 + Math.sqrt(Math.max(c.tx_count, 1)) * 0.75, 18), 25);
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
  if (tier === "high") return "#EB6E5D";
  if (tier === "low") return "#44B987";
  return "#8699AC";
}

const BASEMAP_MODES = [
  { id: "vector", label: "極簡清透" },
  { id: "nlsc", label: "國土測繪" },
  { id: "sat", label: "衛星航照" },
] as const;

export default function HomeMarketMap3D({
  cases: initialCases,
  districtAvg: initialDistrictAvg,
  availableYears = ["115", "114"],
}: Props) {
  const router = useRouter();
  const wrapRef = useRef<HTMLElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const badgeMarkersRef = useRef<maplibregl.Marker[]>([]);
  const zoneMarkersRef = useRef<maplibregl.Marker[]>([]);
  const mrtMarkersRef = useRef<maplibregl.Marker[]>([]);
  const targetMarkerRef = useRef<maplibregl.Marker | null>(null);
  const walkerMarkerRef = useRef<maplibregl.Marker | null>(null);
  const walkerRafRef = useRef<number>(0);
  const is3DRef = useRef<boolean>(true);
  const showZonesRef = useRef<boolean>(true);
  const casesRef = useRef<MarketCase3D[]>(initialCases);
  const activeCaseRef = useRef<MarketCase3D | null>(null);

  const [cases, setCases] = useState<MarketCase3D[]>(initialCases);
  const [districtAvg, setDistrictAvg] = useState<Record<string, number>>(initialDistrictAvg);
  const [selectedYear, setSelectedYear] = useState<string>("all");
  const [selectedDealType, setSelectedDealType] = useState<DealTypeFilter>("presale");
  const [loadingMarket, setLoadingMarket] = useState<boolean>(false);

  const [selectedDist, setSelectedDist] = useState<string>("全部雙北");
  const [keyword, setKeyword] = useState("");
  const [is3D, setIs3D] = useState(true);
  const [showZones, setShowZones] = useState(true);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [basemapIdx, setBasemapIdx] = useState(0);
  const [styleSeq, setStyleSeq] = useState(0);
  const [walkRoute, setWalkRoute] = useState<WalkRouteState | null>(null);

  // 左側建案基本資料＋實價登錄＋周邊六大生活機能抽屜
  const [drawerCase, setDrawerCase] = useState<MarketCase3D | null>(null);
  const [drawerTab, setDrawerTab] = useState<"lvr" | "basic">("lvr");
  const [drawerDetail, setDrawerDetail] = useState<CaseDetailPayload | null>(null);
  const [drawerLoading, setDrawerLoading] = useState<boolean>(false);
  const [nearestAmenities, setNearestAmenities] = useState<NearestAmenity[]>([]);
  const [amenitiesLoading, setAmenitiesLoading] = useState<boolean>(false);
  const [activeAmenityKey, setActiveAmenityKey] = useState<string | null>(null);

  useEffect(() => {
    casesRef.current = cases;
  }, [cases]);

  useEffect(() => {
    is3DRef.current = is3D;
  }, [is3D]);

  useEffect(() => {
    showZonesRef.current = showZones;
  }, [showZones]);

  // 依據真實重劃區多邊形內建案動態計算各分區專屬均價（如江翠北 AB/C/DEF/G 各自獨立計算！）
  const zoneStats = useMemo(() => {
    const map = new Map<string, { avg: number | null; caseCount: number }>();
    for (const z of REDEV_ZONES) {
      let sum = 0;
      let cnt = 0;
      let caseCount = 0;
      for (const c of cases) {
        if (pointInRing(c.lon, c.lat, z.ring)) {
          caseCount += 1;
          if (c.avg_unit_price && c.tx_count > 0) {
            sum += c.avg_unit_price * c.tx_count;
            cnt += c.tx_count;
          }
        }
      }
      map.set(z.id, {
        avg: cnt > 0 ? Number((sum / cnt).toFixed(1)) : (districtAvg[z.district] ?? null),
        caseCount,
      });
    }
    return map;
  }, [cases, districtAvg]);

  // 切換年份或交易類型（預售屋 / 成屋 / 全部）
  const reloadMarket = useCallback(async (yr: string, dt: DealTypeFilter) => {
    setSelectedYear(yr);
    setSelectedDealType(dt);
    setLoadingMarket(true);
    try {
      const res = await fetch(
        `/api/market?year=${encodeURIComponent(yr)}&dealType=${encodeURIComponent(dt)}`,
      );
      if (res.ok) {
        const data = (await res.json()) as {
          cases: MarketCase3D[];
          districtAvg: Record<string, number>;
        };
        setCases(data.cases);
        setDistrictAvg(data.districtAvg);
        if (activeCaseRef.current) {
          const refreshed = data.cases.find((x) => x.case_key === activeCaseRef.current?.case_key);
          if (refreshed) {
            activeCaseRef.current = refreshed;
            setDrawerCase(refreshed);
          }
        }
      }
    } finally {
      setLoadingMarket(false);
    }
  }, []);

  // 當抽屜開啟、年份或交易類型切換時，載入建案明細
  useEffect(() => {
    if (!drawerCase) {
      setDrawerDetail(null);
      return;
    }
    let cancelled = false;
    setDrawerLoading(true);
    fetch(
      `/api/case-detail?caseKey=${encodeURIComponent(drawerCase.case_key)}&year=${encodeURIComponent(selectedYear)}&dealType=${encodeURIComponent(selectedDealType)}`,
    )
      .then((r) => (r.ok ? r.json() : null))
      .then((data: CaseDetailPayload | null) => {
        if (!cancelled && data) setDrawerDetail(data);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setDrawerLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [drawerCase?.case_key, selectedYear, selectedDealType]);

  // 當選中建案改變時，即時抓取周邊最近 6 大生活機能（公園 / 醫院 / 國小 / 國中 / 全聯 / 7-11）
  useEffect(() => {
    if (!drawerCase) {
      setNearestAmenities([]);
      setActiveAmenityKey(null);
      return;
    }
    let cancelled = false;
    setAmenitiesLoading(true);
    setActiveAmenityKey(null);
    fetch(`/api/poi?mode=nearest&lat=${drawerCase.lat}&lon=${drawerCase.lon}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data: { items?: NearestAmenity[] } | null) => {
        if (!cancelled && data?.items) setNearestAmenities(data.items);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setAmenitiesLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [drawerCase?.case_key, drawerCase?.lat, drawerCase?.lon]);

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

  const totalTxInView = useMemo(
    () => filteredCases.reduce((sum, c) => sum + c.tx_count, 0),
    [filteredCases],
  );

  const clearWalkRoute = useCallback(() => {
    cancelAnimationFrame(walkerRafRef.current);
    walkerMarkerRef.current?.remove();
    walkerMarkerRef.current = null;
    targetMarkerRef.current?.remove();
    targetMarkerRef.current = null;
    setWalkRoute(null);
    setActiveAmenityKey(null);
    const map = mapRef.current;
    if (!map) return;
    const lineSrc = map.getSource("home-walk-line") as maplibregl.GeoJSONSource | undefined;
    const dotSrc = map.getSource("home-walk-dots") as maplibregl.GeoJSONSource | undefined;
    lineSrc?.setData({ type: "FeatureCollection", features: [] });
    dotSrc?.setData({ type: "FeatureCollection", features: [] });
  }, []);

  /** 通用真實行人步行路線（支援捷運站 ＋ 公園 / 醫院 / 國小 / 國中 / 全聯 / 7-11） */
  const drawWalkRouteToTarget = useCallback(
    async (
      originCase: MarketCase3D,
      target: { name: string; lat: number; lon: number; color: string; icon?: string; key?: string },
    ) => {
      const map = mapRef.current;
      if (!map) return;

      cancelAnimationFrame(walkerRafRef.current);
      activeCaseRef.current = originCase;
      setActiveAmenityKey(target.key ?? null);

      try {
        const res = await fetch(
          `/api/poi?mode=route&fromLat=${originCase.lat}&fromLon=${originCase.lon}&toLat=${target.lat}&toLon=${target.lon}`,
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
                [target.lon, target.lat],
              ];
        const distM =
          data.distanceM ??
          Math.round(haversineM(originCase.lat, originCase.lon, target.lat, target.lon) * 1.18);
        const walkMin = data.walkMin ?? Math.max(1, Math.round(distM / 74));

        setWalkRoute({
          caseKey: originCase.case_key,
          targetName: target.name,
          targetIcon: target.icon ?? "🚇",
          lineColor: target.color,
          walkMin,
          distanceM: distM,
        });

        // 在目的地放上醒目標記（尤其公園／醫院／學校／全聯／7-11）
        targetMarkerRef.current?.remove();
        const tEl = document.createElement("div");
        tEl.className = "walk-target-pill";
        tEl.style.borderColor = target.color;
        tEl.innerHTML = `<span>${target.icon ?? "📍"}</span><b>${target.name}</b>`;
        targetMarkerRef.current = new maplibregl.Marker({ element: tEl, anchor: "bottom", offset: [0, -6] })
          .setLngLat([target.lon, target.lat])
          .addTo(map);

        const sampledDots: Array<[number, number]> = [];
        for (let i = 0; i < coords.length - 1; i++) {
          const [x1, y1] = coords[i];
          const [x2, y2] = coords[i + 1];
          const segM = haversineM(y1, x1, y2, x2);
          const steps = Math.max(1, Math.ceil(segM / 26));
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
        const leftPad = activeCaseRef.current ? 380 : 72;
        map.fitBounds(bounds, {
          padding: { top: 96, bottom: 96, left: leftPad, right: 72 },
          pitch: is3DRef.current ? 54 : 0,
          bearing: is3DRef.current ? -14 : 0,
          duration: 820,
        });

        walkerMarkerRef.current?.remove();
        const wEl = document.createElement("div");
        wEl.className = "walk-live-pill";
        wEl.textContent = `🚶 走 ${walkMin} 分`;
        walkerMarkerRef.current = new maplibregl.Marker({ element: wEl, anchor: "bottom" })
          .setLngLat(coords[0])
          .addTo(map);

        const t0 = performance.now();
        const animate = (now: number) => {
          const dt = (now - t0) / 1000;
          const drawPct = Math.min(1, dt / 0.8);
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
        // ignore
      }
    },
    [],
  );

  const drawWalkRouteBetween = useCallback(
    (originCase: MarketCase3D, station: MrtStation) =>
      drawWalkRouteToTarget(originCase, {
        name: `${station.line} ${station.name}`,
        lat: station.lat,
        lon: station.lon,
        color: station.lineColor,
        icon: "🚇",
        key: `mrt_${station.code}`,
      }),
    [drawWalkRouteToTarget],
  );

  const findNearestStations = useCallback(
    (c: MarketCase3D, count = 2): Array<{ st: MrtStation; distM: number }> => {
      const sorted = TAIPEI_MRT_STATIONS.map((st) => ({
        st,
        distM: Math.round(haversineM(c.lat, c.lon, st.lat, st.lon)),
      })).sort((a, b) => a.distM - b.distM);

      const out: Array<{ st: MrtStation; distM: number }> = [];
      const seen = new Set<string>();
      for (const item of sorted) {
        const k = `${item.st.code}_${item.st.name}`;
        if (seen.has(k)) continue;
        seen.add(k);
        out.push(item);
        if (out.length >= count) break;
      }
      return out;
    },
    [],
  );

  const findNearestCaseToStation = useCallback(
    (s: MrtStation): MarketCase3D | null => {
      const pool = filteredCases.length > 0 ? filteredCases : cases;
      if (pool.length === 0) return null;
      if (activeCaseRef.current) {
        const dCur = haversineM(activeCaseRef.current.lat, activeCaseRef.current.lon, s.lat, s.lon);
        if (dCur <= 2800) return activeCaseRef.current;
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

  const selectCaseOnMap = useCallback((map: maplibregl.Map, c: MarketCase3D) => {
    activeCaseRef.current = c;
    setDrawerCase(c);
    map.flyTo({
      center: [c.lon, c.lat],
      zoom: Math.max(map.getZoom(), 15.5),
      pitch: is3DRef.current ? 60 : 0,
      bearing: is3DRef.current ? -18 : 0,
      padding: { left: 320, right: 20, top: 20, bottom: 20 },
      duration: 720,
    });
  }, []);

  const attachOverlayLayers = useCallback(
    (map: maplibregl.Map, mode: (typeof BASEMAP_MODES)[number]["id"]) => {
      if (mode === "vector") {
        beautifyCleanVectorStyle(map);
      }

      // 1. 15 個真實道路邊界重劃區／細分區（含江翠北 AB / C / DEF / G、獨立副都心與頭前、二重左／右岸）
      const zoneFeats = REDEV_ZONES.map((z) => ({
        type: "Feature" as const,
        properties: { id: z.id, name: z.name, color: z.color },
        geometry: { type: "Polygon" as const, coordinates: [z.ring] },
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
          layout: { visibility: showZonesRef.current ? "visible" : "none" },
          paint: {
            "fill-color": ["get", "color"],
            "fill-opacity": 0.12,
          },
        });
      }
      if (!map.getLayer("redev-line")) {
        map.addLayer({
          id: "redev-line",
          type: "line",
          source: "redev-zones",
          layout: { visibility: showZonesRef.current ? "visible" : "none" },
          paint: {
            "line-color": ["get", "color"],
            "line-width": ["interpolate", ["linear"], ["zoom"], 11, 1.5, 14, 2.5],
            "line-dasharray": [3, 1.5],
            "line-opacity": 0.88,
          },
        });
      }

      zoneMarkersRef.current.forEach((m) => m.remove());
      zoneMarkersRef.current = [];
      for (const z of REDEV_ZONES) {
        const st = zoneStats.get(z.id);
        const avg = st?.avg ?? districtAvg[z.district];
        const el = document.createElement("div");
        el.className = "redev-zone-badge";
        el.style.borderColor = z.color;
        el.style.color = "#0f172a";
        el.title = z.desc;
        el.innerHTML = `<i class="redev-zone-dot" style="background:${z.color}"></i><span>${z.name}</span>${avg ? ` <b>${avg.toFixed(1)}</b><small>萬</small>` : ""}`;
        el.onclick = () => {
          map.flyTo({
            center: z.center,
            zoom: z.zoom,
            pitch: is3DRef.current ? 58 : 0,
            bearing: is3DRef.current ? -16 : 0,
            duration: 880,
          });
        };
        const mk = new maplibregl.Marker({ element: el, anchor: "center" })
          .setLngLat(z.center)
          .addTo(map);
        zoneMarkersRef.current.push(mk);
      }

      // 2. 精準校準的雙北 8 條捷運彩線 + 車站圓點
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

      // 3. 金黃白邊圓點真實行人步行路線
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

      // 4. 三層 3D 玻璃立體大樓（3D 模式顯示）+ 純 2D 平面基地色塊與圓點（2D 模式顯示）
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

      if (!map.getLayer("market-2d-fill")) {
        map.addLayer({
          id: "market-2d-fill",
          type: "fill",
          source: "market-bodies",
          layout: { visibility: is3DRef.current ? "none" : "visible" },
          paint: {
            "fill-color": ["get", "color"],
            "fill-opacity": 0.42,
            "fill-outline-color": ["get", "color"],
          },
        });
      }
      if (!map.getLayer("market-3d-body")) {
        map.addLayer({
          id: "market-3d-body",
          type: "fill-extrusion",
          source: "market-bodies",
          layout: { visibility: is3DRef.current ? "visible" : "none" },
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
          layout: { visibility: is3DRef.current ? "visible" : "none" },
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
          layout: { visibility: is3DRef.current ? "visible" : "none" },
          paint: {
            "fill-extrusion-color": "#F8FAFC",
            "fill-extrusion-base": ["get", "base_m"],
            "fill-extrusion-height": ["get", "height_m"],
            "fill-extrusion-opacity": 0.78,
          },
        });
      }
      if (!map.getLayer("market-dots-2d")) {
        map.addLayer({
          id: "market-dots-2d",
          type: "circle",
          source: "market-pts",
          layout: { visibility: is3DRef.current ? "none" : "visible" },
          paint: {
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 10, 4.5, 14, 7, 16, 9],
            "circle-color": ["get", "color"],
            "circle-stroke-color": "#ffffff",
            "circle-stroke-width": 2.2,
            "circle-opacity": 0.96,
          },
        });
      }
      if (!map.getLayer("market-dots")) {
        map.addLayer({
          id: "market-dots",
          type: "circle",
          source: "market-pts",
          maxzoom: 13.1,
          layout: { visibility: is3DRef.current ? "visible" : "none" },
          paint: {
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 10, 4.5, 13, 6.5],
            "circle-color": ["get", "color"],
            "circle-stroke-color": "#ffffff",
            "circle-stroke-width": 1.8,
            "circle-opacity": 0.95,
          },
        });
      }

      applyMapDimensionMode(map, is3DRef.current, HOME_3D_LAYERS, ["market-2d-fill", "market-dots-2d"]);
      setStyleSeq((n) => n + 1);
    },
    [districtAvg, zoneStats],
  );

  // 初始化地圖
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    ensureMapLibreWorker();

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: CLEAN_VECTOR_STYLE_URL,
      center: [121.4725, 25.0345],
      zoom: 13.8,
      pitch: 56,
      bearing: -16,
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

    const onCaseLayerClick = (e: maplibregl.MapLayerMouseEvent) => {
      const feat = e.features?.[0];
      if (!feat) return;
      const ck = String(feat.properties?.case_key ?? "");
      const hit = casesRef.current.find((x) => x.case_key === ck);
      if (hit) selectCaseOnMap(map, hit);
    };

    map.on("click", "market-3d-body", onCaseLayerClick);
    map.on("click", "market-2d-fill", onCaseLayerClick);
    map.on("click", "market-dots", onCaseLayerClick);
    map.on("click", "market-dots-2d", onCaseLayerClick);

    map.on("click", "mrt-stations-dot", (e) => {
      const feat = e.features?.[0];
      if (!feat) return;
      const sName = String(feat.properties?.name ?? "");
      const st = TAIPEI_MRT_STATIONS.find((x) => x.name === sName);
      if (!st) return;
      const origin = findNearestCaseToStation(st);
      if (origin) void drawWalkRouteBetween(origin, st);
    });

    ["market-3d-body", "market-2d-fill", "market-dots", "market-dots-2d", "mrt-stations-dot"].forEach(
      (lid) => {
        map.on("mouseenter", lid, () => {
          map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", lid, () => {
          map.getCanvas().style.cursor = "";
        });
      },
    );

    mapRef.current = map;
    return () => {
      cancelAnimationFrame(walkerRafRef.current);
      badgeMarkersRef.current.forEach((m) => m.remove());
      zoneMarkersRef.current.forEach((m) => m.remove());
      mrtMarkersRef.current.forEach((m) => m.remove());
      targetMarkerRef.current?.remove();
      walkerMarkerRef.current?.remove();
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 同步年份／交易類型更新時的各重劃區專屬均價標牌
  useEffect(() => {
    zoneMarkersRef.current.forEach((mk, idx) => {
      const z = REDEV_ZONES[idx];
      if (!z) return;
      const st = zoneStats.get(z.id);
      const avg = st?.avg ?? districtAvg[z.district];
      mk.getElement().innerHTML = `<i class="redev-zone-dot" style="background:${z.color}"></i><span>${z.name}</span>${avg ? ` <b>${avg.toFixed(1)}</b><small>萬</small>` : ""}`;
    });
  }, [zoneStats, districtAvg]);

  // 切換重劃區範圍顯示開關
  const toggleZonesLayer = useCallback(() => {
    const map = mapRef.current;
    const next = !showZones;
    setShowZones(next);
    showZonesRef.current = next;
    if (!map) return;
    const vis = next ? "visible" : "none";
    if (map.getLayer("redev-fill")) map.setLayoutProperty("redev-fill", "visibility", vis);
    if (map.getLayer("redev-line")) map.setLayoutProperty("redev-line", "visibility", vis);
    const z = map.getZoom();
    zoneMarkersRef.current.forEach((mk) => {
      mk.getElement().style.display = next && z < 15.2 ? "inline-flex" : "none";
    });
  }, [showZones]);

  // 更新 3D / 2D 建案資料與智慧防重疊價格牌 + 可點擊捷運站牌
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

      // 重劃區標牌在中低縮放清楚顯示分區名稱與專屬均價（放大到特寫 >=15.2 才隱藏以免擋建物）
      const showZoneBadges = showZonesRef.current && z >= 11.4 && z < 15.2;
      zoneMarkersRef.current.forEach((mk) => {
        mk.getElement().style.display = showZoneBadges ? "inline-flex" : "none";
      });

      // 1) 視窗內紅／綠／灰行情價格牌（加螢幕座標避讓防重疊！）
      badgeMarkersRef.current.forEach((m) => m.remove());
      badgeMarkersRef.current = [];
      if (z >= 12.8 || filteredCases.length <= 20) {
        const activeKey = activeCaseRef.current?.case_key;
        const candidates = filteredCases.filter((c) => bounds.contains([c.lon, c.lat]));
        if (activeKey) {
          candidates.sort((a, b) =>
            a.case_key === activeKey ? -1 : b.case_key === activeKey ? 1 : 0,
          );
        }

        const placed: Array<{ x: number; y: number }> = [];
        const maxBadges = z >= 14.6 ? 26 : 16;

        for (const c of candidates) {
          if (placed.length >= maxBadges) break;
          const pt = map.project([c.lon, c.lat]);
          const isSelected = c.case_key === activeKey;
          const collides =
            !isSelected &&
            placed.some((p) => Math.abs(p.x - pt.x) < 126 && Math.abs(p.y - pt.y) < 30);
          if (collides) continue;
          placed.push({ x: pt.x, y: pt.y });

          const el = document.createElement("button");
          el.type = "button";
          el.className = `mkt-badge mkt-${c.price_tier}${isSelected ? " is-active" : ""}`;
          el.innerHTML = c.avg_unit_price
            ? `<div class="mkt-badge-pill"><span>${c.case_key}</span><b>${c.avg_unit_price.toFixed(1)}</b><small>萬</small></div><i class="mkt-badge-dot"></i>`
            : `<div class="mkt-badge-pill"><span>${c.case_key}</span><small>${c.floors}F</small></div><i class="mkt-badge-dot"></i>`;
          el.onclick = (ev) => {
            ev.stopPropagation();
            selectCaseOnMap(map, c);
          };
          const mk = new maplibregl.Marker({ element: el, anchor: "bottom", offset: [0, -12] })
            .setLngLat([c.lon, c.lat])
            .addTo(map);
          badgeMarkersRef.current.push(mk);
        }
      }

      // 2) 精準校準的彩色捷運站牌（點擊即畫出真實行人步行路線！）
      mrtMarkersRef.current.forEach((m) => m.remove());
      mrtMarkersRef.current = [];
      if (z >= 12.6) {
        const visibleMrts = TAIPEI_MRT_STATIONS.filter((s) =>
          bounds.contains([s.lon, s.lat]),
        ).slice(0, 16);
        for (const st of visibleMrts) {
          const el = document.createElement("button");
          el.type = "button";
          el.className = "mrt-station-pill";
          el.style.borderColor = st.lineColor;
          el.innerHTML = `<span class="mrt-code" style="background:${st.lineColor}">${st.code}</span><span>${st.name.replace(/站$/, "")}</span>`;
          el.title = `點擊查看真實行人步行至「${st.line} ${st.name}」路線`;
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

    if ((selectedDist !== "全部雙北" || keyword.trim().length >= 2) && filteredCases.length > 0) {
      if (filteredCases.length === 1) {
        map.flyTo({
          center: [filteredCases[0].lon, filteredCases[0].lat],
          zoom: 15.8,
          pitch: is3DRef.current ? 60 : 0,
          bearing: is3DRef.current ? -18 : 0,
          duration: 820,
        });
      } else {
        const top = filteredCases.slice(0, 15);
        const avgLon = top.reduce((s, x) => s + x.lon, 0) / top.length;
        const avgLat = top.reduce((s, x) => s + x.lat, 0) / top.length;
        map.flyTo({
          center: [avgLon, avgLat],
          zoom: 14.3,
          pitch: is3DRef.current ? 60 : 0,
          bearing: is3DRef.current ? -18 : 0,
          duration: 820,
        });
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
    drawerCase?.case_key,
    showZones,
    selectCaseOnMap,
    findNearestCaseToStation,
    drawWalkRouteBetween,
  ]);

  const toggle3D = () => {
    const map = mapRef.current;
    if (!map) return;
    const next = !is3D;
    setIs3D(next);
    is3DRef.current = next;

    applyMapDimensionMode(map, next, HOME_3D_LAYERS, ["market-2d-fill", "market-dots-2d"]);
    if (next) {
      if (map.getLayer("market-dots")) map.setLayoutProperty("market-dots", "visibility", "visible");
      map.dragRotate.enable();
      map.touchPitch.enable();
      map.easeTo({ pitch: 60, bearing: -18, duration: 600 });
    } else {
      if (map.getLayer("market-dots")) map.setLayoutProperty("market-dots", "visibility", "none");
      map.dragRotate.disable();
      map.touchPitch.disable();
      map.easeTo({ pitch: 0, bearing: 0, duration: 480 });
    }
  };

  const toggleFullscreen = useCallback(async () => {
    const el = wrapRef.current;
    if (!el) return;
    if (!isFullscreen) {
      setIsFullscreen(true);
      try {
        if (document.fullscreenEnabled && el.requestFullscreen) {
          await el.requestFullscreen();
        }
      } catch {
        // fallback CSS fullscreen
      }
    } else {
      setIsFullscreen(false);
      try {
        if (document.fullscreenElement) await document.exitFullscreen();
      } catch {
        // ignore
      }
    }
    setTimeout(() => mapRef.current?.resize(), 120);
  }, [isFullscreen]);

  useEffect(() => {
    const onFsChange = () => {
      if (!document.fullscreenElement) {
        setIsFullscreen(false);
      }
      setTimeout(() => mapRef.current?.resize(), 120);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && isFullscreen && !document.fullscreenElement) {
        setIsFullscreen(false);
        setTimeout(() => mapRef.current?.resize(), 120);
      }
    };
    document.addEventListener("fullscreenchange", onFsChange);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("fullscreenchange", onFsChange);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [isFullscreen]);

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

  const drawerNearestMrts = useMemo(
    () => (drawerCase ? findNearestStations(drawerCase, 2) : []),
    [drawerCase, findNearestStations],
  );

  const drawerZone = useMemo(
    () => (drawerCase ? findRedevZoneForPoint(drawerCase.lon, drawerCase.lat) : null),
    [drawerCase],
  );

  const yearLabel = selectedYear === "all" ? "114–115年" : `民國${selectedYear}年`;
  const dealLabel =
    selectedDealType === "presale" ? "預售" : selectedDealType === "existing" ? "成屋" : "預售+成屋";

  return (
    <section ref={wrapRef} className={`home-map-wrap${isFullscreen ? " is-fullscreen" : ""}`}>
      <div className="home-map-toolbar">
        <div className="home-map-search">
          <Search size={15} />
          <input
            type="text"
            placeholder="搜尋雙北建案或行政區（如：勝輝凰邸、義泰信、立信首馥）"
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

        {/* 交易類型切換（預售屋 / 成屋 / 全部） */}
        <div className="year-pills deal-pills" role="group" aria-label="交易類型篩選">
          {(
            [
              ["presale", "預售屋"],
              ["existing", "成屋"],
              ["all", "全部"],
            ] as const
          ).map(([val, lbl]) => (
            <button
              key={val}
              type="button"
              className={selectedDealType === val ? "active" : ""}
              onClick={() => {
                if (val !== selectedDealType) void reloadMarket(selectedYear, val);
              }}
            >
              {lbl}
            </button>
          ))}
        </div>

        {/* 年份篩選（按年選：全部 / 115年 / 114年） */}
        <div className="year-pills" role="group" aria-label="實登年份篩選">
          <button
            type="button"
            className={selectedYear === "all" ? "active" : ""}
            onClick={() => {
              if (selectedYear !== "all") void reloadMarket("all", selectedDealType);
            }}
          >
            全部年份
          </button>
          {availableYears.map((yr) => (
            <button
              key={yr}
              type="button"
              className={selectedYear === yr ? "active" : ""}
              onClick={() => {
                if (selectedYear !== yr) void reloadMarket(yr, selectedDealType);
              }}
            >
              {yr}年
            </button>
          ))}
        </div>

        <div className="home-map-count">
          {loadingMarket ? (
            <span>實登更新中…</span>
          ) : (
            <>
              <b>{filteredCases.length.toLocaleString()}</b> 案 · {dealLabel}{" "}
              <b>{totalTxInView.toLocaleString()}</b> 筆
            </>
          )}
        </div>
      </div>

      {/* 精準重劃區與江翠北分區一鍵快跳列 */}
      <div className="redev-quickbar">
        <span className="redev-quick-label">重劃區快跳：</span>
        {REDEV_ZONES.map((z) => (
          <button
            key={z.id}
            type="button"
            className="redev-quick-btn"
            title={z.desc}
            onClick={() => {
              if (!showZones) toggleZonesLayer();
              mapRef.current?.flyTo({
                center: z.center,
                zoom: z.zoom,
                pitch: is3DRef.current ? 56 : 0,
                bearing: is3DRef.current ? -16 : 0,
                duration: 850,
              });
            }}
          >
            <i className="redev-quick-dot" style={{ background: z.color }} />
            {z.shortName}
          </button>
        ))}
      </div>

      <div className="home-map-stage">
        <div ref={containerRef} className="home-map-canvas" />

        {/* 左側滑出：建案基本資料 ＋ 實價登錄 ＋ 六大生活機能步行導航抽屜 */}
        {drawerCase ? (
          <aside className="case-drawer" aria-label="建案基本資料與實價登錄">
            <div className="case-drawer-head">
              <div>
                <div className="case-drawer-title-row">
                  <span
                    className="case-drawer-dot"
                    style={{ background: tierColor(drawerCase.price_tier) }}
                  />
                  <h3>{drawerCase.case_key}</h3>
                  {drawerZone ? (
                    <span
                      className="case-zone-chip"
                      style={{ borderColor: drawerZone.color, color: drawerZone.color }}
                    >
                      {drawerZone.shortName}
                    </span>
                  ) : null}
                </div>
                <div className="case-drawer-sub">
                  {drawerCase.district} ·{" "}
                  {drawerDetail?.basic.geo_source_label ?? "精準地號座標定位"}
                </div>
              </div>
              <button
                type="button"
                className="case-drawer-close"
                onClick={() => {
                  setDrawerCase(null);
                  activeCaseRef.current = null;
                }}
                aria-label="關閉建案資訊"
              >
                <X size={16} />
              </button>
            </div>

            <div className="case-drawer-kpis">
              <div className="case-kpi">
                <span>
                  {yearLabel}
                  {dealLabel}均價
                </span>
                <strong style={{ color: tierColor(drawerCase.price_tier) }}>
                  {drawerCase.avg_unit_price ? `${drawerCase.avg_unit_price}萬` : "無交易"}
                </strong>
              </div>
              <div className="case-kpi">
                <span>實登筆數</span>
                <strong>{drawerCase.tx_count} 筆</strong>
              </div>
              <div className="case-kpi">
                <span>真實樓高</span>
                <strong>{drawerCase.floors}F</strong>
              </div>
            </div>

            {drawerCase.avg_unit_price && drawerCase.district_avg_price ? (
              <div className="case-drawer-diff">
                {(() => {
                  const diff = Number(
                    (drawerCase.avg_unit_price - drawerCase.district_avg_price).toFixed(1),
                  );
                  const shortDist = drawerCase.district.replace(/^新北市|^台北市/, "");
                  return diff >= 0 ? (
                    <span className="diff-high">
                      ▲ 高於{shortDist}均價（{drawerCase.district_avg_price}萬）+{diff} 萬/坪
                    </span>
                  ) : (
                    <span className="diff-low">
                      ▼ 低於{shortDist}均價（{drawerCase.district_avg_price}萬）{diff} 萬/坪
                    </span>
                  );
                })()}
              </div>
            ) : null}

            {/* 最近 2 座捷運站一鍵步行導航 */}
            {drawerNearestMrts.length > 0 ? (
              <div className="case-drawer-mrts">
                {drawerNearestMrts.map(({ st, distM }) => (
                  <button
                    key={`${st.code}_${st.name}`}
                    type="button"
                    className={`case-mrt-btn${activeAmenityKey === `mrt_${st.code}` ? " active" : ""}`}
                    onClick={() => void drawWalkRouteBetween(drawerCase, st)}
                  >
                    <span className="mrt-code" style={{ background: st.lineColor }}>
                      {st.code}
                    </span>
                    <span className="case-mrt-name">{st.name}</span>
                    <em>直線 {distM}m · 🚶路線</em>
                  </button>
                ))}
              </div>
            ) : null}

            {/* 周邊六大生活機能一鍵步行（公園 / 醫院 / 國小 / 國中 / 全聯 / 7-11） */}
            <div className="case-amenity-sec">
              <div className="case-amenity-head">
                <span>周邊生活機能步行導航</span>
                {amenitiesLoading ? <small>即時定位中…</small> : <small>點選看真實步道路線</small>}
              </div>
              <div className="case-amenity-grid">
                {nearestAmenities.length > 0 ? (
                  nearestAmenities.map((am) => (
                    <button
                      key={am.key}
                      type="button"
                      className={`case-amenity-btn${activeAmenityKey === am.key ? " active" : ""}`}
                      onClick={() =>
                        void drawWalkRouteToTarget(drawerCase, {
                          name: am.name,
                          lat: am.lat,
                          lon: am.lon,
                          color: am.color,
                          icon: am.icon,
                          key: am.key,
                        })
                      }
                      title={`步行至 ${am.name}（直線 ${am.distanceM}m）`}
                    >
                      <span className="am-top">
                        <i>{am.icon}</i>
                        <b>{am.label}</b>
                        <em>{am.distanceM >= 1000 ? `${(am.distanceM / 1000).toFixed(1)}km` : `${am.distanceM}m`}</em>
                      </span>
                      <span className="am-name">{am.name}</span>
                    </button>
                  ))
                ) : (
                  <div className="case-amenity-loading">
                    {amenitiesLoading ? "正在搜尋最近公園、醫院、國中小、全聯與 7-11…" : "暫無周邊機能資料"}
                  </div>
                )}
              </div>
            </div>

            {/* 實價登錄 vs 基本資料 分頁 */}
            <div className="case-drawer-tabs">
              <button
                type="button"
                className={drawerTab === "lvr" ? "active" : ""}
                onClick={() => setDrawerTab("lvr")}
              >
                <ReceiptText size={13} />
                實價登錄 ({drawerDetail?.summary.tx_count ?? drawerCase.tx_count})
              </button>
              <button
                type="button"
                className={drawerTab === "basic" ? "active" : ""}
                onClick={() => setDrawerTab("basic")}
              >
                <Building2 size={13} />
                基本資料
              </button>
            </div>

            <div className="case-drawer-body">
              {drawerLoading ? (
                <div className="case-drawer-empty">載入 {yearLabel} 實登與基本資料中…</div>
              ) : drawerTab === "lvr" ? (
                drawerDetail && drawerDetail.transactions.length > 0 ? (
                  <>
                    {drawerDetail.summary.min_unit_price && drawerDetail.summary.max_unit_price ? (
                      <div className="case-lvr-range">
                        單價 <b>{drawerDetail.summary.min_unit_price}</b>～
                        <b>{drawerDetail.summary.max_unit_price}</b> 萬/坪
                        {drawerDetail.summary.avg_total_wan
                          ? ` · 均總 ${drawerDetail.summary.avg_total_wan.toLocaleString()}萬`
                          : ""}
                        {drawerDetail.summary.avg_area_ping
                          ? ` · 均 ${drawerDetail.summary.avg_area_ping}坪`
                          : ""}
                      </div>
                    ) : null}
                    {drawerDetail.summary.layout_stats &&
                    drawerDetail.summary.layout_stats.length > 0 ? (
                      <div className="case-layout-pills">
                        <span>主力房型：</span>
                        {drawerDetail.summary.layout_stats.map((ls) => (
                          <em key={ls.label}>
                            {ls.label} {ls.pct}%
                          </em>
                        ))}
                      </div>
                    ) : null}
                    <div className="case-lvr-list">
                      {drawerDetail.transactions.map((tx, idx) => (
                        <div key={`${tx.tx_date}_${tx.floor}_${idx}`} className="case-lvr-row">
                          <div className="case-lvr-main">
                            <b>{tx.net_unit_price ? `${tx.net_unit_price} 萬/坪` : "—"}</b>
                            <span>
                              {tx.total_price_wan ? `${tx.total_price_wan.toLocaleString()}萬` : ""}
                              {tx.area_ping ? ` · ${tx.area_ping}坪` : ""}
                            </span>
                          </div>
                          <div className="case-lvr-meta">
                            <span>
                              {tx.tx_date} ·{" "}
                              {/[層樓F]$/.test(tx.floor) ? tx.floor : `${tx.floor}F`}
                              {tx.total_floors ? `/${tx.total_floors}F` : ""}
                            </span>
                            <div className="case-lvr-tags">
                              {selectedDealType === "all" ? (
                                <em className={tx.deal_type === "成屋" ? "tag-exist" : "tag-pre"}>
                                  {tx.deal_type}
                                </em>
                              ) : null}
                              {tx.layout ? <em>{tx.layout}</em> : null}
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </>
                ) : (
                  <div className="case-drawer-empty">
                    此案於「{yearLabel}・{dealLabel}」尚無實價登錄成交，可切換上方年份或交易類型（如改看「成屋」或「全部」）。
                  </div>
                )
              ) : (
                <dl className="case-basic-grid">
                  <div>
                    <dt>建設公司</dt>
                    <dd>{drawerDetail?.basic.builder ?? drawerCase.builder ?? "待補齊"}</dd>
                  </div>
                  <div>
                    <dt>基地面積</dt>
                    <dd>
                      {drawerDetail?.basic.site_area_ping
                        ? `${drawerDetail.basic.site_area_ping} 坪`
                        : "待補齊"}
                    </dd>
                  </div>
                  <div>
                    <dt>樓層規劃</dt>
                    <dd>{drawerDetail?.basic.floors ?? `${drawerCase.floors}F`}</dd>
                  </div>
                  <div>
                    <dt>總戶數</dt>
                    <dd>
                      {drawerDetail?.basic.total_units ?? drawerCase.total_units
                        ? `${drawerDetail?.basic.total_units ?? drawerCase.total_units} 戶`
                        : "待補齊"}
                    </dd>
                  </div>
                  <div>
                    <dt>公設比</dt>
                    <dd>{drawerDetail?.basic.public_ratio ?? "待補齊"}</dd>
                  </div>
                  <div>
                    <dt>建築設計</dt>
                    <dd>{drawerDetail?.basic.architect ?? "待補齊"}</dd>
                  </div>
                  <div>
                    <dt>營造公司</dt>
                    <dd>{drawerDetail?.basic.contractor ?? "待補齊"}</dd>
                  </div>
                  <div>
                    <dt>建照號碼</dt>
                    <dd>{drawerDetail?.basic.license_no ?? "待補齊"}</dd>
                  </div>
                  {drawerZone ? (
                    <div className="full">
                      <dt>所屬重劃區</dt>
                      <dd>{drawerZone.name}</dd>
                    </div>
                  ) : null}
                  <div className="full">
                    <dt>基地地號</dt>
                    <dd>{drawerDetail?.basic.land_no ?? "依實登門牌定位"}</dd>
                  </div>
                  {drawerDetail?.basic.address ? (
                    <div className="full">
                      <dt>實登位置</dt>
                      <dd>{drawerDetail.basic.address}</dd>
                    </div>
                  ) : null}
                </dl>
              )}
            </div>

            <div className="case-drawer-foot">
              <button
                type="button"
                className="case-drawer-cta"
                onClick={() => router.push(`/view/${encodeURIComponent(drawerCase.case_key)}`)}
              >
                🏠 進入 3D 自主賞屋（剖面 / 日照 / AI 顧問）→
              </button>
            </div>
          </aside>
        ) : null}

        {/* 地圖浮動控制按鈕：2D純平面 / 3D立體、重劃區範圍開關、底圖切換、全螢幕 */}
        <div className={`home-map-fabs${drawerCase ? " shifted" : ""}`}>
          <button type="button" className={is3D ? "is-on" : ""} onClick={toggle3D}>
            <Compass size={14} />
            {is3D ? "3D 視角" : "純 2D 平面"}
          </button>
          <button
            type="button"
            className={showZones ? "is-on" : ""}
            onClick={toggleZonesLayer}
            title="顯示或隱藏雙北重劃區與江翠北分區範圍"
          >
            <MapIcon size={14} />
            重劃區{showZones ? "開" : "關"}
          </button>
          <button type="button" onClick={cycleBasemap}>
            <Layers size={14} />
            {BASEMAP_MODES[basemapIdx].label}
          </button>
          <button
            type="button"
            className={isFullscreen ? "is-on" : ""}
            onClick={() => void toggleFullscreen()}
            title={isFullscreen ? "離開全螢幕 (ESC)" : "全螢幕檢視地圖"}
          >
            {isFullscreen ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
            {isFullscreen ? "離開全螢幕" : "全螢幕"}
          </button>
        </div>

        {/* 真實行人步行路線橫幅 */}
        {walkRoute ? (
          <div className={`home-walk-banner${drawerCase ? " shifted" : ""}`}>
            <div className="home-walk-info">
              <div className="home-walk-title">
                <Footprints size={15} />
                <span>
                  {walkRoute.caseKey} ➔ {walkRoute.targetIcon} {walkRoute.targetName}
                </span>
              </div>
              <div className="home-walk-sub">
                真實行人步行約 <b>{walkRoute.walkMin} 分鐘</b>（
                {walkRoute.distanceM.toLocaleString()} 公尺）· 含人行橋與步道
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

        {/* 左下角圖例 */}
        <div className={`mkt-legend${drawerCase ? " shifted" : ""}`}>
          <span>低於區均價</span>
          <i className="mkt-legend-bar" />
          <span>高於區均價</span>
          <span className="mkt-legend-sep">｜</span>
          <span className="mkt-legend-gray">■ 無該期實登</span>
          <span className="mkt-legend-sep">｜</span>
          <span className="mkt-legend-gray">🏥🏫🌳 顯示周邊設施</span>
        </div>
      </div>
    </section>
  );
}
