import { NextRequest, NextResponse } from "next/server";
import { normalizeDealType, rocYearToAdBounds } from "@/lib/queries";
import { findRedevZoneForPoint } from "@/lib/redev_zones";
import { isSupabaseConfigured, supabase } from "@/lib/supabase";

export const dynamic = "force-dynamic";

const GEO_SOURCE_LABEL: Record<string, string> = {
  manual: "OSM 實測建物精準校準",
  nlsc_landno: "內政部地籍地號（含小段）精準定位",
  nlsc_doorplate: "內政部實登門牌精準定位",
  nominatim: "街道門牌精準定位",
  nlsc_road: "重劃區交叉路口定位",
};

export async function GET(req: NextRequest) {
  const caseKey = (req.nextUrl.searchParams.get("caseKey") || "").trim();
  const year = (req.nextUrl.searchParams.get("year") || "all").trim();
  const dealType = normalizeDealType(req.nextUrl.searchParams.get("dealType"));
  if (!caseKey) {
    return NextResponse.json({ error: "missing_caseKey" }, { status: 400 });
  }
  if (!isSupabaseConfigured || !supabase) {
    return NextResponse.json({ error: "supabase_not_configured" }, { status: 500 });
  }

  const bounds = rocYearToAdBounds(year);
  const dbDealType = dealType === "presale" ? "預售" : dealType === "existing" ? "成屋" : null;

  let lvrQuery = supabase
    .from("lvr_transactions")
    .select(
      "deal_type, tx_date, ym, floor, total_floors, building_area_ping, total_price_wan, net_unit_price, layout, unit_no, raw_dong, address",
    )
    .eq("case_name", caseKey)
    .neq("is_excluded", "是")
    .order("tx_date", { ascending: false })
    .limit(500);

  if (dbDealType) {
    lvrQuery = lvrQuery.eq("deal_type", dbDealType);
  }
  if (bounds) {
    lvrQuery = lvrQuery.gte("ym", bounds.gte).lte("ym", bounds.lte);
  }

  const [projRes, overrideRes, geoRes, lvrRes] = await Promise.all([
    supabase
      .from("projects")
      .select(
        "case_key, city, district, license_no, land_no, builder, architect, contractor, structure, zoning, site_area_ping, floors, total_units, escrow_bank",
      )
      .eq("case_key", caseKey)
      .maybeSingle(),
    supabase
      .from("case_spec_overrides")
      .select("*")
      .eq("case_key", caseKey)
      .maybeSingle(),
    supabase
      .from("case_geo_cache")
      .select("lat, lon, source, query_text")
      .eq("case_key", caseKey)
      .maybeSingle(),
    lvrQuery,
  ]);

  const proj = (projRes.data ?? {}) as Record<string, unknown>;
  const ov = (overrideRes.data ?? {}) as Record<string, unknown>;
  const geo = (geoRes.data ?? {}) as Record<string, unknown>;
  const rows = (lvrRes.data ?? []) as Array<Record<string, unknown>>;

  const pick = (...vals: unknown[]): string | null => {
    for (const v of vals) {
      if (v === null || v === undefined) continue;
      const s = String(v).trim();
      if (s && s !== "待補齊" && s !== "None" && s !== "null" && s !== "-") return s;
    }
    return null;
  };

  const validUnits = rows
    .map((r) => Number(r.net_unit_price))
    .filter((n) => Number.isFinite(n) && n > 15 && n < 450);
  const validTotals = rows
    .map((r) => Number(r.total_price_wan))
    .filter((n) => Number.isFinite(n) && n > 200);
  const validAreas = rows
    .map((r) => Number(r.building_area_ping))
    .filter((n) => Number.isFinite(n) && n > 6 && n < 300);

  const avgUnit =
    validUnits.length > 0
      ? Number((validUnits.reduce((a, b) => a + b, 0) / validUnits.length).toFixed(1))
      : null;
  const minUnit = validUnits.length > 0 ? Number(Math.min(...validUnits).toFixed(1)) : null;
  const maxUnit = validUnits.length > 0 ? Number(Math.max(...validUnits).toFixed(1)) : null;
  const avgTotal =
    validTotals.length > 0
      ? Math.round(validTotals.reduce((a, b) => a + b, 0) / validTotals.length)
      : null;
  const avgArea =
    validAreas.length > 0
      ? Number((validAreas.reduce((a, b) => a + b, 0) / validAreas.length).toFixed(1))
      : null;

  // 主力房型占比統計（如 2房 54%・3房 31%）
  const layoutCounts = new Map<string, number>();
  for (const r of rows) {
    const raw = String(r.layout ?? "").trim();
    if (!raw) continue;
    const m = raw.match(/(\d+)\s*房/);
    const tag = m ? `${m[1]}房` : raw.includes("套房") ? "套房" : raw.slice(0, 4);
    layoutCounts.set(tag, (layoutCounts.get(tag) ?? 0) + 1);
  }
  const layoutTotal = Array.from(layoutCounts.values()).reduce((a, b) => a + b, 0);
  const layoutStats = Array.from(layoutCounts.entries())
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3)
    .map(([label, count]) => ({
      label,
      count,
      pct: layoutTotal > 0 ? Math.round((count / layoutTotal) * 100) : 0,
    }));

  const gLat = Number(geo.lat);
  const gLon = Number(geo.lon);
  const redevZone =
    Number.isFinite(gLat) && Number.isFinite(gLon) ? findRedevZoneForPoint(gLon, gLat) : null;

  const geoSrc = String(geo.source ?? "");
  const basic = {
    case_key: caseKey,
    district: pick(proj.district, ov.district) ?? "",
    builder: pick(ov.builder, proj.builder),
    architect: pick(ov.architect, proj.architect),
    contractor: pick(ov.contractor, proj.contractor),
    site_area_ping: pick(ov.site_area_ping, proj.site_area_ping),
    floors: pick(ov.floors, proj.floors),
    total_units: pick(ov.total_units, proj.total_units),
    public_ratio: pick(ov.public_ratio),
    completion_date: pick(ov.completion_date),
    license_no: pick(ov.license_no, proj.license_no),
    land_no: pick(ov.land_no, proj.land_no),
    structure: pick(ov.structure, proj.structure),
    zoning: pick(ov.zoning, proj.zoning),
    address: pick(rows[0]?.address, geo.query_text),
    geo_source_label: GEO_SOURCE_LABEL[geoSrc] ?? "實登座標定位",
    redev_zone_name: redevZone?.name ?? null,
    redev_zone_color: redevZone?.color ?? null,
  };

  const transactions = rows.slice(0, 30).map((r) => ({
    deal_type: String(r.deal_type ?? "預售"),
    tx_date: String(r.tx_date ?? r.ym ?? ""),
    floor: String(r.floor ?? "-"),
    total_floors: String(r.total_floors ?? ""),
    area_ping: r.building_area_ping ? Number(Number(r.building_area_ping).toFixed(1)) : null,
    total_price_wan: r.total_price_wan ? Math.round(Number(r.total_price_wan)) : null,
    net_unit_price: r.net_unit_price ? Number(Number(r.net_unit_price).toFixed(1)) : null,
    layout: String(r.layout ?? ""),
    unit_no: String(r.unit_no ?? r.raw_dong ?? ""),
  }));

  return NextResponse.json({
    year,
    dealType,
    basic,
    summary: {
      tx_count: rows.length,
      avg_unit_price: avgUnit,
      min_unit_price: minUnit,
      max_unit_price: maxUnit,
      avg_total_wan: avgTotal,
      avg_area_ping: avgArea,
      layout_stats: layoutStats,
      recent_date: transactions[0]?.tx_date ?? null,
    },
    transactions,
  });
}
