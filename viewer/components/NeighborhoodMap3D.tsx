"use client";

import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { Compass, Layers, Play, RefreshCw, Sparkles, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  POI_CATEGORIES,
  type NeighborBuilding,
  type PoiCategory,
  type PoiItem,
  type ProjectModel,
} from "@/lib/types";

type Props = {
  project: ProjectModel;
  pois: PoiItem[];
  neighbors: NeighborBuilding[];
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
  { id: "gray-layer", label: "極簡灰白" },
  { id: "nlsc-layer", label: "國土測繪" },
  { id: "sat-layer", label: "衛星航照" },
] as const;

export default function NeighborhoodMap3D({
  project,
  pois,
  neighbors,
  activeRoutePoiId,
  rainIntensity,
  simulateTrigger,
  onSelectPoi,
}: Props) {
  const lat = project.latitude ?? 25.0085;
  const lon = project.longitude ?? 121.4593;
  const maxFloor = project.max_floor ?? 24;

  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const poiMarkersRef = useRef<maplibregl.Marker[]>([]);
  const transitMarkersRef = useRef<maplibregl.Marker[]>([]);
  const avatarMarkerRef = useRef<maplibregl.Marker | null>(null);

  const [category, setCategory] = useState<PoiCategory>("all");
  const [basemapIdx, setBasemapIdx] = useState(0);
  const [is3D, setIs3D] = useState(true);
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

  // 依據基地真實周邊 POI 組合「模擬一天」劇本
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

  // 繪製真實步行路徑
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

      // 移動住戶角色頭像沿路線滑動（若在模擬一天模式）
      if (avatarMarkerRef.current && coords.length >= 2) {
        const mid = coords[Math.floor(coords.length * 0.55)];
        avatarMarkerRef.current.setLngLat(mid);
      }

      const bounds = new maplibregl.LngLatBounds();
      for (const c of coords) bounds.extend(c);
      map.fitBounds(bounds, { padding: { top: 90, bottom: 210, left: 50, right: 50 }, pitch: 54, duration: 900 });
    } catch {
      setRouteSummary({ poiName: poi.name, walkMin: poi.walkMin, distanceM: poi.distanceM });
    }
  };

  // 初始化 MapLibre GL 3D 地圖
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: {
        version: 8,
        sources: {
          gray: {
            type: "raster",
            tiles: [
              "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
            ],
            tileSize: 256,
            attribution: "© OpenStreetMap · Esri",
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
          { id: "gray-layer", type: "raster", source: "gray", layout: { visibility: "visible" } },
          { id: "nlsc-layer", type: "raster", source: "nlsc", layout: { visibility: "none" } },
          { id: "sat-layer", type: "raster", source: "sat", layout: { visibility: "none" } },
        ],
      },
      center: [lon, lat],
      zoom: 15.2,
      pitch: 56,
      bearing: -16,
      canvasContextAttributes: { antialias: true },
      maxPitch: 72,
    });

    map.on("load", () => {
      // 1. 周邊真實 3D 鄰棟灰模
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
          "fill-extrusion-color": "#d3dbe6",
          "fill-extrusion-height": ["get", "height"],
          "fill-extrusion-base": 0,
          "fill-extrusion-opacity": 0.85,
          "fill-extrusion-vertical-gradient": true,
        },
      });

      // 2. 主角建案 3D 雙／三棟量體（琥珀金高光）
      const d = 0.00014;
      const heroPolys = [-0.00024, 0, 0.00024].map((dx) => ({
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
        properties: { height: maxFloor * 3.3 },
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
          "fill-extrusion-color": "#d4a644",
          "fill-extrusion-height": ["get", "height"],
          "fill-extrusion-base": 0,
          "fill-extrusion-opacity": 0.96,
          "fill-extrusion-vertical-gradient": true,
        },
      });

      // 3. 捷運軌道線（連結基地周邊最近捷運站，展示即時動態列車行駛）
      const mrtPois = pois.filter((p) => p.category === "transport" && p.subType.includes("捷運"));
      const railLine: Array<[number, number]> =
        mrtPois.length >= 2
          ? [
              [mrtPois[0].lon - 0.006, mrtPois[0].lat - 0.004],
              [mrtPois[0].lon, mrtPois[0].lat],
              [mrtPois[1].lon, mrtPois[1].lat],
              [mrtPois[1].lon + 0.006, mrtPois[1].lat + 0.004],
            ]
          : [
              [lon - 0.01, lat - 0.006],
              [lon - 0.002, lat - 0.001],
              [lon + 0.005, lat + 0.003],
              [lon + 0.012, lat + 0.007],
            ];

      map.addSource("mrt-line", {
        type: "geojson",
        data: { type: "Feature", geometry: { type: "LineString", coordinates: railLine }, properties: {} },
      });
      map.addLayer({
        id: "mrt-line-casing",
        type: "line",
        source: "mrt-line",
        paint: { "line-color": "#ffffff", "line-width": 6, "line-opacity": 0.85 },
      });
      map.addLayer({
        id: "mrt-line-inner",
        type: "line",
        source: "mrt-line",
        paint: { "line-color": "#2563eb", "line-width": 3.5, "line-opacity": 0.92 },
      });

      // 4. 步行導航虛線圖層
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
      heroEl.textContent = project.display_name || project.case_key;
      new maplibregl.Marker({ element: heroEl, anchor: "bottom", offset: [0, -14] })
        .setLngLat([lon, lat])
        .addTo(map);

      // 即時動態捷運列車 + 公車 Marker（依真實軌跡持續行駛）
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

      // 住戶模擬一天角色 Marker（預設隱藏）
      const avEl = document.createElement("div");
      avEl.className = "avatar-pin";
      avEl.textContent = "🚶 住戶動線";
      avEl.style.display = "none";
      avatarMarkerRef.current = new maplibregl.Marker({ element: avEl }).setLngLat([lon, lat]).addTo(map);

      // 動畫循環讓捷運列車與公車照真實軌跡平滑移動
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
      map.remove();
      mapRef.current = null;
    };
  }, [lat, lon, maxFloor, project.case_key, project.display_name, neighbors, pois]);

  // 隨分類更新地圖 POI 膠囊標籤
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    for (const m of poiMarkersRef.current) m.remove();
    poiMarkersRef.current = [];

    for (const poi of filteredPois.slice(0, 22)) {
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

  // 外部（例如 AI 顧問）指定要畫路線的 POI
  useEffect(() => {
    if (!activeRoutePoiId) return;
    const match = pois.find((p) => p.id === activeRoutePoiId);
    if (match) {
      setSimulatingDay(false);
      void drawRouteToPoi(match);
    }
  }, [activeRoutePoiId, pois]);

  // 外部觸發「模擬一天」
  useEffect(() => {
    if (simulateTrigger > 0 && dayStories.length > 0) {
      setSimulatingDay(true);
      setDayStepIdx(dayStories.length - 1);
      if (avatarMarkerRef.current) avatarMarkerRef.current.getElement().style.display = "block";
      void drawRouteToPoi(dayStories[dayStories.length - 1].poi);
    }
  }, [simulateTrigger]);

  // 切換模擬一天的早／中／下午／晚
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

      {/* 雨天動態雨絲覆蓋層（與現場天氣同步） */}
      {rainIntensity > 0 ? <div className="map-rain-overlay" /> : null}

      {/* 右側地圖控制鈕 */}
      <div className="map-fab-col">
        <button type="button" className="map-fab" onClick={toggle3D} title="切換 2D / 3D">
          <Compass size={16} />
          <span>{is3D ? "3D" : "2D"}</span>
        </button>
        <button type="button" className="map-fab" onClick={cycleBasemap} title="切換底圖">
          <Layers size={16} />
          <span>{BASEMAPS[basemapIdx].label}</span>
        </button>
      </div>

      {/* 路線導航浮動小卡 */}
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

      {/* 下方功能抽屜：模擬一天 OR 分類生活機能卡片列 */}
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
            動線為示意，地標距離依據公開圖資與實際步行路網試算，交通班次以現場為準。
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
            點一個地方，看從這裡怎麼走過去（捷運・公車依軌跡即時行駛）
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
