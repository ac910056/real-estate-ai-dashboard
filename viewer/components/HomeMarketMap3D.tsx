"use client";

import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { Compass, Layers, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { buildMrtLinesGeoJson, buildMrtStationsGeoJson } from "@/lib/taipei_mrt";
import type { MarketCase3D } from "@/lib/types";

type Props = {
  cases: MarketCase3D[];
  districtAvg: Record<string, number>;
};

// 雙北重點重劃區多邊形（對標參考圖粉紅／藍線重劃區框與區均價氣泡）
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
      [121.4820, 25.0485],
      [121.4828, 25.0608],
      [121.4670, 25.0605],
      [121.4665, 25.0485],
    ],
  },
  {
    name: "新莊副都心・頭前",
    district: "新北市新莊區",
    center: [121.4515, 25.0558],
    polygon: [
      [121.4405, 25.0490],
      [121.4628, 25.0490],
      [121.4628, 25.0630],
      [121.4405, 25.0630],
      [121.4405, 25.0490],
    ],
  },
  {
    name: "泰山塭仔圳重劃區",
    district: "新北市泰山區",
    center: [121.4340, 25.0480],
    polygon: [
      [121.4235, 25.0370],
      [121.4435, 25.0370],
      [121.4435, 25.0585],
      [121.4235, 25.0585],
      [121.4235, 25.0370],
    ],
  },
  {
    name: "板橋江翠北側",
    district: "新北市板橋區",
    center: [121.4645, 25.0345],
    polygon: [
      [121.4520, 25.0285],
      [121.4785, 25.0295],
      [121.4780, 25.0398],
      [121.4515, 25.0385],
      [121.4520, 25.0285],
    ],
  },
  {
    name: "新店央北重劃區",
    district: "新北市新店區",
    center: [121.5295, 24.9785],
    polygon: [
      [121.5235, 24.9735],
      [121.5360, 24.9735],
      [121.5360, 24.9838],
      [121.5235, 24.9838],
      [121.5235, 24.9735],
    ],
  },
  {
    name: "土城暫緩重劃區",
    district: "新北市土城區",
    center: [121.4465, 24.9800],
    polygon: [
      [121.4385, 24.9735],
      [121.4545, 24.9735],
      [121.4545, 24.9870],
      [121.4385, 24.9870],
      [121.4385, 24.9735],
    ],
  },
  {
    name: "北士科重劃區",
    district: "台北市北投區",
    center: [121.5110, 25.1055],
    polygon: [
      [121.5030, 25.0985],
      [121.5195, 25.0985],
      [121.5195, 25.1125],
      [121.5030, 25.1125],
      [121.5030, 25.0985],
    ],
  },
  {
    name: "林口新市鎮",
    district: "新北市林口區",
    center: [121.3720, 25.0740],
    polygon: [
      [121.3560, 25.0640],
      [121.3890, 25.0640],
      [121.3890, 25.0840],
      [121.3560, 25.0840],
      [121.3560, 25.0640],
    ],
  },
];

function makeBuildingRing(c: MarketCase3D): Array<[number, number]> {
  if (c.bbox && c.bbox.length === 4) {
    const [ldx, ldy, rux, ruy] = c.bbox;
    const w = Math.abs(rux - ldx);
    const h = Math.abs(ruy - ldy);
    if (w >= 0.0001 && w <= 0.0018 && h >= 0.0001 && h <= 0.0018) {
      const cx = (ldx + rux) / 2;
      const cy = (ldy + ruy) / 2;
      const hw = Math.max(w * 0.34, 0.00013);
      const hh = Math.max(h * 0.34, 0.00011);
      return [
        [cx - hw, cy - hh],
        [cx + hw, cy - hh],
        [cx + hw, cy + hh],
        [cx - hw, cy + hh],
        [cx - hw, cy - hh],
      ];
    }
  }
  const r = Math.min(Math.max(17 + Math.sqrt(Math.max(c.tx_count, 1)) * 1.15, 17), 30);
  const r2 = r * 1.32;
  const dLat = r2 / 111320;
  const dLon = r2 / (111320 * Math.max(Math.cos((c.lat * Math.PI) / 180), 0.5));
  return [
    [c.lon - dLon, c.lat - dLat * 0.85],
    [c.lon + dLon, c.lat - dLat * 0.85],
    [c.lon + dLon, c.lat + dLat * 0.85],
    [c.lon - dLon, c.lat + dLat * 0.85],
    [c.lon - dLon, c.lat - dLat * 0.85],
  ];
}

function tierColor(tier: MarketCase3D["price_tier"]): string {
  if (tier === "high") return "#E86C5D"; // 珊瑚紅（高於區均價）
  if (tier === "low") return "#4BB888"; // 翡翠綠（低於區均價）
  return "#8195A6"; // 冷銀灰（無近期預售成交）
}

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
  // 建築窗格橫向樓板線與半透明玻璃窗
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

const BASEMAPS = [
  { id: "emap2-layer", label: "清透灰白" },
  { id: "nlsc-layer", label: "標準電子" },
  { id: "sat-layer", label: "衛星航照" },
] as const;

export default function HomeMarketMap3D({ cases, districtAvg }: Props) {
  const router = useRouter();
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const zoneMarkersRef = useRef<maplibregl.Marker[]>([]);

  const [selectedDist, setSelectedDist] = useState<string>("全部雙北");
  const [keyword, setKeyword] = useState("");
  const [is3D, setIs3D] = useState(true);
  const [basemapIdx, setBasemapIdx] = useState(0);
  const [mapReady, setMapReady] = useState(false);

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
      if (kw && !c.case_key.toLowerCase().includes(kw) && !c.district.toLowerCase().includes(kw)) {
        return false;
      }
      return true;
    });
  }, [cases, selectedDist, keyword]);

  const openCasePopup = (map: maplibregl.Map, c: MarketCase3D) => {
    const col = tierColor(c.price_tier);
    const diffText =
      c.avg_unit_price && c.district_avg_price
        ? (() => {
            const diff = Number((c.avg_unit_price - c.district_avg_price).toFixed(1));
            return diff >= 0
              ? `<span style="color:#d9483b;font-weight:700;">高於區均價 +${diff} 萬</span>`
              : `<span style="color:#2b996b;font-weight:700;">低於區均價 ${diff} 萬</span>`;
          })()
        : `<span style="color:#64748b;">新預售案 / 行情待更新</span>`;

    const url = `/view/${encodeURIComponent(c.case_key)}`;
    const html = `
      <div style="font-family:'Noto Sans TC',sans-serif;min-width:225px;color:#0f172a;">
        <div style="display:flex;align-items:center;gap:6px;margin-bottom:4px;">
          <span style="width:10px;height:10px;border-radius:3px;background:${col};display:inline-block;"></span>
          <strong style="font-size:15px;">${c.case_key}</strong>
        </div>
        <div style="font-size:11.5px;color:#64748b;margin-bottom:8px;">${c.district} · ${diffText}</div>
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-bottom:10px;">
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
        <a href="${url}" style="display:block;text-align:center;text-decoration:none;background:linear-gradient(135deg,#1e3a5f,#0f172a);color:#fff;padding:8px 10px;border-radius:8px;font-size:12.5px;font-weight:700;">
          🏠 進入 3D 自主賞屋 →
        </a>
      </div>
    `;
    new maplibregl.Popup({ offset: 16, maxWidth: "290px" })
      .setLngLat([c.lon, c.lat])
      .setHTML(html)
      .addTo(map);
  };

  // 初始化 MapLibre GL 3D 實登行情大地圖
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
            paint: {
              "raster-saturation": -0.42,
              "raster-brightness-min": 0.14,
              "raster-contrast": -0.08,
            },
          },
          { id: "nlsc-layer", type: "raster", source: "nlsc", layout: { visibility: "none" } },
          { id: "sat-layer", type: "raster", source: "sat", layout: { visibility: "none" } },
        ],
      },
      center: [121.474, 25.048],
      zoom: 13.3,
      pitch: 56,
      bearing: -16,
      canvasContextAttributes: { antialias: true },
      maxPitch: 74,
    });

    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");

    map.on("load", () => {
      // 產生三套半透明玻璃窗格立面貼圖（相容 MapLibre v5，失敗自動回退純色立體大樓）
      let hasPattern = false;
      try {
        map.addImage("win-high", makeWindowPattern("#E76D5E", "rgba(255,238,233,0.50)"));
        map.addImage("win-low", makeWindowPattern("#4BB787", "rgba(226,255,243,0.48)"));
        map.addImage("win-none", makeWindowPattern("#8397A8", "rgba(236,245,252,0.44)"));
        hasPattern = true;
      } catch {
        hasPattern = false;
      }

      // 1. 熱門重劃區粉紅／藍邊多邊形
      const zoneFeats = REDEV_ZONES.map((z) => ({
        type: "Feature" as const,
        properties: { name: z.name, avg: districtAvg[z.district] ?? null },
        geometry: { type: "Polygon" as const, coordinates: [z.polygon] },
      }));
      map.addSource("redev-zones", {
        type: "geojson",
        data: { type: "FeatureCollection", features: zoneFeats },
      });
      map.addLayer({
        id: "redev-fill",
        type: "fill",
        source: "redev-zones",
        paint: { "fill-color": "#E57373", "fill-opacity": 0.11 },
      });
      map.addLayer({
        id: "redev-line",
        type: "line",
        source: "redev-zones",
        paint: { "line-color": "#3B82F6", "line-width": 1.8, "line-opacity": 0.65 },
      });

      // 重劃區均價浮標（遠景/中景顯示）
      for (const z of REDEV_ZONES) {
        const avg = districtAvg[z.district];
        const el = document.createElement("div");
        el.className = "redev-zone-badge";
        el.innerHTML = `${z.name}${avg ? ` <b>${avg.toFixed(1)}</b> <small>萬/坪</small>` : ""}`;
        el.onclick = () => {
          map.flyTo({ center: z.center, zoom: 14.8, pitch: 58, bearing: -16, duration: 900 });
        };
        const mk = new maplibregl.Marker({ element: el, anchor: "bottom" })
          .setLngLat(z.center)
          .addTo(map);
        zoneMarkersRef.current.push(mk);
      }

      // 2. 雙北完整 8 條捷運彩線 + 車站小圓點
      map.addSource("mrt-lines", { type: "geojson", data: buildMrtLinesGeoJson() });
      map.addSource("mrt-stations", { type: "geojson", data: buildMrtStationsGeoJson() });

      map.addLayer({
        id: "mrt-lines-casing",
        type: "line",
        source: "mrt-lines",
        paint: { "line-color": "#ffffff", "line-width": 6.5, "line-opacity": 0.88 },
      });
      map.addLayer({
        id: "mrt-lines-color",
        type: "line",
        source: "mrt-lines",
        paint: { "line-color": ["get", "color"], "line-width": 3.4, "line-opacity": 0.92 },
      });
      map.addLayer({
        id: "mrt-stations-dot",
        type: "circle",
        source: "mrt-stations",
        minzoom: 11.8,
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 12, 3.5, 15, 5.5],
          "circle-color": "#ffffff",
          "circle-stroke-color": ["get", "color"],
          "circle-stroke-width": 2.4,
        },
      });

      // 3. 全雙北建案 3D 玻璃立體大樓（高於區均價=紅 / 低於區均價=綠 / 無成交=灰）
      map.addSource("market-polys", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addSource("market-pts", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addLayer({
        id: "market-3d-high",
        type: "fill-extrusion",
        source: "market-polys",
        filter: ["==", ["get", "price_tier"], "high"],
        paint: {
          ...(hasPattern
            ? { "fill-extrusion-pattern": "win-high" }
            : { "fill-extrusion-color": "#E76D5E" }),
          "fill-extrusion-height": ["get", "height_m"],
          "fill-extrusion-base": 0,
          "fill-extrusion-opacity": 0.9,
          "fill-extrusion-vertical-gradient": true,
        },
      });
      map.addLayer({
        id: "market-3d-low",
        type: "fill-extrusion",
        source: "market-polys",
        filter: ["==", ["get", "price_tier"], "low"],
        paint: {
          ...(hasPattern
            ? { "fill-extrusion-pattern": "win-low" }
            : { "fill-extrusion-color": "#4BB787" }),
          "fill-extrusion-height": ["get", "height_m"],
          "fill-extrusion-base": 0,
          "fill-extrusion-opacity": 0.9,
          "fill-extrusion-vertical-gradient": true,
        },
      });
      map.addLayer({
        id: "market-3d-none",
        type: "fill-extrusion",
        source: "market-polys",
        filter: ["==", ["get", "price_tier"], "none"],
        paint: {
          ...(hasPattern
            ? { "fill-extrusion-pattern": "win-none" }
            : { "fill-extrusion-color": "#8397A8" }),
          "fill-extrusion-height": ["get", "height_m"],
          "fill-extrusion-base": 0,
          "fill-extrusion-opacity": 0.84,
          "fill-extrusion-vertical-gradient": true,
        },
      });

      // 遠景紅／綠／灰圓點（拉遠一樣一目了然）
      map.addLayer({
        id: "market-dots",
        type: "circle",
        source: "market-pts",
        maxzoom: 13.0,
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 10, 4.5, 13.5, 7],
          "circle-color": ["get", "color"],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 1.8,
          "circle-opacity": 0.94,
        },
      });

      ["market-3d-high", "market-3d-low", "market-3d-none", "market-dots"].forEach((lid) => {
        map.on("mouseenter", lid, () => {
          map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", lid, () => {
          map.getCanvas().style.cursor = "";
        });
        map.on("click", lid, (e) => {
          const feat = e.features?.[0];
          if (!feat) return;
          const ck = String(feat.properties?.case_key ?? "");
          const hit = cases.find((x) => x.case_key === ck);
          if (hit) {
            map.flyTo({ center: [hit.lon, hit.lat], zoom: Math.max(map.getZoom(), 15.6), pitch: 60, duration: 750 });
            openCasePopup(map, hit);
          }
        });
      });

      const syncZoneVis = () => {
        const showZone = map.getZoom() < 14.2;
        zoneMarkersRef.current.forEach((mk) => {
          mk.getElement().style.display = showZone ? "inline-flex" : "none";
        });
      };
      syncZoneVis();
      map.on("zoom", syncZoneVis);
      setMapReady(true);
    });

    mapRef.current = map;
    return () => {
      markersRef.current.forEach((m) => m.remove());
      zoneMarkersRef.current.forEach((m) => m.remove());
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 隨篩選更新 3D 大樓 GeoJSON 與視窗內的紅／綠價格圓角標籤
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const updateLayers = () => {
      const polySrc = map.getSource("market-polys") as maplibregl.GeoJSONSource | undefined;
      const ptSrc = map.getSource("market-pts") as maplibregl.GeoJSONSource | undefined;
      if (!polySrc || !ptSrc) return;

      polySrc.setData({
        type: "FeatureCollection",
        features: filteredCases.map((c) => ({
          type: "Feature",
          geometry: { type: "Polygon", coordinates: [makeBuildingRing(c)] },
          properties: {
            case_key: c.case_key,
            height_m: Math.round(c.floors * 3.5),
            price_tier: c.price_tier,
            color: tierColor(c.price_tier),
          },
        })),
      });

      ptSrc.setData({
        type: "FeatureCollection",
        features: filteredCases.map((c) => ({
          type: "Feature",
          geometry: { type: "Point", coordinates: [c.lon, c.lat] },
          properties: {
            case_key: c.case_key,
            color: tierColor(c.price_tier),
          },
        })),
      });

      // 只為目前視窗內最高人氣的 26 棟大樓掛上精美紅／綠／灰圓角氣泡（避免重疊與效能損耗）
      const renderVisibleBadges = () => {
        markersRef.current.forEach((m) => m.remove());
        markersRef.current = [];
        const z = map.getZoom();
        if (z < 12.2 && filteredCases.length > 20) return;
        const b = map.getBounds();
        const inView = filteredCases
          .filter((c) => b.contains([c.lon, c.lat]))
          .slice(0, z >= 14.2 ? 32 : 18);

        for (const c of inView) {
          const el = document.createElement("button");
          el.type = "button";
          el.className = `mkt-badge mkt-${c.price_tier}`;
          el.innerHTML = c.avg_unit_price
            ? `<span>${c.case_key}</span><b>${c.avg_unit_price.toFixed(1)}</b><small>萬/坪</small>`
            : `<span>${c.case_key}</span><small>新預售案</small>`;
          el.onclick = (ev) => {
            ev.stopPropagation();
            if (map.getZoom() >= 15.2) {
              router.push(`/view/${encodeURIComponent(c.case_key)}`);
            } else {
              map.flyTo({ center: [c.lon, c.lat], zoom: 15.8, pitch: 60, bearing: -16, duration: 800 });
              openCasePopup(map, c);
            }
          };
          const mk = new maplibregl.Marker({ element: el, anchor: "bottom", offset: [0, -10] })
            .setLngLat([c.lon, c.lat])
            .addTo(map);
          markersRef.current.push(mk);
        }
      };

      renderVisibleBadges();
      map.off("moveend", renderVisibleBadges);
      map.on("moveend", renderVisibleBadges);

      // 若選了單一行政區或搜尋特定建案，自動飛過去
      if ((selectedDist !== "全部雙北" || keyword.trim().length >= 2) && filteredCases.length > 0) {
        if (filteredCases.length === 1) {
          map.flyTo({
            center: [filteredCases[0].lon, filteredCases[0].lat],
            zoom: 15.8,
            pitch: 60,
            duration: 850,
          });
        } else {
          const avgLon = filteredCases.reduce((s, x) => s + x.lon, 0) / filteredCases.length;
          const avgLat = filteredCases.reduce((s, x) => s + x.lat, 0) / filteredCases.length;
          map.flyTo({ center: [avgLon, avgLat], zoom: 13.8, pitch: 56, duration: 850 });
        }
      }
    };

    updateLayers();
  }, [mapReady, filteredCases, selectedDist, keyword, router]);

  const toggle3D = () => {
    const map = mapRef.current;
    if (!map) return;
    const next = !is3D;
    setIs3D(next);
    map.easeTo({ pitch: next ? 56 : 0, bearing: next ? -16 : 0, duration: 650 });
  };

  const cycleBasemap = () => {
    const map = mapRef.current;
    if (!map) return;
    const next = (basemapIdx + 1) % BASEMAPS.length;
    setBasemapIdx(next);
    BASEMAPS.forEach((bm, idx) => {
      if (map.getLayer(bm.id)) {
        map.setLayoutProperty(bm.id, "visibility", idx === next ? "visible" : "none");
      }
    });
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
          已建置 <b>{filteredCases.length}</b> 棟 3D 實登大樓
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
            {BASEMAPS[basemapIdx].label}
          </button>
        </div>

        {/* 左下角：對標參考圖的「低於區均價 ━━━ 高於區均價」紅綠漸層色條圖例 */}
        <div className="mkt-legend">
          <span>低於區均價</span>
          <i className="mkt-legend-bar" />
          <span>高於區均價</span>
          <span className="mkt-legend-sep">｜</span>
          <span className="mkt-legend-gray">■ 無近期實登</span>
        </div>
      </div>
    </section>
  );
}
