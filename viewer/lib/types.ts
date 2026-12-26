export type UnitStatus = "available" | "reserved" | "sold" | "hidden";

/** 對應 Supabase public.project_models + projects + case_geo_cache 聚合 */
export type ProjectModel = {
  case_key: string;
  display_name: string | null;
  building_model_url: string | null;
  latitude: number | null;
  longitude: number | null;
  max_floor: number | null;
  model_version: string | null;
  is_published: boolean;
  district?: string | null;
  land_no?: string | null;
  doorplate?: string | null;
  builder?: string | null;
  total_units?: number | null;
};

/** 對應 Supabase public.project_units_3d */
export type ProjectUnit = {
  case_key: string;
  building: string | null;
  floor: number;
  unit_no: string;
  unit_type: string | null;
  area_ping: number | null;
  total_price: number | null;
  unit_price: number | null;
  status: UnitStatus;
  object_name: string | null;
  model_url: string | null;
  floorplan_url: string | null;
  view_direction: string | null;
  has_lvr?: boolean;
};

/** 對應 Supabase public.sales_boards（銷售電子表板） */
export type SalesBoardSlide = {
  id: string;
  category: string; // 地段環境 | 卡司團隊 | 平面圖 | 建材配備 | 樣品屋 | 公設 | 室外
  title: string;
  image_url: string;
  caption?: string;
};

/** 該案實價登錄統計摘要 */
export type LvrSummary = {
  tx_count: number;
  avg_unit_price: number | null;
  min_unit_price: number | null;
  max_unit_price: number | null;
  avg_total_price: number | null;
  recent_date: string | null;
};

export type ViewerData = {
  project: ProjectModel;
  units: ProjectUnit[];
  salesBoards: SalesBoardSlide[];
  lvrSummary: LvrSummary;
  /** true 表示資料來自內建示範資料，而非 Supabase */
  isDemo: boolean;
};

export type PoiCategory =
  | "all"
  | "transport"
  | "market"
  | "school"
  | "park"
  | "hospital"
  | "shopping"
  | "civic"
  | "parking"
  | "landmark";

export type PoiItem = {
  id: string;
  name: string;
  category: Exclude<PoiCategory, "all">;
  subType: string;
  lat: number;
  lon: number;
  distanceM: number;
  walkMin: number;
  badge?: string;
  is24h?: boolean;
  note?: string;
};

export type NeighborBuilding = {
  id: string;
  heightM: number;
  floors: number;
  distanceM: number;
  polygon: Array<[number, number]>; // [lon, lat]
};

export type WeatherCondition = "clear" | "cloudy" | "rain" | "storm";

export type WeatherInfo = {
  temperatureC: number;
  condition: WeatherCondition;
  label: string;
  rainIntensity: number; // 0 ~ 1
  localTimeText: string;
  isLive: boolean;
};

export type SunSeason = "today" | "summer" | "winter";

export type AdvisorAction =
  | { type: "route"; poiId: string; poiName: string }
  | { type: "open_map"; category?: PoiCategory }
  | { type: "focus_floor"; floor: number }
  | { type: "open_appointment" }
  | { type: "simulate_day" }
  | { type: "toggle_sun"; minutes?: number };

export type AdvisorMessage = {
  id: string;
  role: "user" | "assistant";
  headline?: string;
  text: string;
  sourceNote?: string;
  action?: AdvisorAction;
  createdAt: number;
};

export const STATUS_LABEL: Record<UnitStatus, string> = {
  available: "可售",
  reserved: "保留中",
  sold: "已售",
  hidden: "未公開",
};

export const STATUS_COLOR: Record<UnitStatus, string> = {
  available: "#d4a644",
  reserved: "#3b82f6",
  sold: "#8fa0b5",
  hidden: "#64748b",
};

export const POI_CATEGORIES: Array<{ key: PoiCategory; label: string }> = [
  { key: "all", label: "全部" },
  { key: "transport", label: "交通" },
  { key: "market", label: "買菜" },
  { key: "school", label: "學校" },
  { key: "park", label: "公園" },
  { key: "hospital", label: "看醫生" },
  { key: "shopping", label: "逛街" },
  { key: "civic", label: "辦事" },
  { key: "parking", label: "停車" },
  { key: "landmark", label: "重大建設" },
];

/** 戶別在 3D 場景中的唯一鍵 */
export function unitId(unit: ProjectUnit): string {
  return `${unit.building ?? "A"}-${unit.floor}-${unit.unit_no}`;
}
