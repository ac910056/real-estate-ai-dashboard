import type { LvrSummary, ProjectModel, ProjectUnit, SalesBoardSlide, ViewerData } from "./types";

const DEFAULT_UNIT_TEMPLATES: Array<{
  suffix: string;
  rooms: string;
  area: number;
  priceFactor: number;
  view: string;
}> = [
  { suffix: "1", rooms: "3房2廳2衛", area: 34.2, priceFactor: 1.01, view: "東・景觀面" },
  { suffix: "2", rooms: "2房2廳1衛", area: 25.4, priceFactor: 1.03, view: "東南・中庭" },
  { suffix: "3", rooms: "3房2廳2衛", area: 34.8, priceFactor: 0.99, view: "南・街廓" },
  { suffix: "4", rooms: "2房2廳1衛", area: 28.6, priceFactor: 1.0, view: "西南・公園" },
  { suffix: "5", rooms: "3房2廳2衛", area: 34.5, priceFactor: 1.04, view: "西・河岸視野" },
  { suffix: "6", rooms: "2房1廳1衛", area: 22.1, priceFactor: 1.02, view: "西北・角間" },
  { suffix: "7", rooms: "3房2廳2衛", area: 36.0, priceFactor: 1.02, view: "北・市景" },
  { suffix: "8", rooms: "2房2廳1衛", area: 26.3, priceFactor: 0.98, view: "東北・靜巷" },
];

export function buildProceduralUnitsForCase(opts: {
  caseKey: string;
  maxFloor?: number | null;
  avgUnitPrice?: number | null;
  buildingCount?: number;
  unitsPerFloor?: number;
}): ProjectUnit[] {
  const floors = Math.max(8, Math.min(Number(opts.maxFloor) || 24, 38));
  const basePrice = Number(opts.avgUnitPrice) > 20 ? Number(opts.avgUnitPrice) : 78.5;
  const bCount = Math.max(1, Math.min(opts.buildingCount ?? (floors >= 18 ? 3 : 2), 3));
  const buildings = ["A", "B", "C"].slice(0, bCount);
  const perFloor = Math.max(4, Math.min(opts.unitsPerFloor ?? 8, 8));
  const templates = DEFAULT_UNIT_TEMPLATES.slice(0, perFloor);

  const units: ProjectUnit[] = [];
  for (const building of buildings) {
    for (let floor = 2; floor <= floors; floor += 1) {
      for (const [index, tpl] of templates.entries()) {
        const seed = (floor * 11 + index * 7 + building.charCodeAt(0) * 3) % 10;
        const status: ProjectUnit["status"] =
          seed < 5 ? "available" : seed < 7 ? "reserved" : "sold";
        const floorPremium = 1 + (floor - 2) * 0.0045;
        const unitPrice = Number((basePrice * tpl.priceFactor * floorPremium).toFixed(1));
        const totalPrice = Math.round(unitPrice * tpl.area);

        units.push({
          case_key: opts.caseKey,
          building,
          floor,
          unit_no: `${building}${tpl.suffix}`,
          unit_type: tpl.rooms,
          area_ping: tpl.area,
          unit_price: unitPrice,
          total_price: totalPrice,
          status,
          object_name: `${building}_${floor}_${building}${tpl.suffix}`,
          model_url: null,
          floorplan_url: null,
          view_direction: tpl.view,
          has_lvr: status === "sold" || seed === 2,
        });
      }
    }
  }
  return units;
}

export function buildDefaultSalesBoards(caseName: string, district: string): SalesBoardSlide[] {
  const makeCardSvg = (title: string, subtitle: string, bg1: string, bg2: string, tag: string) =>
    `data:image/svg+xml;utf8,${encodeURIComponent(
      `<svg xmlns="http://www.w3.org/2000/svg" width="800" height="520" viewBox="0 0 800 520">
        <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="${bg1}"/><stop offset="100%" stop-color="${bg2}"/></linearGradient></defs>
        <rect width="800" height="520" fill="url(#g)"/>
        <rect x="44" y="42" width="128" height="32" rx="16" fill="rgba(255,255,255,0.18)"/>
        <text x="108" y="63" text-anchor="middle" fill="#fff" font-size="14" font-family="sans-serif" font-weight="700">${tag}</text>
        <text x="44" y="250" fill="#fff" font-size="42" font-family="sans-serif" font-weight="800">${title}</text>
        <text x="44" y="302" fill="rgba(255,255,255,0.85)" font-size="22" font-family="sans-serif">${subtitle}</text>
        <line x1="44" y1="340" x2="260" y2="340" stroke="#d4a644" stroke-width="4"/>
        <text x="44" y="468" fill="rgba(255,255,255,0.65)" font-size="15" font-family="sans-serif">可於 Streamlit「銷售電子表板」上傳實景圖或 PDF 自動覆蓋</text>
      </svg>`,
    )}`;

  return [
    {
      id: "default-showroom",
      category: "樣品屋",
      title: `${caseName}｜精品樣品屋`,
      caption: "3房雙面採光客餐廳、大尺度景觀陽台配置。",
      image_url: makeCardSvg("精品樣品屋實景", `${caseName} · 挑高開闊格局`, "#1e3a5f", "#0f172a", "樣品屋"),
    },
    {
      id: "default-floorplan",
      category: "平面圖",
      title: `${caseName}｜全區標準層平面`,
      caption: "三棟單層八戶配雙部高速電梯，方正無暗房。",
      image_url: makeCardSvg("標準層平面配置", "22–36 坪｜2房至3房高坪效", "#334155", "#1e293b", "平面圖"),
    },
    {
      id: "default-location",
      category: "地段環境",
      title: `${district || "雙北核心"}｜地段與生活圈`,
      caption: "緊鄰捷運站、公園綠地與成熟商圈，步行即享全機能。",
      image_url: makeCardSvg("地段環境優勢", `${district || "雙北核心"} · 交通與學區`, "#0f766e", "#134e4a", "地段環境"),
    },
    {
      id: "default-amenities",
      category: "公設",
      title: "星級迎賓大廳與公設",
      caption: "挑高門廳、交誼閱覽室、健身房與空中花園。",
      image_url: makeCardSvg("全齡飯店公設", "挑高門廳 · 健身房 · 空中花園", "#78350f", "#451a03", "公設"),
    },
    {
      id: "default-team",
      category: "卡司團隊",
      title: "國際建築設計卡司",
      caption: "建築師、結構技師、公設與燈光美學團隊聯手擘劃。",
      image_url: makeCardSvg("建築設計卡司團隊", "結構安全 × 立面美學 × 景觀設計", "#1e293b", "#090d16", "卡司團隊"),
    },
    {
      id: "default-material",
      category: "建材配備",
      title: "嚴選日歐精品建材",
      caption: "全室降噪地板、複層氣密窗、淨水設備與德日衛浴廚具。",
      image_url: makeCardSvg("精選建材與配備", "結構制震 · 廚具衛浴 · 智慧門禁", "#3f3f46", "#18181b", "建材配備"),
    },
  ];
}

export const DEMO_PROJECT: ProjectModel = {
  case_key: "demo",
  display_name: "板橋府中旗艦案｜自主賞屋 3D",
  building_model_url: null,
  latitude: 25.0085,
  longitude: 121.4593,
  max_floor: 24,
  model_version: "phase3-demo",
  is_published: true,
  district: "新北市板橋區",
  doorplate: "新北市板橋區重慶路一段",
  total_units: 552,
};

export const DEMO_UNITS: ProjectUnit[] = buildProceduralUnitsForCase({
  caseKey: "demo",
  maxFloor: 24,
  avgUnitPrice: 78.6,
  buildingCount: 3,
  unitsPerFloor: 8,
});

export const DEMO_LVR: LvrSummary = {
  tx_count: 148,
  avg_unit_price: 78.6,
  min_unit_price: 69.4,
  max_unit_price: 89.2,
  avg_total_price: 2580,
  recent_date: "115-02",
};

export const DEMO_DATA: ViewerData = {
  project: DEMO_PROJECT,
  units: DEMO_UNITS,
  salesBoards: buildDefaultSalesBoards(DEMO_PROJECT.display_name || "自主賞屋", DEMO_PROJECT.district || "新北市板橋區"),
  lvrSummary: DEMO_LVR,
  isDemo: true,
};
