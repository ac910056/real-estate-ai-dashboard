"use client";

import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { Compass, Layers, Maximize2, Minimize2, Play, RefreshCw, Sparkles, X } from "lucide-react";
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
import {
  buildMrtLinesGeoJson,
  buildMrtStationsGeoJson,
  TAIPEI_MRT_STATIONS,
} from "@/lib/taipei_mrt";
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

const BASEMAP_MODES = [
  { id: "vector", label: "極簡清透" },
  { id: "nlsc", label: "國土測繪" },
  { id: "sat", label: "衛星航照" },
] as const;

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

function makeCasePoly(c: MarketCase3D): Array<[number, number]> {
  const r = 19;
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
  const stageRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const is3DRef = useRef<boolean>(true);
  const poiMarkersRef = useRef<maplibregl.Marker[]>([]);
  const compMarkersRef = useRef<maplibregl.Marker[]>([]);
  const mrtMarkersRef = useRef<maplibregl.Marker[]>([]);
  const transitMarkersRef = useRef<maplibregl.Marker[]>([]);
  const avatarMarkerRef = useRef<maplibregl.Marker | null>(null);
  const routeRafRef = useRef<number>(0);

  const [category, setCategory] = useState<PoiCategory>("all");
  const [basemapIdx, setBasemapIdx] = useState(0);
  const [styleSeq, setStyleSeq] = useState(0);
  const [is3D, setIs3D] = useState(true);
  const [isFullscreen, setIsFullscreen] = useState(false);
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
      pois.find(
        (p) =>
          p.subType.includes("便利商店") ||
          p.name.includes("7-Eleven") ||
          p.name.includes("全家"),
      ) || pick("market", 1);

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

  /**
   * 畫出對標示範影片的「動態延伸金黃白邊圓點步行路線」＋沿路移動住戶標記
   */
  const drawRouteToCoords = useCallback(
    async (targetName: string, toLat: number, toLon: number, fallbackMin: number, fallbackM: number) => {
      const map = mapRef.current;
      if (!map) return;

      cancelAnimationFrame(routeRafRef.current);

      try {
        const res = await fetch(
          `/api/poi?mode=route&fromLat=${lat}&fromLon=${lon}&toLat=${toLat}&toLon=${toLon}`,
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
                [lon, lat],
                [toLon, toLat],
              ];
        const walkMin = data.walkMin ?? fallbackMin;
        const distanceM = data.distanceM ?? fallbackM;

        setRouteSummary({ poiName: targetName, walkMin, distanceM });

        // 沿路線平均採樣金黃白邊圓點
        const sampledDots: Array<[number, number]> = [];
        for (let i = 0; i < coords.length - 1; i++) {
          const [x1, y1] = coords[i];
          const [x2, y2] = coords[i + 1];
          const segM = haversineM(y1, x1, y2, x2);
          const steps = Math.max(1, Math.ceil(segM / 22));
          for (let s = 0; s < steps; s++) {
            const t = s / steps;
            sampledDots.push([x1 + (x2 - x1) * t, y1 + (y2 - y1) * t]);
          }
        }
        sampledDots.push(coords[coords.length - 1]);

        const lineSrc = map.getSource("walk-route") as maplibregl.GeoJSONSource | undefined;
        const dotSrc = map.getSource("walk-route-dots") as maplibregl.GeoJSONSource | undefined;

        const bounds = new maplibregl.LngLatBounds();
        for (const c of coords) bounds.extend(c);
        map.fitBounds(bounds, {
          padding: { top: 90, bottom: 215, left: 56, right: 56 },
          pitch: is3DRef.current ? 56 : 0,
          bearing: is3DRef.current ? -16 : 0,
          duration: 850,
        });

        if (avatarMarkerRef.current) {
          avatarMarkerRef.current.getElement().style.display = "block";
          avatarMarkerRef.current.getElement().textContent = `🚶 走 ${walkMin} 分`;
        }

        const t0 = performance.now();
        const animate = (now: number) => {
          const dt = (now - t0) / 1000;
          const pct = Math.min(1, dt / 0.8);
          const count = Math.max(2, Math.floor(sampledDots.length * pct));
          const partial = sampledDots.slice(0, count);

          lineSrc?.setData({
            type: "Feature",
            geometry: { type: "LineString", coordinates: partial },
            properties: {},
          });
          dotSrc?.setData({
            type: "FeatureCollection",
            features: partial.map((pt) => ({
              type: "Feature",
              geometry: { type: "Point", coordinates: pt },
              properties: {},
            })),
          });

          if (avatarMarkerRef.current) {
            const loopT = (dt / 6.0) % 1;
            const idx = Math.min(sampledDots.length - 1, Math.floor(loopT * sampledDots.length));
            avatarMarkerRef.current.setLngLat(sampledDots[idx]);
          }
          routeRafRef.current = requestAnimationFrame(animate);
        };
        routeRafRef.current = requestAnimationFrame(animate);
      } catch {
        setRouteSummary({ poiName: targetName, walkMin: fallbackMin, distanceM: fallbackM });
      }
    },
    [lat, lon],
  );

  const drawRouteToPoi = useCallback(
    async (poi: PoiItem) => {
      setSelectedPoi(poi);
      onSelectPoi(poi);
      await drawRouteToCoords(poi.name, poi.lat, poi.lon, poi.walkMin, poi.distanceM);
    },
    [drawRouteToCoords, onSelectPoi],
  );

  // 安裝所有自訂圖層（支援底圖切換後完整重建）
  const attachOverlayLayers = useCallback(
    (map: maplibregl.Map, mode: (typeof BASEMAP_MODES)[number]["id"]) => {
      if (mode === "vector") {
        beautifyCleanVectorStyle(map);
      }

      // 1. 完整雙北 8 條捷運彩線 + 車站小圓點
      if (!map.getSource("mrt-all-lines")) {
        map.addSource("mrt-all-lines", { type: "geojson", data: buildMrtLinesGeoJson() });
      }
      if (!map.getSource("mrt-all-stations")) {
        map.addSource("mrt-all-stations", { type: "geojson", data: buildMrtStationsGeoJson() });
      }
      if (!map.getLayer("mrt-all-casing")) {
        map.addLayer({
          id: "mrt-all-casing",
          type: "line",
          source: "mrt-all-lines",
          paint: { "line-color": "#ffffff", "line-width": 7, "line-opacity": 0.92 },
        });
      }
      if (!map.getLayer("mrt-all-color")) {
        map.addLayer({
          id: "mrt-all-color",
          type: "line",
          source: "mrt-all-lines",
          paint: { "line-color": ["get", "color"], "line-width": 3.8, "line-opacity": 0.95 },
        });
      }
      if (!map.getLayer("mrt-all-dot")) {
        map.addLayer({
          id: "mrt-all-dot",
          type: "circle",
          source: "mrt-all-stations",
          paint: {
            "circle-radius": 5.5,
            "circle-color": "#ffffff",
            "circle-stroke-color": ["get", "color"],
            "circle-stroke-width": 2.6,
          },
        });
      }

      // 2. 周邊真實 3D 鄰棟灰模（疊加 API 補充的近鄰建築）
      const nbFeatures = neighbors.map((nb) => ({
        type: "Feature" as const,
        geometry: { type: "Polygon" as const, coordinates: [nb.polygon] },
        properties: { height: nb.heightM },
      }));
      if (!map.getSource("neighbors-3d")) {
        map.addSource("neighbors-3d", {
          type: "geojson",
          data: { type: "FeatureCollection", features: nbFeatures },
        });
      }
      if (!map.getLayer("neighbors-extrusion")) {
        map.addLayer({
          id: "neighbors-extrusion",
          type: "fill-extrusion",
          source: "neighbors-3d",
          paint: {
            "fill-extrusion-color": "#CFD8E3",
            "fill-extrusion-height": ["get", "height"],
            "fill-extrusion-base": 0,
            "fill-extrusion-opacity": 0.8,
            "fill-extrusion-vertical-gradient": true,
          },
        });
      }

      // 3. 主角建案（琥珀金）+ 周邊 2.8km 競品（珊瑚紅／翡翠綠／銀灰）三層立體玻璃 3D 大樓
      const d = 0.00014;
      const heroItems = [-0.0002, 0, 0.0002].map((dx, idx) => ({
        case_key: `${project.case_key}_${idx}`,
        ring: [
          [lon + dx - d * 0.62, lat - d * 0.72],
          [lon + dx + d * 0.62, lat - d * 0.72],
          [lon + dx + d * 0.62, lat + d * 0.72],
          [lon + dx - d * 0.62, lat + d * 0.72],
          [lon + dx - d * 0.62, lat - d * 0.72],
        ] as Array<[number, number]>,
        floors: maxFloor,
        price_tier: "hero" as const,
        color: "#D9A43D",
      }));

      const compItems = nearbyCases.map((c) => ({
        case_key: c.case_key,
        ring: makeCasePoly(c),
        floors: c.floors,
        price_tier: c.price_tier,
        color: tierColor(c.price_tier),
      }));

      const layered = buildLayeredBuildingFeatures([...compItems, ...heroItems]);

      if (!map.getSource("nb-bodies")) {
        map.addSource("nb-bodies", { type: "geojson", data: layered.bodies });
      }
      if (!map.getSource("nb-bands")) {
        map.addSource("nb-bands", { type: "geojson", data: layered.bands });
      }
      if (!map.getSource("nb-roofs")) {
        map.addSource("nb-roofs", { type: "geojson", data: layered.roofs });
      }
      if (!map.getLayer("nb-3d-body")) {
        map.addLayer({
          id: "nb-3d-body",
          type: "fill-extrusion",
          source: "nb-bodies",
          paint: {
            "fill-extrusion-color": ["get", "color"],
            "fill-extrusion-height": ["get", "height_m"],
            "fill-extrusion-base": 0,
            "fill-extrusion-opacity": 0.92,
            "fill-extrusion-vertical-gradient": true,
          },
        });
      }
      if (!map.getLayer("nb-3d-bands")) {
        map.addLayer({
          id: "nb-3d-bands",
          type: "fill-extrusion",
          source: "nb-bands",
          paint: {
            "fill-extrusion-color": "#FFFFFF",
            "fill-extrusion-base": ["get", "base_m"],
            "fill-extrusion-height": ["get", "height_m"],
            "fill-extrusion-opacity": 0.44,
          },
        });
      }
      if (!map.getLayer("nb-3d-roof")) {
        map.addLayer({
          id: "nb-3d-roof",
          type: "fill-extrusion",
          source: "nb-roofs",
          paint: {
            "fill-extrusion-color": "#F8FAFC",
            "fill-extrusion-base": ["get", "base_m"],
            "fill-extrusion-height": ["get", "height_m"],
            "fill-extrusion-opacity": 0.8,
          },
        });
      }
      if (!map.getLayer("nb-2d-fill")) {
        map.addLayer({
          id: "nb-2d-fill",
          type: "fill",
          source: "nb-bodies",
          layout: { visibility: is3DRef.current ? "none" : "visible" },
          paint: {
            "fill-color": ["get", "color"],
            "fill-opacity": 0.55,
            "fill-outline-color": ["get", "color"],
          },
        });
      }
      applyMapDimensionMode(
        map,
        is3DRef.current,
        ["neighbors-extrusion", "nb-3d-body", "nb-3d-bands", "nb-3d-roof"],
        ["nb-2d-fill"],
      );

      // 4. 金黃白邊圓點步行導航路線圖層
      if (!map.getSource("walk-route")) {
        map.addSource("walk-route", {
          type: "geojson",
          data: { type: "FeatureCollection", features: [] },
        });
      }
      if (!map.getSource("walk-route-dots")) {
        map.addSource("walk-route-dots", {
          type: "geojson",
          data: { type: "FeatureCollection", features: [] },
        });
      }
      if (!map.getLayer("walk-route-casing")) {
        map.addLayer({
          id: "walk-route-casing",
          type: "line",
          source: "walk-route",
          paint: { "line-color": "#ffffff", "line-width": 9, "line-opacity": 0.9 },
        });
      }
      if (!map.getLayer("walk-route-line")) {
        map.addLayer({
          id: "walk-route-line",
          type: "line",
          source: "walk-route",
          paint: {
            "line-color": "#F59E0B",
            "line-width": 4,
            "line-dasharray": [1.2, 1.2],
          },
        });
      }
      if (!map.getLayer("walk-route-dots-layer")) {
        map.addLayer({
          id: "walk-route-dots-layer",
          type: "circle",
          source: "walk-route-dots",
          paint: {
            "circle-radius": 4.4,
            "circle-color": "#FBBF24",
            "circle-stroke-color": "#FFFFFF",
            "circle-stroke-width": 2.2,
          },
        });
      }

      setStyleSeq((n) => n + 1);
    },
    [lat, lon, maxFloor, nearbyCases, neighbors, project.case_key],
  );

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    ensureMapLibreWorker();

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: CLEAN_VECTOR_STYLE_URL,
      center: [lon, lat],
      zoom: 15.1,
      pitch: 58,
      bearing: -16,
      canvasContextAttributes: { antialias: true, preserveDrawingBuffer: true },
      maxPitch: 74,
    });

    let initialAttached = false;
    const onInitialReady = () => {
      if (initialAttached) return;
      initialAttached = true;
      attachOverlayLayers(map, "vector");

      // 主角案名標籤
      const heroEl = document.createElement("div");
      heroEl.className = "map-hero-pin";
      heroEl.textContent = `${project.display_name || project.case_key} · ${maxFloor}F`;
      new maplibregl.Marker({ element: heroEl, anchor: "bottom", offset: [0, -18] })
        .setLngLat([lon, lat])
        .addTo(map);

      // 捷運即時列車（沿最近兩座真實捷運站折線滑動）
      const nearMrts = [...TAIPEI_MRT_STATIONS]
        .sort((a, b) => haversineM(lat, lon, a.lat, a.lon) - haversineM(lat, lon, b.lat, b.lon))
        .slice(0, 6);

      // 為周邊 6 座最近捷運站掛上「可點擊的彩色捷運站牌」— 點一下立刻畫出金黃圓點步行路線！
      mrtMarkersRef.current.forEach((m) => m.remove());
      mrtMarkersRef.current = [];
      for (const st of nearMrts) {
        const approxM = Math.round(haversineM(lat, lon, st.lat, st.lon) * 1.2);
        const approxMin = Math.max(1, Math.round(approxM / 72));
        const el = document.createElement("button");
        el.type = "button";
        el.className = "mrt-station-pill";
        el.style.borderColor = st.lineColor;
        el.innerHTML = `<span class="mrt-code" style="background:${st.lineColor}">${st.code}</span><span>${st.name.replace(/站$/, "")}</span><em>走${approxMin}分</em>`;
        el.onclick = (ev) => {
          ev.stopPropagation();
          setSimulatingDay(false);
          void drawRouteToCoords(`${st.line} ${st.name}`, st.lat, st.lon, approxMin, approxM);
        };
        const mk = new maplibregl.Marker({ element: el, anchor: "center" })
          .setLngLat([st.lon, st.lat])
          .addTo(map);
        mrtMarkersRef.current.push(mk);
      }

      const railLine: Array<[number, number]> =
        nearMrts.length >= 2
          ? [
              [nearMrts[0].lon, nearMrts[0].lat],
              [nearMrts[1].lon, nearMrts[1].lat],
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
      avatarMarkerRef.current = new maplibregl.Marker({ element: avEl })
        .setLngLat([lon, lat])
        .addTo(map);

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
    };
    map.once("style.load", onInitialReady);
    map.once("load", onInitialReady);

    map.on("click", "mrt-all-dot", (e) => {
      const feat = e.features?.[0];
      if (!feat) return;
      const sName = String(feat.properties?.name ?? "");
      const st = TAIPEI_MRT_STATIONS.find((x) => x.name === sName);
      if (!st) return;
      const approxM = Math.round(haversineM(lat, lon, st.lat, st.lon) * 1.2);
      const approxMin = Math.max(1, Math.round(approxM / 72));
      setSimulatingDay(false);
      void drawRouteToCoords(`${st.line} ${st.name}`, st.lat, st.lon, approxMin, approxM);
    });

    mapRef.current = map;
    return () => {
      cancelAnimationFrame(routeRafRef.current);
      compMarkersRef.current.forEach((m) => m.remove());
      mrtMarkersRef.current.forEach((m) => m.remove());
      poiMarkersRef.current.forEach((m) => m.remove());
      transitMarkersRef.current.forEach((m) => m.remove());
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lat, lon, maxFloor, project.case_key, project.display_name]);

  // 周邊紅／綠 3D 競品實登標籤（帶樓頂空心圓點 ○）
  useEffect(() => {
    const map = mapRef.current;
    if (!map || styleSeq === 0) return;
    compMarkersRef.current.forEach((m) => m.remove());
    compMarkersRef.current = [];
    if (!showCompCases) return;

    for (const c of nearbyCases.slice(0, 12)) {
      const el = document.createElement("button");
      el.type = "button";
      el.className = `mkt-badge mkt-${c.price_tier}`;
      el.innerHTML = c.avg_unit_price
        ? `<div class="mkt-badge-pill"><span>${c.case_key}</span><b>${c.avg_unit_price.toFixed(1)}</b><small>萬</small></div><i class="mkt-badge-dot"></i>`
        : `<div class="mkt-badge-pill"><span>${c.case_key}</span><small>${c.floors}F</small></div><i class="mkt-badge-dot"></i>`;
      el.onclick = (ev) => {
        ev.stopPropagation();
        router.push(`/view/${encodeURIComponent(c.case_key)}`);
      };
      const mk = new maplibregl.Marker({ element: el, anchor: "bottom", offset: [0, -12] })
        .setLngLat([c.lon, c.lat])
        .addTo(map);
      compMarkersRef.current.push(mk);
    }
  }, [styleSeq, nearbyCases, showCompCases, router]);

  // 生活圈 POI 標記（排除已獨立掛膠囊的捷運站，避免重疊）
  useEffect(() => {
    const map = mapRef.current;
    if (!map || styleSeq === 0) return;
    for (const m of poiMarkersRef.current) m.remove();
    poiMarkersRef.current = [];

    for (const poi of filteredPois.filter((p) => p.subType !== "捷運站").slice(0, 16)) {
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
  }, [styleSeq, filteredPois, selectedPoi, drawRouteToPoi]);

  // AI 顧問問交通／急診切過來時，等 styleSeq 就緒後 100% 必畫出步行路線！
  useEffect(() => {
    if (!activeRoutePoiId || styleSeq === 0) return;
    const match = pois.find((p) => p.id === activeRoutePoiId);
    if (match) {
      setSimulatingDay(false);
      void drawRouteToPoi(match);
    }
  }, [activeRoutePoiId, pois, styleSeq, drawRouteToPoi]);

  useEffect(() => {
    if (simulateTrigger > 0 && styleSeq > 0 && dayStories.length > 0) {
      setSimulatingDay(true);
      setDayStepIdx(dayStories.length - 1);
      void drawRouteToPoi(dayStories[dayStories.length - 1].poi);
    }
  }, [simulateTrigger, styleSeq, dayStories, drawRouteToPoi]);

  useEffect(() => {
    if (!simulatingDay) return;
    const step = dayStories[dayStepIdx];
    if (step) {
      void drawRouteToPoi(step.poi);
    }
  }, [simulatingDay, dayStepIdx, dayStories, drawRouteToPoi]);

  const cycleBasemap = () => {
    const map = mapRef.current;
    if (!map) return;
    const nextIdx = (basemapIdx + 1) % BASEMAP_MODES.length;
    const nextMode = BASEMAP_MODES[nextIdx].id;
    setBasemapIdx(nextIdx);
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

  const toggle3D = () => {
    const map = mapRef.current;
    if (!map) return;
    const next = !is3D;
    setIs3D(next);
    is3DRef.current = next;
    applyMapDimensionMode(
      map,
      next,
      ["neighbors-extrusion", "nb-3d-body", "nb-3d-bands", "nb-3d-roof"],
      ["nb-2d-fill"],
    );
    if (next) {
      map.dragRotate.enable();
      map.touchPitch.enable();
      map.easeTo({ pitch: 58, bearing: -16, duration: 600 });
    } else {
      map.dragRotate.disable();
      map.touchPitch.disable();
      map.easeTo({ pitch: 0, bearing: 0, duration: 480 });
    }
  };

  const toggleFullscreen = async () => {
    const el = stageRef.current;
    if (!el) return;
    if (!isFullscreen) {
      setIsFullscreen(true);
      try {
        if (document.fullscreenEnabled && el.requestFullscreen) await el.requestFullscreen();
      } catch {
        // CSS fullscreen fallback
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
  };

  const clearRoute = () => {
    cancelAnimationFrame(routeRafRef.current);
    setRouteSummary(null);
    setSelectedPoi(null);
    if (avatarMarkerRef.current) avatarMarkerRef.current.getElement().style.display = "none";
    const lineSrc = mapRef.current?.getSource("walk-route") as
      | maplibregl.GeoJSONSource
      | undefined;
    const dotSrc = mapRef.current?.getSource("walk-route-dots") as
      | maplibregl.GeoJSONSource
      | undefined;
    lineSrc?.setData({ type: "FeatureCollection", features: [] });
    dotSrc?.setData({ type: "FeatureCollection", features: [] });
  };

  const activeStep = dayStories[dayStepIdx];

  return (
    <div ref={stageRef} className={`map-stage${isFullscreen ? " is-fullscreen" : ""}`}>
      <div ref={containerRef} className="map-canvas" />

      {rainIntensity > 0 ? <div className="map-rain-overlay" /> : null}

      <div className="map-fab-col">
        <button type="button" className="map-fab" onClick={toggle3D} title="切換純 2D / 3D">
          <Compass size={16} />
          <span>{is3D ? "3D" : "純2D"}</span>
        </button>
        <button type="button" className="map-fab" onClick={cycleBasemap} title="切換底圖">
          <Layers size={16} />
          <span>{BASEMAP_MODES[basemapIdx].label}</span>
        </button>
        <button
          type="button"
          className={`map-fab ${isFullscreen ? "active" : ""}`}
          onClick={() => void toggleFullscreen()}
          title="切換全螢幕地圖"
        >
          {isFullscreen ? <Minimize2 size={15} /> : <Maximize2 size={15} />}
          <span>{isFullscreen ? "退出" : "全螢幕"}</span>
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
          <button type="button" onClick={clearRoute} aria-label="清除路線">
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
                onClick={() => {
                  setSimulatingDay(false);
                  clearRoute();
                }}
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
            動線與距離依公開街道圖資及 145+ 站雙北捷運標準座標試算，實際步行與班次以現場為準。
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
            點地圖上任一捷運站或下方地標，即刻畫出真實街道步行路線示意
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
