export type UnitStatus = "available" | "reserved" | "sold" | "hidden";

/** 對應 Supabase public.project_models */
export type ProjectModel = {
  case_key: string;
  display_name: string | null;
  building_model_url: string | null;
  latitude: number | null;
  longitude: number | null;
  max_floor: number | null;
  model_version: string | null;
  is_published: boolean;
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
};

export type ViewerData = {
  project: ProjectModel;
  units: ProjectUnit[];
  /** true 表示資料來自內建示範資料，而非 Supabase */
  isDemo: boolean;
};

export const STATUS_LABEL: Record<UnitStatus, string> = {
  available: "可售",
  reserved: "保留中",
  sold: "已售",
  hidden: "未公開",
};

export const STATUS_COLOR: Record<UnitStatus, string> = {
  available: "#c9a227",
  reserved: "#3b82f6",
  sold: "#8ea0b8",
  hidden: "#4b5a70",
};

/** 戶別在 3D 場景中的唯一鍵 */
export function unitId(unit: ProjectUnit): string {
  return `${unit.building ?? "A"}-${unit.floor}-${unit.unit_no}`;
}
