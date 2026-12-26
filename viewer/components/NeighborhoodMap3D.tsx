"use client";

import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { Compass, Layers, Play, RefreshCw, Sparkles, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { buildMrtLinesGeoJson, buildMrtStationsGeoJson } from "@/lib/taipei_mrt";
import {
  POI_CATEGORIES,
  type MarketCase3D,
  type NeighborBuilding,
  type PoiCategory,
  type PoiItem,
  type ProjectModel,
} from "@/lib/types";

type Props = {
  project: ProjectModel;
  pois: PoiItem[];
  neighbors: NeighborBuilding[];
  nearbyCases?: MarketCase3D[];
  activeRoutePoiId: string | null;
  rainIntensity: number;
  simulateTrigger: number;
  onSelectPoi: (poi: PoiItem | null) => void;
};

type DayStoryStep = {
  period: "早上" | "中午" | "下午" | "晚上";
  time: string;
  title: string;
  poi: PoiItem;
};

const BASEMAPS = [
  { id: "emap2-layer", label: "清透灰白" },
  { id: "nlsc-layer", label: "標準電子" },
  { id: "sat-layer", label: "衛星航照" },
] as const;

function makeWindowPattern(
  baseHex: string,
  lightHex: string,
): { width: number; height: number; data: Uint8Array } {
  const size = 64;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = baseHex;
  ctx.fillRect(0, 0, size, size);
  for (let y = 2; y < size; y += 8) {
    ctx.fillStyle = "rgba(255,255,255,0.28)";
    ctx.fillRect(0, y, size, 1.5);
    for (let x = 3; x < size; x += 10) {
      ctx.fillStyle = lightHex;
      ctx.fillRect(x, y + 2, 6, 4.5);
    }
  }
  const img = ctx.getImageData(0, 0, size, size);
  return { width: size, height: size, data: new Uint8Array(img.data.buffer) };
}

function makeCasePoly(c: MarketCase3D): Array<[number, number]> {
  const r = 20;
  const dLat = r / 111320;
  const dLon = r / (111320 * Math.max(Math.cos((c.lat * Math.PI) / 180), 0.5));
  return [
    [c.lon - dLon, c.lat - dLat * 0.85],
    [c.lon + dLon, c.lat - dLat * 0.85],
    [c.lon + dLon, c.lat + dLat * 0.85],
    [c.lon - dLon, c.lat + dLat * 0.85],
    [c.lon - dLon, c.lat - dLat * 0.85],
  ];
}

export default function NeighborhoodMap3D({
  project,
  pois,
  neighbors,
  nearbyCases = [],
  activeRoutePoiId,
  rainIntensity,
  simulateTrigger,
  onSelectPoi,
}: Props) {
  const router = useRouter();
  const lat = project.latitude ?? 25.0085;
  const lon = project.longitude ?? 121.4593;
  const maxFloor = project.max_floor ?? 18;

  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const poiMarkersRef = useRef<maplibregl.Marker[]>([]);
  const compMarkersRef = useRef<maplibregl.Marker[]>([]);
  const transitMarkersRef = useRef<maplibregl.Marker[]>([]);
  const avatarMarkerRef = useRef<maplibregl.Marker | null>(null);

  const [category, setCategory] = useState<PoiCategory>("all");
  const [basemapIdx, setBasemapIdx] = useState(0);
  const [is3D, setIs3D] = useState(true);
  const [showCompCases, setShowCompCases] = useState(true);
  const [selectedPoi, setSelectedPoi] = useState<PoiItem | null>(null);
  const [routeSummary, setRouteSummary] = useState<{
    poiName: string;
    walkMin: number;
    distanceM: number;
  } | null>(null);
  const [simulatingDay, setSimulatingDay] = useState(false);
  const [dayStepIdx, setDayStepIdx] = useState(0);
  const [storySeed, setStorySeed] = useState(0);

  const filteredPois = useMemo(() => {
    if (category === "all") return pois;
    return pois.filter((p) => p.category === category);
  }, [pois, category]);

  const dayStories = useMemo<DayStoryStep[]>(() => {
    const pick = (cat: PoiItem["category"], offset: number): PoiItem | undefined => {
      const list = pois.filter((p) => p.category === cat);
      if (list.length === 0) return pois[offset % Math.max(1, pois.length)];
      return list[(offset + storySeed) % list.length];
    };
    const pMorning = pick("transport", 0);
    const pNoon = pick("market", 0) || pick("shopping", 0);
    const pAfternoon = pick("park", 0) || pick("school", 0);
    const pNight =
      pois.find((p) => p.subType.includes("便利商店") || p.name.includes("7-Eleven") || p.name.includes("全家")) ||
      pick("market", 1);

    const persona = storySeed % 2 === 0 ? "郭小姐" : "陳先生";
    const steps: DayStoryStep[] = [];
    if (pMorning) {
      steps.push({
        period: "早上",
        time: "08:05 早上",
        title: `${persona}出門通勤，走到 ${pMorning.name} 搭車`,
        poi: pMorning,
      });
    }
    if (pNoon) {
      steps.push({
        period: "中午",
        time: "12:20 中午",
        title: `午休散步到 ${pNoon.name} 採買生鮮日用品`,
        poi: pNoon,
      });
    }
    if (pAfternoon) {
      steps.push({
        period: "下午",
        time: "16:40 下午",
        title: `傍晚到 ${pAfternoon.name} 慢跑放風`,
        poi: pAfternoon,
      });
    }
    if (pNight) {
      steps.push({
        period: "晚上",
        time: "22:51 晚上",
        title: `${persona}睡前下樓，到 ${pNight.name} 買明天的早餐`,
        poi: pNight,
      });
    }
    return steps;
  }, [pois, storySeed]);

  const drawRouteToPoi = async (poi: PoiItem) => {
    setSelectedPoi(poi);
    onSelectPoi(poi);
    const map = mapRef.current;
    if (!map) return;

    try {
      const res = await fetch(
        `/api/poi?mode=route&fromLat=${lat}&fromLon=${lon}&toLat=${poi.lat}&toLon=${poi.lon}`,
      );
      const data = (await res.json()) as {
        coordinates?: Array<[number, number]>;
        distanceM?: number;
        walkMin?: number;
      };
      const coords = data.coordinates ?? [
        [lon, lat],
        [poi.lon, poi.lat],
      ];
      setRouteSummary({
        poiName: poi.name,
        walkMin: data.walkMin ?? poi.walkMin,
        distanceM: data.distanceM ?? poi.distanceM,
      });

      const src = map.getSource("walk-route") as maplibregl.GeoJSONSource | undefined;
      if (src) {
        src.setData({
          type: "Feature",
          geometry: { type: "LineString", coordinates: coords },
          properties: {},
        });
      }

      if (avatarMarkerRef.current && coords.length >= 2) {
        const mid = coords[Math.floor(coords.length * 0.55)];
        avatarMarkerRef.current.setLngLat(mid);
      }

      const bounds = new maplibregl.LngLatBounds();
      for (const c of coords) bounds.extend(c);
      map.fitBounds(bounds, {
        padding: { top: 90, bottom: 210, left: 50, right: 50 },
        pitch: 54,
        duration: 900,
      });
    } catch {
      setRouteSummary({ poiName: poi.name, walkMin: poi.walkMin, distanceM: poi.distanceM });
    }
  };

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: {
        version: 8,
        sources: {
          emap2: {
            type: "raster",
            tiles: [
              "https://wmts.nlsc.gov.tw/wmts/EMAP2/default/GoogleMapsCompatible/{z}/{y}/{x}",
            ],
            tileSize: 256,
            attribution: "內政部國土測繪中心",
          },
          nlsc: {
            type: "raster",
            tiles: [
              "https://wmts.nlsc.gov.tw/wmts/EMAP/default/GoogleMapsCompatible/{z}/{y}/{x}",
            ],
            tileSize: 256,
            attribution: "內政部國土測繪中心",
          },
          sat: {
            type: "raster",
            tiles: [
              "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
            ],
            tileSize: 256,
            attribution: "Esri World Imagery",
          },
        },
        layers: [
          {
            id: "emap2-layer",
            type: "raster",
            source: "emap2",
            layout: { visibility: "visible" },
            paint: { "raster-brightness-min": 0.06, "raster-contrast": -0.06 },
          },
          { id: "nlsc-layer", type: "raster", source: "nlsc", layout: { visibility: "none" } },
          { id: "sat-layer", type: "raster", source: "sat", layout: { visibility: "none" } },
        ],
      },
      center: [lon, lat],
      zoom: 15.1,
      pitch: 56,
      bearing: -16,
      canvasContextAttributes: { antialias: true },
      maxPitch: 72,
    });

    map.on("load", () => {
      let hasPattern = false;
      try {
        map.addImage("win-high", makeWindowPattern("#E76D5E", "rgba(255,235,230,0.48)"));
        map.addImage("win-low", makeWindowPattern("#4BB787", "rgba(225,255,242,0.46)"));
        map.addImage("win-none", makeWindowPattern("#8397A8", "rgba(235,244,252,0.42)"));
        map.addImage("win-hero", makeWindowPattern("#D4A644", "rgba(255,247,222,0.55)"));
        hasPattern = true;
      } catch {
        hasPattern = false;
      }

      // 1. 完整雙北 8 條捷運彩線 + 車站小圓點
      map.addSource("mrt-all-lines", { type: "geojson", data: buildMrtLinesGeoJson() });
      map.addSource("mrt-all-stations", { type: "geojson", data: buildMrtStationsGeoJson() });
      map.addLayer({
        id: "mrt-all-casing",
        type: "line",
        source: "mrt-all-lines",
        paint: { "line-color": "#ffffff", "line-width": 6.5, "line-opacity": 0.9 },
      });
      map.addLayer({
        id: "mrt-all-color",
        type: "line",
        source: "mrt-all-lines",
        paint: { "line-color": ["get", "color"], "line-width": 3.5, "line-opacity": 0.95 },
      });
      map.addLayer({
        id: "mrt-all-dot",
        type: "circle",
        source: "mrt-all-stations",
        paint: {
          "circle-radius": 5,
          "circle-color": "#ffffff",
          "circle-stroke-color": ["get", "color"],
          "circle-stroke-width": 2.6,
        },
      });

      // 2. 周邊真實 3D 鄰棟灰模
      const nbFeatures = neighbors.map((nb) => ({
        type: "Feature" as const,
        geometry: { type: "Polygon" as const, coordinates: [nb.polygon] },
        properties: { height: nb.heightM },
      }));
      map.addSource("neighbors-3d", {
        type: "geojson",
        data: { type: "FeatureCollection", features: nbFeatures },
      });
      map.addLayer({
        id: "neighbors-extrusion",
        type: "fill-extrusion",
        source: "neighbors-3d",
        paint: {
          "fill-extrusion-color": "#d5dde8",
          "fill-extrusion-height": ["get", "height"],
          "fill-extrusion-base": 0,
          "fill-extrusion-opacity": 0.82,
          "fill-extrusion-vertical-gradient": true,
        },
      });

      // 3. 周邊 2.8km 內同區雙北實登競品 3D 紅／綠玻璃大樓
      const compFeats = nearbyCases.map((c) => ({
        type: "Feature" as const,
        geometry: { type: "Polygon" as const, coordinates: [makeCasePoly(c)] },
        properties: {
          case_key: c.case_key,
          height_m: Math.round(c.floors * 3.5),
          price_tier: c.price_tier,
        },
      }));
      map.addSource("comp-3d", {
        type: "geojson",
        data: { type: "FeatureCollection", features: compFeats },
      });
      (["high", "low", "none"] as const).forEach((tier) => {
        const fallbackHex = tier === "high" ? "#E76D5E" : tier === "low" ? "#4BB787" : "#8397A8";
        map.addLayer({
          id: `comp-3d-${tier}`,
          type: "fill-extrusion",
          source: "comp-3d",
          filter: ["==", ["get", "price_tier"], tier],
          paint: {
            ...(hasPattern
              ? { "fill-extrusion-pattern": `win-${tier}` }
              : { "fill-extrusion-color": fallbackHex }),
            "fill-extrusion-height": ["get", "height_m"],
            "fill-extrusion-base": 0,
            "fill-extrusion-opacity": 0.88,
            "fill-extrusion-vertical-gradient": true,
          },
        });
      });

      // 4. 主角建案 3D 琥珀金玻璃大樓
      const d = 0.00014;
      const heroPolys = [-0.00022, 0, 0.00022].map((dx) => ({
        type: "Feature" as const,
        geometry: {
          type: "Polygon" as const,
          coordinates: [
            [
              [lon + dx - d * 0.65, lat - d * 0.75],
              [lon + dx + d * 0.65, lat - d * 0.75],
              [lon + dx + d * 0.65, lat + d * 0.75],
              [lon + dx - d * 0.65, lat + d * 0.75],
              [lon + dx - d * 0.65, lat - d * 0.75],
            ],
          ],
        },
        properties: { height: maxFloor * 3.5 },
      }));
      map.addSource("hero-building", {
        type: "geojson",
        data: { type: "FeatureCollection", features: heroPolys },
      });
      map.addLayer({
        id: "hero-extrusion",
        type: "fill-extrusion",
        source: "hero-building",
        paint: {
          ...(hasPattern
            ? { "fill-extrusion-pattern": "win-hero" }
            : { "fill-extrusion-color": "#D4A644" }),
          "fill-extrusion-height": ["get", "height"],
          "fill-extrusion-base": 0,
          "fill-extrusion-opacity": 0.96,
          "fill-extrusion-vertical-gradient": true,
        },
      });

      // 5. 步行導航虛線圖層
      map.addSource("walk-route", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "walk-route-casing",
        type: "line",
        source: "walk-route",
        paint: { "line-color": "#1e293b", "line-width": 7, "line-opacity": 0.35 },
      });
      map.addLayer({
        id: "walk-route-line",
        type: "line",
        source: "walk-route",
        paint: {
          "line-color": "#f59e0b",
          "line-width": 4.5,
          "line-dasharray": [1.6, 1.1],
        },
      });

      // 主角案名標籤
      const heroEl = document.createElement("div");
      heroEl.className = "map-hero-pin";
      heroEl.textContent = `${project.display_name || project.case_key} · ${maxFloor}F`;
      new maplibregl.Marker({ element: heroEl, anchor: "bottom", offset: [0, -14] })
        .setLngLat([lon, lat])
        .addTo(map);

      // 捷運即時列車（沿最近兩座真實捷運站折線滑動）
      const mrtPois = pois.filter((p) => p.category === "transport" && p.subType.includes("捷運"));
      const railLine: Array<[number, number]> =
        mrtPois.length >= 2
          ? [
              [mrtPois[0].lon, mrtPois[0].lat],
              [mrtPois[1].lon, mrtPois[1].lat],
            ]
          : [
              [lon - 0.008, lat - 0.004],
              [lon + 0.008, lat + 0.004],
            ];

      const trainEl = document.createElement("div");
      trainEl.className = "transit-pill transit-mrt";
      trainEl.textContent = "🚇 捷運即時班次";
      const trainMk = new maplibregl.Marker({ element: trainEl }).setLngLat(railLine[0]).addTo(map);

      const busEl = document.createElement("div");
      busEl.className = "transit-pill transit-bus";
      busEl.textContent = "🚌 公車進站中";
      const busMk = new maplibregl.Marker({ element: busEl })
        .setLngLat([lon - 0.004, lat + 0.002])
        .addTo(map);
      transitMarkersRef.current = [trainMk, busMk];

      const avEl = document.createElement("div");
      avEl.className = "avatar-pin";
      avEl.textContent = "🚶 住戶動線";
      avEl.style.display = "none";
      avatarMarkerRef.current = new maplibregl.Marker({ element: avEl }).setLngLat([lon, lat]).addTo(map);

      let rafId = 0;
      const startTime = performance.now();
      const interpLine = (pts: Array<[number, number]>, t: number): [number, number] => {
        const segs = pts.length - 1;
        const scaled = t * segs;
        const i = Math.min(segs - 1, Math.floor(scaled));
        const localT = scaled - i;
        return [
          pts[i][0] + (pts[i + 1][0] - pts[i][0]) * localT,
          pts[i][1] + (pts[i + 1][1] - pts[i][1]) * localT,
        ];
      };
      const busLoop: Array<[number, number]> = [
        [lon - 0.0055, lat + 0.0022],
        [lon - 0.001, lat + 0.0018],
        [lon + 0.0045, lat - 0.0008],
        [lon + 0.001, lat - 0.0032],
        [lon - 0.0055, lat + 0.0022],
      ];

      const tick = (now: number) => {
        const elapsed = (now - startTime) / 1000;
        const tTrain = (elapsed / 26) % 1;
        const pingPong = tTrain < 0.5 ? tTrain * 2 : (1 - tTrain) * 2;
        trainMk.setLngLat(interpLine(railLine, pingPong));
        busMk.setLngLat(interpLine(busLoop, (elapsed / 32) % 1));
        rafId = requestAnimationFrame(tick);
      };
      rafId = requestAnimationFrame(tick);
      map.once("remove", () => cancelAnimationFrame(rafId));
    });

    mapRef.current = map;
    return () => {
      compMarkersRef.current.forEach((m) => m.remove());
      map.remove();
      mapRef.current = null;
    };
  }, [lat, lon, maxFloor, project.case_key, project.display_name, neighbors, nearbyCases, pois]);

  // 顯示或隱藏周邊紅／綠 3D 競品實登標籤
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    compMarkersRef.current.forEach((m) => m.remove());
    compMarkersRef.current = [];
    if (!showCompCases) return;

    for (const c of nearbyCases.slice(0, 14)) {
      const el = document.createElement("button");
      el.type = "button";
      el.className = `mkt-badge mkt-${c.price_tier}`;
      el.innerHTML = c.avg_unit_price
        ? `<span>${c.case_key}</span><b>${c.avg_unit_price.toFixed(1)}</b><small>萬</small>`
        : `<span>${c.case_key}</span><small>${c.floors}F</small>`;
      el.onclick = (ev) => {
        ev.stopPropagation();
        router.push(`/view/${encodeURIComponent(c.case_key)}`);
      };
      const mk = new maplibregl.Marker({ element: el, anchor: "bottom", offset: [0, -8] })
        .setLngLat([c.lon, c.lat])
        .addTo(map);
      compMarkersRef.current.push(mk);
    }
  }, [nearbyCases, showCompCases, router]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    for (const m of poiMarkersRef.current) m.remove();
    poiMarkersRef.current = [];

    for (const poi of filteredPois.slice(0, 20)) {
      const el = document.createElement("button");
      el.type = "button";
      el.className = `poi-pin ${selectedPoi?.id === poi.id ? "active" : ""}`;
      el.innerHTML = `<span>${poi.name}</span><em>走 ${poi.walkMin} 分</em>`;
      el.onclick = (ev) => {
        ev.stopPropagation();
        void drawRouteToPoi(poi);
      };
      const mk = new maplibregl.Marker({ element: el, anchor: "bottom" })
        .setLngLat([poi.lon, poi.lat])
        .addTo(map);
      poiMarkersRef.current.push(mk);
    }
  }, [filteredPois, selectedPoi]);

  useEffect(() => {
    if (!activeRoutePoiId) return;
    const match = pois.find((p) => p.id === activeRoutePoiId);
    if (match) {
      setSimulatingDay(false);
      void drawRouteToPoi(match);
    }
  }, [activeRoutePoiId, pois]);

  useEffect(() => {
    if (simulateTrigger > 0 && dayStories.length > 0) {
      setSimulatingDay(true);
      setDayStepIdx(dayStories.length - 1);
      if (avatarMarkerRef.current) avatarMarkerRef.current.getElement().style.display = "block";
      void drawRouteToPoi(dayStories[dayStories.length - 1].poi);
    }
  }, [simulateTrigger]);

  useEffect(() => {
    if (!simulatingDay) {
      if (avatarMarkerRef.current) avatarMarkerRef.current.getElement().style.display = "none";
      return;
    }
    const step = dayStories[dayStepIdx];
    if (step) {
      if (avatarMarkerRef.current) {
        avatarMarkerRef.current.getElement().style.display = "block";
        avatarMarkerRef.current.getElement().textContent = `🚶 ${step.period}動線`;
      }
      void drawRouteToPoi(step.poi);
    }
  }, [simulatingDay, dayStepIdx, dayStories]);

  const cycleBasemap = () => {
    const map = mapRef.current;
    if (!map) return;
    const next = (basemapIdx + 1) % BASEMAPS.length;
    setBasemapIdx(next);
    BASEMAPS.forEach((bm, i) => {
      if (map.getLayer(bm.id)) {
        map.setLayoutProperty(bm.id, "visibility", i === next ? "visible" : "none");
      }
    });
  };

  const toggle3D = () => {
    const map = mapRef.current;
    if (!map) return;
    const next = !is3D;
    setIs3D(next);
    map.easeTo({ pitch: next ? 56 : 0, bearing: next ? -16 : 0, duration: 650 });
  };

  const activeStep = dayStories[dayStepIdx];

  return (
    <div className="map-stage">
      <div ref={containerRef} className="map-canvas" />

      {rainIntensity > 0 ? <div className="map-rain-overlay" /> : null}

      <div className="map-fab-col">
        <button type="button" className="map-fab" onClick={toggle3D} title="切換 2D / 3D">
          <Compass size={16} />
          <span>{is3D ? "3D" : "2D"}</span>
        </button>
        <button type="button" className="map-fab" onClick={cycleBasemap} title="切換底圖">
          <Layers size={16} />
          <span>{BASEMAPS[basemapIdx].label}</span>
        </button>
        {nearbyCases.length > 0 ? (
          <button
            type="button"
            className={`map-fab ${showCompCases ? "active" : ""}`}
            onClick={() => setShowCompCases((v) => !v)}
            title="切換周邊同區實登 3D 競品標籤"
          >
            <span>{showCompCases ? "實登開" : "實登關"}</span>
          </button>
        ) : null}
      </div>

      {routeSummary && !simulatingDay ? (
        <div className="route-banner">
          <div>
            <strong>{routeSummary.poiName}</strong>
            <span>
              步行約 {routeSummary.walkMin} 分鐘（{routeSummary.distanceM.toLocaleString()} 公尺）
            </span>
          </div>
          <button
            type="button"
            onClick={() => {
              setRouteSummary(null);
              setSelectedPoi(null);
              const src = mapRef.current?.getSource("walk-route") as
                | maplibregl.GeoJSONSource
                | undefined;
              src?.setData({ type: "FeatureCollection", features: [] });
            }}
            aria-label="清除路線"
          >
            <X size={14} />
          </button>
        </div>
      ) : null}

      {simulatingDay && activeStep ? (
        <div className="sim-day-card">
          <div className="sim-day-head">
            <div>
              <div className="sim-day-time">{activeStep.time}</div>
              <div className="sim-day-title">{activeStep.title}</div>
              <div className="sim-day-sub">
                走 {activeStep.poi.walkMin} 分鐘 · {activeStep.poi.distanceM.toLocaleString()} 公尺
              </div>
            </div>
            <div className="sim-day-actions">
              <button
                type="button"
                className="sim-retry-btn"
                onClick={() => {
                  setStorySeed((s) => s + 1);
                  setDayStepIdx(0);
                }}
              >
                <RefreshCw size={13} />
                再抽一個
              </button>
              <button
                type="button"
                className="sim-close-btn"
                onClick={() => setSimulatingDay(false)}
                aria-label="結束模擬一天"
              >
                <X size={16} />
              </button>
            </div>
          </div>

          <div className="sim-day-timeline">
            {dayStories.map((st, idx) => (
              <button
                key={st.period}
                type="button"
                className={`sim-period-btn ${idx === dayStepIdx ? "active" : ""}`}
                onClick={() => setDayStepIdx(idx)}
              >
                <span className="sim-dot" />
                {st.period}
              </button>
            ))}
          </div>
          <p className="sim-footnote">
            動線與距離依公開圖資及 145+ 站雙北捷運標準座標試算，實際步行與班次以現場為準。
          </p>
        </div>
      ) : (
        <div className="poi-dock">
          <div className="poi-cats-row">
            <div className="poi-cats-scroll">
              {POI_CATEGORIES.map((c) => (
                <button
                  key={c.key}
                  type="button"
                  className={`poi-cat-tab ${category === c.key ? "active" : ""}`}
                  onClick={() => setCategory(c.key)}
                >
                  {c.label}
                </button>
              ))}
            </div>
            <button
              type="button"
              className="sim-day-trigger"
              onClick={() => {
                setSimulatingDay(true);
                setDayStepIdx(0);
              }}
            >
              <Play size={12} />
              模擬一天
            </button>
          </div>

          <div className="poi-hint">
            <Sparkles size={12} />
            點地標看真實步行路線，點周邊紅／綠 3D 實登大樓可直接切換賞屋
          </div>

          <div className="poi-cards-scroll">
            {filteredPois.slice(0, 14).map((p) => (
              <button
                key={p.id}
                type="button"
                className={`poi-card ${selectedPoi?.id === p.id ? "active" : ""}`}
                onClick={() => void drawRouteToPoi(p)}
              >
                <span className="poi-card-badge">{p.badge || p.subType}</span>
                <strong>{p.name}</strong>
                <em>
                  走 {p.walkMin} 分鐘 · {p.distanceM} 公尺
                </em>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
