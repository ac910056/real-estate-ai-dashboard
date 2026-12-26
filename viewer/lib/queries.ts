import { DEMO_DATA, DEMO_PROJECT } from "./demo";
import { isSupabaseConfigured, supabase } from "./supabase";
import type { ProjectModel, ProjectUnit, ViewerData } from "./types";

const PROJECT_COLUMNS =
  "case_key, display_name, building_model_url, latitude, longitude, max_floor, model_version, is_published";

const UNIT_COLUMNS =
  "case_key, building, floor, unit_no, unit_type, area_ping, total_price, unit_price, status, object_name, model_url, floorplan_url, view_direction";

function normalizeProject(row: Record<string, unknown>): ProjectModel {
  return {
    case_key: String(row.case_key ?? ""),
    display_name: (row.display_name as string | null) ?? null,
    building_model_url: (row.building_model_url as string | null) ?? null,
    latitude: row.latitude === null || row.latitude === undefined ? null : Number(row.latitude),
    longitude: row.longitude === null || row.longitude === undefined ? null : Number(row.longitude),
    max_floor: row.max_floor === null || row.max_floor === undefined ? null : Number(row.max_floor),
    model_version: (row.model_version as string | null) ?? null,
    is_published: row.is_published !== false,
  };
}

function normalizeUnit(row: Record<string, unknown>): ProjectUnit {
  const status = String(row.status ?? "available");
  return {
    case_key: String(row.case_key ?? ""),
    building: (row.building as string | null) ?? null,
    floor: Number(row.floor ?? 0),
    unit_no: String(row.unit_no ?? ""),
    unit_type: (row.unit_type as string | null) ?? null,
    area_ping: row.area_ping === null || row.area_ping === undefined ? null : Number(row.area_ping),
    total_price:
      row.total_price === null || row.total_price === undefined ? null : Number(row.total_price),
    unit_price:
      row.unit_price === null || row.unit_price === undefined ? null : Number(row.unit_price),
    status:
      status === "sold" || status === "reserved" || status === "hidden" ? status : "available",
    object_name: (row.object_name as string | null) ?? null,
    model_url: (row.model_url as string | null) ?? null,
    floorplan_url: (row.floorplan_url as string | null) ?? null,
    view_direction: (row.view_direction as string | null) ?? null,
  };
}

/** 首頁用：列出已發布的建案 */
export async function listProjects(): Promise<ProjectModel[]> {
  if (!isSupabaseConfigured || !supabase) return [DEMO_PROJECT];

  const { data, error } = await supabase
    .from("project_models")
    .select(PROJECT_COLUMNS)
    .eq("is_published", true)
    .order("case_key", { ascending: true })
    .limit(200);

  if (error || !data || data.length === 0) {
    return [DEMO_PROJECT];
  }

  return data.map((row) => normalizeProject(row as Record<string, unknown>));
}

/**
 * 取得單一建案的 3D 資料。
 * - case_key 為 "demo" 時一律回傳示範資料
 * - Supabase 未設定或查無此建案時，也回退示範資料，避免整頁空白
 */
export async function getViewerData(caseKey: string): Promise<ViewerData> {
  if (caseKey === "demo" || !isSupabaseConfigured || !supabase) {
    return { ...DEMO_DATA, project: { ...DEMO_PROJECT, case_key: caseKey } };
  }

  const { data: projectRow, error: projectError } = await supabase
    .from("project_models")
    .select(PROJECT_COLUMNS)
    .eq("case_key", caseKey)
    .maybeSingle();

  if (projectError || !projectRow) {
    return { ...DEMO_DATA, project: { ...DEMO_PROJECT, case_key: caseKey } };
  }

  const project = normalizeProject(projectRow as Record<string, unknown>);

  const { data: unitRows, error: unitError } = await supabase
    .from("project_units_3d")
    .select(UNIT_COLUMNS)
    .eq("case_key", caseKey)
    .neq("status", "hidden")
    .order("building", { ascending: true })
    .order("floor", { ascending: true })
    .order("unit_no", { ascending: true })
    .limit(5000);

  if (unitError || !unitRows || unitRows.length === 0) {
    return { project, units: [], isDemo: false };
  }

  return {
    project,
    units: unitRows.map((row) => normalizeUnit(row as Record<string, unknown>)),
    isDemo: false,
  };
}
