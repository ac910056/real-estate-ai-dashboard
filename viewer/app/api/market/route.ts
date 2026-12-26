import { NextRequest, NextResponse } from "next/server";
import { listMarketCases } from "@/lib/queries";

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  const year = req.nextUrl.searchParams.get("year") || "all";
  const dealType = req.nextUrl.searchParams.get("dealType") || "presale";
  const data = await listMarketCases(year, false, dealType);
  return NextResponse.json(data);
}
