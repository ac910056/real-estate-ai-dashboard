import {
  buildDefaultSalesBoards,
  buildProceduralUnitsForCase,
  DEMO_DATA,
  DEMO_PROJECT,
} from "./demo";
import { isSupabaseConfigured, supabase } from "./supabase";
import type { LvrSummary, ProjectModel, ProjectUnit, SalesBoardSlide, ViewerData } from "./types";

const PROJECT_COLUMNS =
  "case_key, display_name, building_model_url, latitude, longitude, max_floor, model_version, is_published";

const UNIT_COLUMNS =
  "case_key, building, floor, unit_no, unit_type, area_ping, total_price, unit_price, status, object_name, model_url, floorplan_url, view_direction";

function parseFloorNumber(raw: unknown): number | null {
  if (raw === null || raw === undefined) return null;
  if (typeof raw === "number" && Number.isFinite(raw) && raw >= 2 && raw <= 60) return Math.round(raw);
  const s = String(raw);
  const m = s.match(/地上\s*(\d+)/) || s.match(/(\d+)\s*[F層樓]/i) || s.match(/^(\d+)$/);
  if (m) {
    const v = Number(m[1]);
    if (v >= 2 && v <= 60) return v;
  }
  return null;
}

function normalizeProject(row: Record<string, unknown>): ProjectModel {
  return {
    case_key: String(row.case_key ?? ""),
    display_name: (row.display_name as string | null) ?? null,
    building_model_url: (row.building_model_url as string | null) ?? null,
    latitude: row.latitude === null || row.latitude === undefined ? null : Number(row.latitude),
    longitude: row.longitude === null || row.longitude === undefined ? null : Number(row.longitude),
    max_floor: parseFloorNumber(row.max_floor),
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

/** 首頁用：列出已發布建案，並合併已精準定位的雙北熱門案 */
export async function listProjects(): Promise<ProjectModel[]> {
  if (!isSupabaseConfigured || !supabase) return [DEMO_PROJECT];

  const [modelsRes, geoRes] = await Promise.all([
    supabase
      .from("project_models")
      .select(PROJECT_COLUMNS)
      .eq("is_published", true)
      .order("case_key", { ascending: true })
      .limit(100),
    supabase
      .from("case_geo_cache")
      .select("case_key, district, lat, lon, source")
      .in("source", ["manual", "nlsc_landno", "nlsc_doorplate", "arcgis"])
      .order("updated_at", { ascending: false })
      .limit(36),
  ]);

  const map = new Map<string, ProjectModel>();
  for (const row of modelsRes.data ?? []) {
    const p = normalizeProject(row as Record<string, unknown>);
    if (p.case_key) map.set(p.case_key, p);
  }

  for (const g of geoRes.data ?? []) {
    const key = String((g as Record<string, unknown>).case_key ?? "").trim();
    if (!key || key.includes("?")) continue;
    const lat = Number((g as Record<string, unknown>).lat);
    const lon = Number((g as Record<string, unknown>).lon);
    const district = String((g as Record<string, unknown>).district ?? "");
    const existing = map.get(key);
    if (existing) {
      existing.latitude = existing.latitude ?? (Number.isFinite(lat) ? lat : null);
      existing.longitude = existing.longitude ?? (Number.isFinite(lon) ? lon : null);
      existing.district = existing.district || district || null;
    } else if (Number.isFinite(lat) && Number.isFinite(lon)) {
      map.set(key, {
        case_key: key,
        display_name: key,
        building_model_url: null,
        latitude: lat,
        longitude: lon,
        max_floor: null,
        model_version: "auto-3d",
        is_published: true,
        district: district || null,
      });
    }
  }

  const list = Array.from(map.values());
  if (list.length === 0) return [DEMO_PROJECT];
  return [DEMO_PROJECT, ...list.filter((x) => x.case_key !== "demo")];
}

/** 抓取該案銷售電子表板素材 */
async function fetchSalesBoards(caseKey: string, displayName: string, district: string): Promise<SalesBoardSlide[]> {
  const defaults = buildDefaultSalesBoards(displayName, district);
  if (!isSupabaseConfigured || !supabase) return defaults;
  try {
    const { data } = await supabase
      .from("sales_boards")
      .select("id, category, title, image_url, caption, sort_order")
      .eq("case_key", caseKey)
      .order("sort_order", { ascending: true })
      .limit(60);

    if (!data || data.length === 0) return defaults;
    const custom: SalesBoardSlide[] = data
      .filter((r) => Boolean((r as Record<string, unknown>).image_url))
      .map((r) => {
        const rec = r as Record<string, unknown>;
        return {
          id: String(rec.id ?? Math.random()),
          category: String(rec.category ?? "地段環境"),
          title: String(rec.title ?? displayName),
          image_url: String(rec.image_url ?? ""),
          caption: rec.caption ? String(rec.caption) : undefined,
        };
      });
    return custom.length > 0 ? [...custom, ...defaults] : defaults;
  } catch {
    return defaults;
  }
}

/** 抓取該案實價登錄統計摘要 */
async function fetchLvrSummary(caseKey: string): Promise<LvrSummary> {
  const empty: LvrSummary = {
    tx_count: 0,
    avg_unit_price: null,
    min_unit_price: null,
    max_unit_price: null,
    avg_total_price: null,
    recent_date: null,
  };
  if (!isSupabaseConfigured || !supabase) return empty;
  try {
    const { data } = await supabase
      .from("lvr_transactions")
      .select("unit_price, total_price, tx_date")
      .eq("case_name", caseKey)
      .limit(500);
    if (!data || data.length === 0) return empty;

    const unitPrices: number[] = [];
    const totalPrices: number[] = [];
    let recentDate: string | null = null;

    for (const row of data) {
      const r = row as Record<string, unknown>;
      const up = Number(r.unit_price);
      const tp = Number(r.total_price);
      if (Number.isFinite(up) && up > 15 && up < 500) unitPrices.push(up);
      if (Number.isFinite(tp) && tp > 200 && tp < 100000) totalPrices.push(tp);
      const d = r.tx_date ? String(r.tx_date) : null;
      if (d && (!recentDate || d > recentDate)) recentDate = d;
    }

    const avgUp =
      unitPrices.length > 0
        ? Number((unitPrices.reduce((a, b) => a + b, 0) / unitPrices.length).toFixed(1))
        : null;
    const avgTp =
      totalPrices.length > 0
        ? Math.round(totalPrices.reduce((a, b) => a + b, 0) / totalPrices.length)
        : null;

    return {
      tx_count: data.length,
      avg_unit_price: avgUp,
      min_unit_price: unitPrices.length > 0 ? Number(Math.min(...unitPrices).toFixed(1)) : null,
      max_unit_price: unitPrices.length > 0 ? Number(Math.max(...unitPrices).toFixed(1)) : null,
      avg_total_price: avgTp,
      recent_date: recentDate,
    };
  } catch {
    return empty;
  }
}

/**
 * 取得單一建案的完整 Phase 3 自主賞屋 3D 資料。
 * 自動整合：project_models + projects + case_geo_cache + project_units_3d + lvr_transactions + sales_boards
 */
export async function getViewerData(rawCaseKey: string): Promise<ViewerData> {
  const caseKey = rawCaseKey.trim();
  if (caseKey === "demo" || !isSupabaseConfigured || !supabase) {
    return {
      ...DEMO_DATA,
      project: { ...DEMO_PROJECT, case_key: caseKey || "demo" },
    };
  }

  const [modelRes, projRes, geoRes, unitRes, lvrSummary] = await Promise.all([
    supabase.from("project_models").select(PROJECT_COLUMNS).eq("case_key", caseKey).maybeSingle(),
    supabase
      .from("projects")
      .select("case_name, district, floors, total_units, builder, land_no, address, lat, lon")
      .eq("case_name", caseKey)
      .maybeSingle(),
    supabase
      .from("case_geo_cache")
      .select("district, lat, lon, query_text, source")
      .eq("case_key", caseKey)
      .maybeSingle(),
    supabase
      .from("project_units_3d")
      .select(UNIT_COLUMNS)
      .eq("case_key", caseKey)
      .neq("status", "hidden")
      .order("building", { ascending: true })
      .order("floor", { ascending: true })
      .order("unit_no", { ascending: true })
      .limit(5000),
    fetchLvrSummary(caseKey),
  ]);

  const modelRow = modelRes.data as Record<string, unknown> | null;
  const projRow = projRes.data as Record<string, unknown> | null;
  const geoRow = geoRes.data as Record<string, unknown> | null;

  const hasAnyCloudRecord = Boolean(modelRow || projRow || geoRow || lvrSummary.tx_count > 0);

  const baseProject: ProjectModel = modelRow
    ? normalizeProject(modelRow)
    : {
        case_key: caseKey,
        display_name: caseKey,
        building_model_url: null,
        latitude: null,
        longitude: null,
        max_floor: null,
        model_version: "phase3-auto",
        is_published: true,
      };

  // 補齊座標（優先順序：case_geo_cache 精準定位 → project_models → projects → 板橋府中保底）
  const geoLat = geoRow ? Number(geoRow.lat) : NaN;
  const geoLon = geoRow ? Number(geoRow.lon) : NaN;
  const projLat = projRow ? Number(projRow.lat) : NaN;
  const projLon = projRow ? Number(projRow.lon) : NaN;

  const lat =
    (Number.isFinite(geoLat) && geoLat > 24 && geoLat < 26 ? geoLat : null) ??
    baseProject.latitude ??
    (Number.isFinite(projLat) && projLat > 24 && projLat < 26 ? projLat : null) ??
    25.0085;
  const lon =
    (Number.isFinite(geoLon) && geoLon > 120 && geoLon < 123 ? geoLon : null) ??
    baseProject.longitude ??
    (Number.isFinite(projLon) && projLon > 120 && projLon < 123 ? projLon : null) ??
    121.4593;

  const maxFloor =
    baseProject.max_floor ??
    parseFloorNumber(projRow?.floors) ??
    24;

  const district =
    (geoRow?.district ? String(geoRow.district) : null) ??
    (projRow?.district ? String(projRow.district) : null) ??
    "雙北核心區";

  const project: ProjectModel = {
    ...baseProject,
    display_name: baseProject.display_name || caseKey,
    latitude: lat,
    longitude: lon,
    max_floor: maxFloor,
    district,
    land_no: projRow?.land_no ? String(projRow.land_no) : null,
    doorplate: projRow?.address ? String(projRow.address) : (geoRow?.query_text ? String(geoRow.query_text) : null),
    builder: projRow?.builder ? String(projRow.builder) : null,
    total_units: projRow?.total_units ? Number(projRow.total_units) : null,
  };

  let units: ProjectUnit[] = (unitRes.data ?? []).map((r) =>
    normalizeUnit(r as Record<string, unknown>),
  );

  if (units.length === 0) {
    units = buildProceduralUnitsForCase({
      caseKey,
      maxFloor,
      avgUnitPrice: lvrSummary.avg_unit_price ?? 78.5,
      buildingCount: maxFloor >= 18 ? 3 : 2,
      unitsPerFloor: 8,
    });
  }

  const salesBoards = await fetchSalesBoards(caseKey, project.display_name || caseKey, district);

  return {
    project,
    units,
    salesBoards,
    lvrSummary: lvrSummary.tx_count > 0 ? lvrSummary : DEMO_DATA.lvrSummary,
    isDemo: !hasAnyCloudRecord,
  };
}
