import type { ProjectModel, ProjectUnit, ViewerData } from "./types";

/**
 * 示範資料：三棟、每棟每層 4 戶，樓高 14 層。
 * 用途是讓 3D 場景在還沒有真實建案資料時就能運作與驗收互動。
 */

const FLOORS = 14;
const BUILDINGS = ["A", "B", "C"] as const;

const UNIT_TYPES: Array<{
  suffix: string;
  rooms: string;
  area: number;
  price: number;
  view: string;
}> = [
  { suffix: "1", rooms: "3房2廳2衛", area: 33.76, price: 78.4, view: "東北" },
  { suffix: "2", rooms: "2房2廳1衛", area: 26.18, price: 79.8, view: "東南" },
  { suffix: "3", rooms: "3房2廳2衛", area: 41.52, price: 76.2, view: "西南" },
  { suffix: "4", rooms: "4房2廳2衛", area: 52.4, price: 74.5, view: "西北" },
];

function buildDemoUnits(): ProjectUnit[] {
  const units: ProjectUnit[] = [];

  for (const building of BUILDINGS) {
    for (let floor = 1; floor <= FLOORS; floor += 1) {
      for (const [index, type] of UNIT_TYPES.entries()) {
        // 用固定規則產生可售／保留／已售的分布，讓畫面有層次
        const seed = (floor * 7 + index * 13 + building.charCodeAt(0)) % 10;
        const status: ProjectUnit["status"] =
          seed < 5 ? "available" : seed < 7 ? "reserved" : "sold";

        // 樓層越高單價越高
        const floorPremium = 1 + (floor - 1) * 0.004;
        const unitPrice = Number((type.price * floorPremium).toFixed(1));

        units.push({
          case_key: "demo",
          building,
          floor,
          unit_no: `${building}${type.suffix}`,
          unit_type: type.rooms,
          area_ping: type.area,
          unit_price: unitPrice,
          total_price: Number((unitPrice * type.area).toFixed(0)),
          status,
          object_name: `${building}_${floor}_${building}${type.suffix}`,
          model_url: null,
          floorplan_url: null,
          view_direction: type.view,
        });
      }
    }
  }

  return units;
}

export const DEMO_PROJECT: ProjectModel = {
  case_key: "demo",
  display_name: "示範建案｜自主賞屋 3D",
  building_model_url: null,
  latitude: 25.0124,
  longitude: 121.4637,
  max_floor: FLOORS,
  model_version: "demo",
  is_published: true,
};

export const DEMO_UNITS: ProjectUnit[] = buildDemoUnits();

export const DEMO_DATA: ViewerData = {
  project: DEMO_PROJECT,
  units: DEMO_UNITS,
  isDemo: true,
};
