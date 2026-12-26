import { NextRequest, NextResponse } from "next/server";
import { listMarketCases } from "@/lib/queries";

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  const year = req.nextUrl.searchParams.get("year") || "all";
  const data = await listMarketCases(year);
  return NextResponse.json(data);
}
