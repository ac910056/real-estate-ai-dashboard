import { NextResponse } from "next/server";
import { listMarketCases } from "@/lib/queries";

export const dynamic = "force-dynamic";

export async function GET() {
  const data = await listMarketCases();
  return NextResponse.json(data);
}
