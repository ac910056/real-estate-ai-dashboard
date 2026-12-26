import * as maplibregl from "maplibre-gl";

let workerConfigured = false;

/** 確保 Next.js 打包環境下 MapLibre GL v6 Web Worker 指向 /public/maplibre-gl-worker.mjs，不致 404 */
export function ensureMapLibreWorker(): void {
  if (workerConfigured || typeof window === "undefined") return;
  try {
    maplibregl.setWorkerUrl("/maplibre-gl-worker.mjs");
    workerConfigured = true;
  } catch {
    // ignore if already initialized
  }
}

export const CLEAN_VECTOR_STYLE_URL = "https://tiles.openfreemap.org/styles/positron";

export const NLSC_RASTER_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    nlsc: {
      type: "raster",
      tiles: [
        "https://wmts.nlsc.gov.tw/wmts/EMAP/default/GoogleMapsCompatible/{z}/{y}/{x}",
      ],
      tileSize: 256,
      attribution: "內政部國土測繪中心",
    },
  },
  layers: [{ id: "nlsc-base", type: "raster", source: "nlsc" }],
};

export const SAT_RASTER_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    sat: {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      ],
      tileSize: 256,
      attribution: "Esri World Imagery",
    },
  },
  layers: [{ id: "sat-base", type: "raster", source: "sat" }],
};

/**
 * 將 OpenFreeMap Positron 向量底圖客製為對標精品 3D 實登地圖的「極簡冰藍灰白」配色：
 * - 淡冰藍灰底色 (#EDF2F7)、柔和薄荷綠公園 (#D2EAD6)、清透水藍河道 (#C9E2F6)
 * - 純白馬路 (#FFFFFF) 與乾淨淡灰邊線 (#D8E1EC)
 * - 路名全面優先繁體中文 (name:zh-Hant / name:zh / name)
 * - 自動將全雙北既有的真實建築 footprint 以淺灰 3D 方塊立體化 (city-3d-buildings)
 */
export function beautifyCleanVectorStyle(map: maplibregl.Map): void {
  const style = map.getStyle();
  if (!style || !Array.isArray(style.layers)) return;

  const setPaint = (id: string, prop: string, val: unknown) => {
    try {
      if (map.getLayer(id)) map.setPaintProperty(id, prop as never, val as never);
    } catch {
      // ignore incompatible layer property
    }
  };
  const setLayout = (id: string, prop: string, val: unknown) => {
    try {
      if (map.getLayer(id)) map.setLayoutProperty(id, prop as never, val as never);
    } catch {
      // ignore
    }
  };

  setPaint("background", "background-color", "#EDF2F7");
  setPaint("landuse_residential", "fill-color", "#E6EDF4");
  setPaint("landuse_residential", "fill-opacity", 0.55);
  setPaint("park", "fill-color", "#D3ECD7");
  setPaint("park", "fill-opacity", 0.85);
  setPaint("landcover_wood", "fill-color", "#CBE6D0");
  setPaint("landcover_wood", "fill-opacity", 0.72);
  setPaint("water", "fill-color", "#C8E1F5");
  setPaint("waterway", "line-color", "#C8E1F5");
  setPaint("building", "fill-color", "#D7DFE8");
  setPaint("building", "fill-opacity", 0.72);

  // 純白清爽道路 + 柔灰路邊線
  setPaint("highway_path", "line-color", "#F4F7FA");
  setPaint("highway_minor", "line-color", "#FFFFFF");
  setPaint("highway_major_casing", "line-color", "#D6DFEA");
  setPaint("highway_major_inner", "line-color", "#FFFFFF");
  setPaint("highway_major_subtle", "line-color", "#F8FAFC");
  setPaint("highway_motorway_casing", "line-color", "#CBD6E4");
  setPaint("highway_motorway_inner", "line-color", "#FFFFFF");
  setPaint("highway_motorway_subtle", "line-color", "#F1F5F9");
  setPaint("highway_motorway_bridge_casing", "line-color", "#CBD6E4");
  setPaint("highway_motorway_bridge_inner", "line-color", "#FFFFFF");

  // 隱藏多餘英文公路盾牌，將路名與地名統一改為繁體中文優先、柔灰清晰風格
  const zhTextExpr: maplibregl.ExpressionSpecification = [
    "coalesce",
    ["get", "name:zh-Hant"],
    ["get", "name:zh"],
    ["get", "name"],
  ];

  for (const layer of style.layers) {
    if (layer.id.includes("shield")) {
      setLayout(layer.id, "visibility", "none");
      continue;
    }
    if (layer.type === "symbol") {
      if (
        layer.id.startsWith("highway-name") ||
        layer.id.startsWith("label_") ||
        layer.id.startsWith("water_") ||
        layer.id.startsWith("waterway_")
      ) {
        setLayout(layer.id, "text-field", zhTextExpr);
        setPaint(layer.id, "text-color", "#4B5D73");
        setPaint(layer.id, "text-halo-color", "rgba(255,255,255,0.92)");
        setPaint(layer.id, "text-halo-width", 1.5);
      }
    }
  }

  // 在文字圖層下方疊入「全雙北既有城市 3D 淺灰建築灰模」，呈現高級實體建築模型質感
  if (map.getSource("openmaptiles") && !map.getLayer("city-3d-buildings")) {
    const firstSymbol = style.layers.find((l) => l.type === "symbol")?.id;
    try {
      map.addLayer(
        {
          id: "city-3d-buildings",
          type: "fill-extrusion",
          source: "openmaptiles",
          "source-layer": "building",
          minzoom: 13.6,
          paint: {
            "fill-extrusion-color": "#D4DCE6",
            "fill-extrusion-height": [
              "interpolate",
              ["linear"],
              ["zoom"],
              13.6,
              0,
              14.2,
              ["coalesce", ["get", "render_height"], 11],
            ],
            "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0],
            "fill-extrusion-opacity": 0.78,
            "fill-extrusion-vertical-gradient": true,
          },
        },
        firstSymbol,
      );
    } catch {
      // ignore if source-layer absent
    }
  }

  // 在極簡底圖上呈現清晰繁體中文重要設施文字：醫院、學校、公園、運動場、圖書館
  if (map.getSource("openmaptiles") && !map.getLayer("clean-park-labels")) {
    try {
      map.addLayer({
        id: "clean-park-labels",
        type: "symbol",
        source: "openmaptiles",
        "source-layer": "park",
        minzoom: 12.6,
        layout: {
          "text-field": ["concat", "🌳 ", zhTextExpr],
          "text-font": ["Noto Sans Regular"],
          "text-size": ["interpolate", ["linear"], ["zoom"], 12.6, 10.5, 15.5, 12.5],
          "text-max-width": 8,
          "text-padding": 6,
        },
        paint: {
          "text-color": "#2D7A4F",
          "text-halo-color": "rgba(255,255,255,0.95)",
          "text-halo-width": 1.6,
        },
      });
    } catch {
      // ignore
    }
  }

  if (map.getSource("openmaptiles") && !map.getLayer("clean-poi-labels")) {
    try {
      map.addLayer({
        id: "clean-poi-labels",
        type: "symbol",
        source: "openmaptiles",
        "source-layer": "poi",
        minzoom: 13.4,
        filter: [
          "any",
          ["in", ["get", "class"], ["literal", ["hospital", "school", "college", "park", "stadium", "pitch", "library"]]],
          ["in", ["get", "subclass"], ["literal", ["hospital", "clinic", "school", "university", "college", "park", "garden", "stadium", "sports_centre", "pitch", "playground", "library"]]],
        ],
        layout: {
          "text-field": [
            "concat",
            [
              "match",
              ["get", "class"],
              "hospital", "🏥 ",
              "school", "🏫 ",
              "college", "🎓 ",
              "park", "🌳 ",
              "stadium", "🏟️ ",
              "pitch", "🏟️ ",
              "library", "📚 ",
              "📍 ",
            ],
            zhTextExpr,
          ],
          "text-font": ["Noto Sans Regular"],
          "text-size": ["interpolate", ["linear"], ["zoom"], 13.4, 10.5, 16, 12],
          "text-max-width": 8,
          "text-padding": 5,
        },
        paint: {
          "text-color": [
            "match",
            ["get", "class"],
            "hospital", "#B91C1C",
            "school", "#1D4ED8",
            "college", "#1D4ED8",
            "park", "#2D7A4F",
            "stadium", "#7C3AED",
            "pitch", "#7C3AED",
            "#475569",
          ],
          "text-halo-color": "rgba(255,255,255,0.96)",
          "text-halo-width": 1.7,
        },
      });
    } catch {
      // ignore
    }
  }
}

/** 切換真正純 2D（隱藏全部 3D 擠出建築與灰模）vs 3D 立體大樓模式 */
export function applyMapDimensionMode(
  map: maplibregl.Map,
  is3D: boolean,
  extrusionLayerIds: string[],
  flat2dLayerIds: string[] = [],
): void {
  const vis3d = is3D ? "visible" : "none";
  const vis2d = is3D ? "none" : "visible";
  for (const id of ["city-3d-buildings", ...extrusionLayerIds]) {
    try {
      if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", vis3d as never);
    } catch {
      // ignore
    }
  }
  for (const id of flat2dLayerIds) {
    try {
      if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", vis2d as never);
    } catch {
      // ignore
    }
  }
}

/**
 * 將每棟建案大樓拆為：
 * 1) 主體高樓 (height_m)
 * 2) 樓頂薄收邊冠 (roof_base ~ roof_top)
 * 3) 每 3 層微亮白色玻璃分層線 (bands)
 * 全部使用原生 fill-extrusion-color，在所有瀏覽器與 MapLibre v4/v5 皆 100% 清晰立體、絕不隱形。
 */
export function buildLayeredBuildingFeatures(
  items: Array<{
    case_key: string;
    ring: Array<[number, number]>;
    floors: number;
    price_tier: "high" | "low" | "none" | "hero";
    color: string;
  }>,
): {
  bodies: GeoJSON.FeatureCollection;
  bands: GeoJSON.FeatureCollection;
  roofs: GeoJSON.FeatureCollection;
} {
  const bodies: GeoJSON.Feature[] = [];
  const bands: GeoJSON.Feature[] = [];
  const roofs: GeoJSON.Feature[] = [];

  for (const item of items) {
    const floors = Math.max(item.floors || 14, 4);
    const heightM = Math.round(floors * 4.2);

    // 外圈略擴 1.035 做橫向白色玻璃樓板光帶，讓立體建築一看就有窗格層次感
    const cx =
      item.ring.slice(0, 4).reduce((s, p) => s + p[0], 0) / 4;
    const cy =
      item.ring.slice(0, 4).reduce((s, p) => s + p[1], 0) / 4;
    const bandRing = item.ring.map(([x, y]) => [
      cx + (x - cx) * 1.04,
      cy + (y - cy) * 1.04,
    ]);

    bodies.push({
      type: "Feature",
      geometry: { type: "Polygon", coordinates: [item.ring] },
      properties: {
        case_key: item.case_key,
        price_tier: item.price_tier,
        color: item.color,
        height_m: heightM,
      },
    });

    roofs.push({
      type: "Feature",
      geometry: { type: "Polygon", coordinates: [bandRing] },
      properties: {
        case_key: item.case_key,
        base_m: Math.max(heightM - 1.2, 1),
        height_m: heightM + 1.0,
      },
    });

    // 每 4 層加一道透亮樓板環（控制 feature 總量兼顧極致美觀與千案 60fps）
    const step = floors >= 24 ? 5 : 4;
    for (let f = step; f < floors; f += step) {
      const bm = f * 4.2;
      bands.push({
        type: "Feature",
        geometry: { type: "Polygon", coordinates: [bandRing] },
        properties: {
          case_key: item.case_key,
          base_m: bm,
          height_m: bm + 0.9,
        },
      });
    }
  }

  return {
    bodies: { type: "FeatureCollection", features: bodies },
    bands: { type: "FeatureCollection", features: bands },
    roofs: { type: "FeatureCollection", features: roofs },
  };
}
