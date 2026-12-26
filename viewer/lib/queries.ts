import {
  buildDefaultSalesBoards,
  buildProceduralUnitsForCase,
  DEMO_DATA,
  DEMO_PROJECT,
} from "./demo";
import { isSupabaseConfigured, supabase } from "./supabase";
import type {
  LvrSummary,
  MarketCase3D,
  ProjectModel,
  ProjectUnit,
  SalesBoardSlide,
  ViewerData,
} from "./types";

const PROJECT_COLUMNS =
  "case_key, display_name, building_model_url, latitude, longitude, max_floor, model_version, is_published";

const UNIT_COLUMNS =
  "case_key, building, floor, unit_no, unit_type, area_ping, total_price, unit_price, status, object_name, model_url, floorplan_url, view_direction";

const CN_DIGITS: Record<string, number> = {
  零: 0,
  一: 1,
  二: 2,
  三: 3,
  四: 4,
  五: 5,
  六: 6,
  七: 7,
  八: 8,
  九: 9,
};

/** 同時支援阿拉伯數字（"18"、"地上18層"、"18F"）與中文數字（"十八層"、"二十四層"） */
export function parseFloorNumber(raw: unknown, totalUnitsHint?: unknown): number | null {
  if (raw === null || raw === undefined) return null;
  if (typeof raw === "number" && Number.isFinite(raw)) {
    const v = Math.round(raw);
    if (v >= 2 && v <= 55) return v;
    return null;
  }
  const s = String(raw).trim();
  if (!s) return null;

  // 若 projects.floors 歷史資料誤填成 total_units（例如 165、136），過濾掉
  const unitsStr = totalUnitsHint ? String(totalUnitsHint).trim() : "";
  if (unitsStr && s === unitsStr && /^\d+$/.test(s) && Number(s) > 42) {
    return null;
  }

  const m = s.match(/地上\s*(\d+)/) || s.match(/(\d+)\s*[F層樓]/i) || s.match(/^(\d+)$/);
  if (m) {
    const v = Number(m[1]);
    if (v >= 2 && v <= 55) return v;
  }

  const cnMatch = s.match(/([一二三四五六七八九十]+)\s*[層樓]?/);
  if (cnMatch) {
    const token = cnMatch[1];
    let val = 0;
    if (token === "十") {
      val = 10;
    } else if (token.includes("十")) {
      const [left, right] = token.split("十");
      const tens = left ? (CN_DIGITS[left] ?? 0) : 1;
      const ones = right ? (CN_DIGITS[right] ?? 0) : 0;
      val = tens * 10 + ones;
    } else if (token.length === 1 && CN_DIGITS[token] !== undefined) {
      val = CN_DIGITS[token];
    }
    if (val >= 2 && val <= 55) return val;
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

function haversineM(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const R = 6371000;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLon = ((lon2 - lon1) * Math.PI) / 180;
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos((lat1 * Math.PI) / 180) *
      Math.cos((lat2 * Math.PI) / 180) *
      Math.sin(dLon / 2) ** 2;
  return Math.round(R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a)));
}

/** 輕量全雙北 3D 實登行情清單（給首頁 3D 紅綠立體大樓大地圖 & 周邊競品用，附 60 秒記憶體快取） */
/** 全量雙北 3D 實登行情清單（支援民國年篩選 all / 115 / 114，全量分頁精確計算、按年快取 5 分鐘） */
const _marketCacheByYear = new Map<
  string,
  { at: number; items: MarketCase3D[]; districtAvg: Record<string, number>; availableYears: string[] }
>();

export function rocYearToAdBounds(yearKey: string): { gte: string; lte: string } | null {
  const y = Number(yearKey);
  if (!Number.isFinite(y) || y < 100 || y > 130) return null;
  const ad = y + 1911;
  return { gte: `${ad}-01`, lte: `${ad}-12` };
}

export type DealTypeFilter = "presale" | "existing" | "all";

export function normalizeDealType(raw?: string | null): DealTypeFilter {
  if (raw === "existing" || raw === "成屋") return "existing";
  if (raw === "all" || raw === "全部") return "all";
  return "presale";
}

export async function listMarketCases(
  yearKey = "all",
  force = false,
  dealTypeRaw: string = "presale",
): Promise<{
  cases: MarketCase3D[];
  districtAvg: Record<string, number>;
  year: string;
  dealType: DealTypeFilter;
  availableYears: string[];
}> {
  const normYear = yearKey && yearKey !== "all" ? String(yearKey).trim() : "all";
  const dealType = normalizeDealType(dealTypeRaw);
  const cacheKey = `${normYear}__${dealType}`;
  if (!isSupabaseConfigured || !supabase) {
    return { cases: [], districtAvg: {}, year: normYear, dealType, availableYears: ["115", "114"] };
  }
  const cached = _marketCacheByYear.get(cacheKey);
  if (!force && cached && Date.now() - cached.at < 300_000) {
    return {
      cases: cached.items,
      districtAvg: cached.districtAvg,
      year: normYear,
      dealType,
      availableYears: cached.availableYears,
    };
  }

  const bounds = rocYearToAdBounds(normYear);
  const sb = supabase;
  const dbDealType = dealType === "presale" ? "預售" : dealType === "existing" ? "成屋" : null;

  // 1) 平行取得精準座標 + 建案主檔 + 該年度實登總筆數
  let countQuery = sb
    .from("lvr_transactions")
    .select("id", { count: "exact", head: true })
    .neq("is_excluded", "是");
  if (dbDealType) countQuery = countQuery.eq("deal_type", dbDealType);
  if (bounds) {
    countQuery = countQuery.gte("ym", bounds.gte).lte("ym", bounds.lte);
  }

  const [geoRes1, geoRes2, projRes1, projRes2, countRes] = await Promise.all([
    sb
      .from("case_geo_cache")
      .select("case_key, district, lat, lon, bbox, source")
      .in("source", ["manual", "nlsc_landno", "nlsc_doorplate", "nominatim", "nlsc_road"])
      .range(0, 999),
    sb
      .from("case_geo_cache")
      .select("case_key, district, lat, lon, bbox, source")
      .in("source", ["manual", "nlsc_landno", "nlsc_doorplate", "nominatim", "nlsc_road"])
      .range(1000, 1999),
    sb
      .from("projects")
      .select("case_key, city, district, floors, total_units, builder, lat, lon, land_bbox")
      .range(0, 999),
    sb
      .from("projects")
      .select("case_key, city, district, floors, total_units, builder, lat, lon, land_bbox")
      .range(1000, 1999),
    countQuery,
  ]);

  const geoMap = new Map<string, Record<string, unknown>>();
  for (const g of [...(geoRes1.data ?? []), ...(geoRes2.data ?? [])]) {
    const rec = g as Record<string, unknown>;
    const ck = String(rec.case_key ?? "").trim();
    if (ck && !ck.includes("?")) geoMap.set(ck, rec);
  }

  // 2) 預售全量分頁計算全區均價；成屋／全部針對精準定位建案以 80 案分批查詢（1秒內完成）
  const fetchPresaleRows = async (): Promise<Array<Record<string, unknown>>> => {
    let preCountQ = sb
      .from("lvr_transactions")
      .select("id", { count: "exact", head: true })
      .eq("deal_type", "預售")
      .neq("is_excluded", "是");
    if (bounds) preCountQ = preCountQ.gte("ym", bounds.gte).lte("ym", bounds.lte);
    const preCount = dealType === "presale" ? countRes.count : (await preCountQ).count;
    const totalCount = Math.min(preCount ?? 26000, 35000);
    const pages = Math.max(1, Math.ceil(totalCount / 1000));
    const pagePromises = Array.from({ length: pages }, (_, p) => {
      let q = sb
        .from("lvr_transactions")
        .select("case_name, district, net_unit_price, total_floors, ym")
        .eq("deal_type", "預售")
        .neq("is_excluded", "是")
        .order("id", { ascending: true })
        .range(p * 1000, p * 1000 + 999);
      if (bounds) q = q.gte("ym", bounds.gte).lte("ym", bounds.lte);
      return q;
    });
    const pageResults = await Promise.all(pagePromises);
    return pageResults.flatMap((r) => (r.data ?? []) as Array<Record<string, unknown>>);
  };

  const fetchExistingRows = async (): Promise<Array<Record<string, unknown>>> => {
    const allKeys = Array.from(geoMap.keys());
    const chunks: string[][] = [];
    for (let i = 0; i < allKeys.length; i += 40) {
      chunks.push(allKeys.slice(i, i + 40));
    }
    const batchResults: Array<Record<string, unknown>> = [];
    for (let b = 0; b < chunks.length; b += 8) {
      const slice = chunks.slice(b, b + 8);
      const resList = await Promise.all(
        slice.map(async (keys) => {
          const outChunk: Array<Record<string, unknown>> = [];
          for (let page = 0; page < 8; page++) {
            let q = sb
              .from("lvr_transactions")
              .select("case_name, district, net_unit_price, total_floors, ym")
              .in("case_name", keys)
              .eq("deal_type", "成屋")
              .neq("is_excluded", "是")
              .order("id", { ascending: true })
              .range(page * 1000, page * 1000 + 999);
            if (bounds) q = q.gte("ym", bounds.gte).lte("ym", bounds.lte);
            const r = await q;
            const rows = (r.data ?? []) as Array<Record<string, unknown>>;
            outChunk.push(...rows);
            if (rows.length < 1000) break;
          }
          return outChunk;
        }),
      );
      for (const rows of resList) batchResults.push(...rows);
    }
    return batchResults;
  };

  let lvrRows: Array<Record<string, unknown>> = [];
  if (dealType === "presale") {
    lvrRows = await fetchPresaleRows();
  } else if (dealType === "existing") {
    lvrRows = await fetchExistingRows();
  } else {
    const [preRows, existRows] = await Promise.all([fetchPresaleRows(), fetchExistingRows()]);
    lvrRows = [...preRows, ...existRows];
  }
  const lvrByCase = new Map<
    string,
    { sum: number; cnt: number; totalCnt: number; floors: Map<number, number>; district: string }
  >();
  const distSum = new Map<string, { sum: number; cnt: number }>();

  for (const raw of lvrRows) {
    const r = raw as Record<string, unknown>;
    const cn = String(r.case_name ?? "").trim();
    if (!cn) continue;
    const dist = String(r.district ?? "").replace("臺", "台").trim();
    const up = Number(r.net_unit_price);
    const tf = parseFloorNumber(r.total_floors);

    let agg = lvrByCase.get(cn);
    if (!agg) {
      agg = { sum: 0, cnt: 0, totalCnt: 0, floors: new Map(), district: dist };
      lvrByCase.set(cn, agg);
    }
    agg.totalCnt += 1;
    if (!agg.district && dist) agg.district = dist;
    if (Number.isFinite(up) && up > 15 && up < 450) {
      agg.sum += up;
      agg.cnt += 1;
      if (dist) {
        const ds = distSum.get(dist) ?? { sum: 0, cnt: 0 };
        ds.sum += up;
        ds.cnt += 1;
        distSum.set(dist, ds);
      }
    }
    if (tf) {
      agg.floors.set(tf, (agg.floors.get(tf) ?? 0) + 1);
    }
  }

  const districtAvg: Record<string, number> = {};
  for (const [d, v] of distSum.entries()) {
    if (v.cnt > 0) districtAvg[d] = Number((v.sum / v.cnt).toFixed(1));
  }

  const projMap = new Map<string, Record<string, unknown>>();
  for (const p of [...(projRes1.data ?? []), ...(projRes2.data ?? [])]) {
    const rec = p as Record<string, unknown>;
    const ck = String(rec.case_key ?? "").trim();
    if (ck) projMap.set(ck, rec);
  }

  const out: MarketCase3D[] = [];
  for (const [ck, g] of geoMap.entries()) {
    const lat = Number(g.lat);
    const lon = Number(g.lon);
    if (!Number.isFinite(lat) || !Number.isFinite(lon) || lat < 24.6 || lat > 25.35) continue;

    const proj = projMap.get(ck);
    const lvr = lvrByCase.get(ck);
    const rawCity = String(proj?.city ?? "").replace("臺", "台").trim();
    const rawDist = String(g.district ?? proj?.district ?? lvr?.district ?? "")
      .replace("臺", "台")
      .trim();
    const district =
      rawDist.startsWith("台北市") || rawDist.startsWith("新北市")
        ? rawDist
        : rawCity && rawDist
        ? `${rawCity}${rawDist}`
        : rawDist || "雙北核心區";

    // 真實樓高優先順序：實登 total_floors 眾數 -> projects.floors（過濾誤存戶數）-> 合理保底 14F
    let realFloor: number | null = null;
    if (lvr && lvr.floors.size > 0) {
      let bestF = 14;
      let bestC = -1;
      for (const [f, c] of lvr.floors.entries()) {
        if (c > bestC) {
          bestC = c;
          bestF = f;
        }
      }
      realFloor = bestF;
    }
    if (!realFloor) {
      realFloor = parseFloorNumber(proj?.floors, proj?.total_units);
    }

    const avgUp = lvr && lvr.cnt > 0 ? Number((lvr.sum / lvr.cnt).toFixed(1)) : null;
    const dAvg = districtAvg[district] ?? null;
    let tier: MarketCase3D["price_tier"] = "none";
    if (avgUp !== null && dAvg !== null) {
      tier = avgUp >= dAvg ? "high" : "low";
    } else if (avgUp !== null) {
      tier = avgUp >= 75 ? "high" : "low";
    }

    const bboxRaw = g.bbox ?? proj?.land_bbox;
    const bbox =
      Array.isArray(bboxRaw) && bboxRaw.length === 4 ? bboxRaw.map((n) => Number(n)) : null;

    out.push({
      case_key: ck,
      district,
      lat,
      lon,
      bbox,
      floors: realFloor ?? 14,
      avg_unit_price: avgUp,
      district_avg_price: dAvg,
      tx_count: lvr?.totalCnt ?? 0,
      price_tier: tier,
      source: String(g.source ?? "nlsc_landno"),
      builder: proj?.builder ? String(proj.builder) : null,
      total_units: proj?.total_units ? Number(proj.total_units) : null,
    });
  }

  // 有實登成交的排前面（依筆數由高到低）
  out.sort((a, b) => b.tx_count - a.tx_count || (b.avg_unit_price ?? 0) - (a.avg_unit_price ?? 0));

  const availableYears = ["115", "114"];
  _marketCacheByYear.set(cacheKey, { at: Date.now(), items: out, districtAvg, availableYears });
  return { cases: out, districtAvg, year: normYear, dealType, availableYears };
}

/** 取得某座標周邊半徑內的雙北實登 3D 競品建案 */
export async function getNearbyMarketCases(
  lat: number,
  lon: number,
  excludeCaseKey: string,
  radiusM = 2800,
  limit = 45,
): Promise<MarketCase3D[]> {
  const { cases } = await listMarketCases();
  return cases
    .filter((c) => c.case_key !== excludeCaseKey)
    .map((c) => ({ c, d: haversineM(lat, lon, c.lat, c.lon) }))
    .filter((x) => x.d <= radiusM)
    .sort((a, b) => a.d - b.d)
    .slice(0, limit)
    .map((x) => x.c);
}

/** 首頁用：列出已發布建案，並合併所有已精準定位的雙北建案（不再限制 36 筆） */
export async function listProjects(): Promise<ProjectModel[]> {
  if (!isSupabaseConfigured || !supabase) return [DEMO_PROJECT];

  const [modelsRes, market] = await Promise.all([
    supabase
      .from("project_models")
      .select(PROJECT_COLUMNS)
      .eq("is_published", true)
      .order("case_key", { ascending: true })
      .limit(200),
    listMarketCases(),
  ]);

  const map = new Map<string, ProjectModel>();
  for (const row of modelsRes.data ?? []) {
    const p = normalizeProject(row as Record<string, unknown>);
    if (p.case_key) map.set(p.case_key, p);
  }

  for (const m of market.cases) {
    const existing = map.get(m.case_key);
    if (existing) {
      existing.latitude = existing.latitude ?? m.lat;
      existing.longitude = existing.longitude ?? m.lon;
      existing.max_floor = existing.max_floor ?? m.floors;
      existing.district = existing.district || m.district;
    } else {
      map.set(m.case_key, {
        case_key: m.case_key,
        display_name: m.case_key,
        building_model_url: null,
        latitude: m.lat,
        longitude: m.lon,
        max_floor: m.floors,
        model_version: "auto-3d",
        is_published: true,
        district: m.district,
        builder: m.builder,
        total_units: m.total_units,
      });
    }
  }

  const list = Array.from(map.values());
  if (list.length === 0) return [DEMO_PROJECT];
  return [DEMO_PROJECT, ...list.filter((x) => x.case_key !== "demo")];
}

/** 抓取該案銷售電子表板素材 */
async function fetchSalesBoards(
  caseKey: string,
  displayName: string,
  district: string,
): Promise<SalesBoardSlide[]> {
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

type RawLvrTx = {
  building: string;
  floor: number;
  unit_no: string;
  unit_type: string | null;
  area_ping: number | null;
  total_price: number | null;
  unit_price: number | null;
  tx_date: string | null;
  address: string | null;
  total_floors: number | null;
};

/** 抓取該案完整實價登錄摘要＋逐筆成交（使用 Supabase 真實欄位名） */
async function fetchLvrDetails(caseKey: string): Promise<{
  summary: LvrSummary;
  txs: RawLvrTx[];
  inferredMaxFloor: number | null;
  sampleAddress: string | null;
  sampleDistrict: string | null;
}> {
  const empty: LvrSummary = {
    tx_count: 0,
    avg_unit_price: null,
    min_unit_price: null,
    max_unit_price: null,
    avg_total_price: null,
    recent_date: null,
  };
  if (!isSupabaseConfigured || !supabase) {
    return { summary: empty, txs: [], inferredMaxFloor: null, sampleAddress: null, sampleDistrict: null };
  }

  try {
    const { data } = await supabase
      .from("lvr_transactions")
      .select(
        "district, address, raw_dong, unit_no, floor, total_floors, total_price_wan, building_area_ping, parking_area_ping, net_unit_price, layout, tx_date",
      )
      .eq("case_name", caseKey)
      .order("tx_date", { ascending: false })
      .limit(1000);

    if (!data || data.length === 0) {
      return { summary: empty, txs: [], inferredMaxFloor: null, sampleAddress: null, sampleDistrict: null };
    }

    const unitPrices: number[] = [];
    const totalPrices: number[] = [];
    const floorVotes = new Map<number, number>();
    const txs: RawLvrTx[] = [];
    let recentDate: string | null = null;
    let sampleAddress: string | null = null;
    let sampleDistrict: string | null = null;
    let highestSeenFloor = 0;

    for (const raw of data) {
      const r = raw as Record<string, unknown>;
      const up = Number(r.net_unit_price);
      const tp = Number(r.total_price_wan);
      const area = Number(r.building_area_ping);
      const parkArea = Number(r.parking_area_ping);
      const netArea =
        Number.isFinite(area) && area > 5
          ? Number(
              (Number.isFinite(parkArea) && parkArea > 0 && area - parkArea > 8
                ? area - parkArea
                : area
              ).toFixed(1),
            )
          : null;

      if (Number.isFinite(up) && up > 15 && up < 500) unitPrices.push(up);
      if (Number.isFinite(tp) && tp > 200 && tp < 100000) totalPrices.push(tp);

      const d = r.tx_date ? String(r.tx_date) : null;
      if (d && (!recentDate || d > recentDate)) recentDate = d;
      if (!sampleAddress && r.address) sampleAddress = String(r.address).trim();
      if (!sampleDistrict && r.district) {
        sampleDistrict = String(r.district).replace("臺", "台").trim();
      }

      const tf = parseFloorNumber(r.total_floors);
      if (tf) floorVotes.set(tf, (floorVotes.get(tf) ?? 0) + 1);

      const fl = parseFloorNumber(r.floor);
      if (fl && fl > highestSeenFloor) highestSeenFloor = fl;

      // 解析棟別與戶號（如 raw_dong="A棟A3-6F號", unit_no="A棟A3" -> building="A", unit_no="A3"）
      const rawUnit = String(r.unit_no ?? r.raw_dong ?? "").trim();
      const bMatch = rawUnit.match(/^([A-Z甲乙丙丁\d]+)\s*棟/);
      const building = bMatch ? bMatch[1] : "A";
      const cleanUnitNo = rawUnit
        .replace(/^[A-Z甲乙丙丁\d]+\s*棟\s*/, "")
        .replace(/[-－]?\d+\s*[F層樓].*$/i, "")
        .trim();

      if (fl) {
        txs.push({
          building,
          floor: fl,
          unit_no: cleanUnitNo || `${building}1`,
          unit_type: r.layout ? String(r.layout).trim() : null,
          area_ping: netArea,
          total_price: Number.isFinite(tp) && tp > 0 ? Math.round(tp) : null,
          unit_price: Number.isFinite(up) && up > 0 ? Number(up.toFixed(1)) : null,
          tx_date: d,
          address: r.address ? String(r.address).trim() : null,
          total_floors: tf,
        });
      }
    }

    let inferredMaxFloor: number | null = null;
    let bestVotes = 0;
    for (const [f, cnt] of floorVotes.entries()) {
      if (cnt > bestVotes) {
        bestVotes = cnt;
        inferredMaxFloor = f;
      }
    }
    if (!inferredMaxFloor && highestSeenFloor >= 2) inferredMaxFloor = highestSeenFloor;

    const avgUp =
      unitPrices.length > 0
        ? Number((unitPrices.reduce((a, b) => a + b, 0) / unitPrices.length).toFixed(1))
        : null;
    const avgTp =
      totalPrices.length > 0
        ? Math.round(totalPrices.reduce((a, b) => a + b, 0) / totalPrices.length)
        : null;

    return {
      summary: {
        tx_count: data.length,
        avg_unit_price: avgUp,
        min_unit_price: unitPrices.length > 0 ? Number(Math.min(...unitPrices).toFixed(1)) : null,
        max_unit_price: unitPrices.length > 0 ? Number(Math.max(...unitPrices).toFixed(1)) : null,
        avg_total_price: avgTp,
        recent_date: recentDate,
      },
      txs,
      inferredMaxFloor,
      sampleAddress,
      sampleDistrict,
    };
  } catch {
    return { summary: empty, txs: [], inferredMaxFloor: null, sampleAddress: null, sampleDistrict: null };
  }
}

/**
 * 取得單一建案的完整自主賞屋 3D 資料。
 * 真實串接：project_models + projects(case_key) + case_geo_cache + case_spec_overrides + project_units_3d + lvr_transactions + sales_boards
 */
export async function getViewerData(rawCaseKey: string): Promise<ViewerData> {
  const caseKey = rawCaseKey.trim();
  if (caseKey === "demo" || !isSupabaseConfigured || !supabase) {
    return {
      ...DEMO_DATA,
      project: { ...DEMO_PROJECT, case_key: caseKey || "demo" },
    };
  }

  const [modelRes, projRes, geoRes, ovRes, unitRes, lvrDetail] = await Promise.all([
    supabase.from("project_models").select(PROJECT_COLUMNS).eq("case_key", caseKey).maybeSingle(),
    supabase
      .from("projects")
      .select(
        "case_key, city, district, license_no, land_no, builder, architect, contractor, structure, zoning, site_area_ping, floors, total_units, lat, lon",
      )
      .eq("case_key", caseKey)
      .maybeSingle(),
    supabase
      .from("case_geo_cache")
      .select("district, lat, lon, query_text, source")
      .eq("case_key", caseKey)
      .maybeSingle(),
    supabase
      .from("case_spec_overrides")
      .select("payload")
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
    fetchLvrDetails(caseKey),
  ]);

  const modelRow = modelRes.data as Record<string, unknown> | null;
  const projRow = projRes.data as Record<string, unknown> | null;
  const geoRow = geoRes.data as Record<string, unknown> | null;
  const ovPayload = ((ovRes.data as Record<string, unknown> | null)?.payload ??
    {}) as Record<string, unknown>;
  const lvrSummary = lvrDetail.summary;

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
        model_version: "phase4-real-lvr",
        is_published: true,
      };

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

  // 真實樓高優先順序：modelRow -> 實價登錄 total_floors 眾數 -> ovPayload["樓層規劃"] -> projects.floors（過濾誤存戶數） -> 保底 15F
  const maxFloor =
    baseProject.max_floor ??
    lvrDetail.inferredMaxFloor ??
    parseFloorNumber(ovPayload["樓層規劃"]) ??
    parseFloorNumber(projRow?.floors, projRow?.total_units) ??
    15;

  const rawCity = projRow?.city ? String(projRow.city).replace("臺", "台").trim() : "";
  const rawDist =
    (geoRow?.district ? String(geoRow.district) : null) ??
    lvrDetail.sampleDistrict ??
    (projRow?.district ? String(projRow.district) : null) ??
    "雙北核心區";
  const district =
    rawDist.startsWith("台北市") || rawDist.startsWith("新北市")
      ? rawDist
      : rawCity && rawDist !== "雙北核心區"
      ? `${rawCity}${rawDist}`
      : rawDist;

  const project: ProjectModel = {
    ...baseProject,
    display_name: baseProject.display_name || caseKey,
    latitude: lat,
    longitude: lon,
    max_floor: maxFloor,
    district,
    land_no: projRow?.land_no ? String(projRow.land_no) : null,
    doorplate:
      lvrDetail.sampleAddress ||
      (ovPayload["基地位置"] ? String(ovPayload["基地位置"]) : null) ||
      (geoRow?.query_text ? String(geoRow.query_text) : null),
    builder:
      (ovPayload["投資興建"] ? String(ovPayload["投資興建"]) : null) ||
      (projRow?.builder ? String(projRow.builder) : null),
    total_units: projRow?.total_units ? Number(projRow.total_units) : null,
    license_no:
      (ovPayload["建照/使照號碼"] ? String(ovPayload["建照/使照號碼"]) : null) ||
      (projRow?.license_no ? String(projRow.license_no) : null),
    site_area_ping:
      (ovPayload["基地面積"] ? String(ovPayload["基地面積"]) : null) ||
      (projRow?.site_area_ping ? String(projRow.site_area_ping) : null),
    architect:
      (ovPayload["建築設計"] ? String(ovPayload["建築設計"]) : null) ||
      (projRow?.architect ? String(projRow.architect) : null),
    contractor:
      (ovPayload["營造公司"] ? String(ovPayload["營造公司"]) : null) ||
      (projRow?.contractor ? String(projRow.contractor) : null),
    structure:
      (ovPayload["房屋結構"] ? String(ovPayload["房屋結構"]) : null) ||
      (projRow?.structure ? String(projRow.structure) : null),
    zoning:
      (ovPayload["使用分區"] ? String(ovPayload["使用分區"]) : null) ||
      (projRow?.zoning ? String(projRow.zoning) : null),
    public_ratio: ovPayload["公設比"] ? String(ovPayload["公設比"]) : null,
    completion_date: ovPayload["完工日期"] ? String(ovPayload["完工日期"]) : null,
  };

  let units: ProjectUnit[] = (unitRes.data ?? []).map((r) =>
    normalizeUnit(r as Record<string, unknown>),
  );

  // 若未手動發布 project_units_3d，依真實總樓層、真實棟數與實登逐戶價格動態建構 3D 戶別矩陣
  if (units.length === 0) {
    const distinctBuildings = Array.from(
      new Set(lvrDetail.txs.map((t) => t.building).filter((b) => b && b.length <= 2)),
    );
    const bCount =
      distinctBuildings.length >= 1 && distinctBuildings.length <= 3
        ? distinctBuildings.length
        : project.total_units && project.total_units > 220
        ? 3
        : project.total_units && project.total_units < 120
        ? 1
        : 2;

    const unitsPerFloor =
      project.total_units && maxFloor > 2
        ? Math.min(10, Math.max(4, Math.round(project.total_units / Math.max(1, (maxFloor - 1) * bCount))))
        : 8;

    units = buildProceduralUnitsForCase({
      caseKey,
      maxFloor,
      avgUnitPrice: lvrSummary.avg_unit_price ?? 76.5,
      buildingCount: bCount,
      unitsPerFloor,
    });

    // 把真實實登成交逐筆寫入對應樓層與戶別，直接標示真實成交單價／總價／坪數／格局！
    if (lvrDetail.txs.length > 0) {
      const txByFloor = new Map<number, RawLvrTx[]>();
      for (const tx of lvrDetail.txs) {
        const list = txByFloor.get(tx.floor) ?? [];
        list.push(tx);
        txByFloor.set(tx.floor, list);
      }
      const byFloorIdx = new Map<string, number>();
      units = units.map((u) => {
        const candidates = txByFloor.get(u.floor);
        if (!candidates || candidates.length === 0) return u;

        // 優先找同戶號，否則依序套用該層真實成交紀錄
        const exact = candidates.find(
          (c) =>
            c.unit_no === u.unit_no ||
            `${c.building}${c.unit_no}` === u.unit_no ||
            c.unit_no.endsWith(u.unit_no.replace(/^[A-Z]/, "")),
        );
        const key = `${u.building}-${u.floor}`;
        const cursor = byFloorIdx.get(key) ?? 0;
        const picked = exact ?? (cursor < candidates.length ? candidates[cursor] : null);
        if (!exact && picked) byFloorIdx.set(key, cursor + 1);
        if (!picked) return u;

        return {
          ...u,
          unit_type: picked.unit_type || u.unit_type,
          area_ping: picked.area_ping ?? u.area_ping,
          unit_price: picked.unit_price ?? u.unit_price,
          total_price: picked.total_price ?? u.total_price,
          status: "sold" as const,
          has_lvr: true,
        };
      });
    }
  }

  const [salesBoards, nearbyCases] = await Promise.all([
    fetchSalesBoards(caseKey, project.display_name || caseKey, district),
    getNearbyMarketCases(lat, lon, caseKey),
  ]);

  return {
    project,
    units,
    salesBoards,
    lvrSummary: lvrSummary.tx_count > 0 ? lvrSummary : DEMO_DATA.lvrSummary,
    nearbyCases,
    isDemo: !hasAnyCloudRecord,
  };
}
