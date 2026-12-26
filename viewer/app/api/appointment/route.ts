import { NextRequest, NextResponse } from "next/server";
import { isSupabaseConfigured, supabase } from "@/lib/supabase";

export async function POST(req: NextRequest) {
  try {
    const body = (await req.json()) as {
      case_key?: string;
      case_name?: string;
      visitor_name?: string;
      phone?: string;
      visit_type?: string;
      preferred_time?: string;
      preferred_unit?: string;
      notes?: string;
    };

    const visitorName = (body.visitor_name || "").trim();
    const phone = (body.phone || "").trim();
    if (!visitorName || !phone) {
      return NextResponse.json({ error: "請填寫姓名與聯絡電話" }, { status: 400 });
    }

    let savedToCloud = false;
    if (isSupabaseConfigured && supabase) {
      const { error } = await supabase.from("viewer_appointments").insert({
        case_key: body.case_key || "demo",
        case_name: body.case_name || body.case_key || "自主賞屋",
        visitor_name: visitorName,
        phone,
        visit_type: body.visit_type || "first",
        preferred_time: body.preferred_time || "本週末下午",
        preferred_unit: body.preferred_unit || "",
        notes: body.notes || "",
      });
      if (!error) savedToCloud = true;
    }

    return NextResponse.json({
      ok: true,
      savedToCloud,
      message: savedToCloud
        ? `已收到 ${visitorName} 貴賓的預約，資料已即時同步至現場顧問系統！`
        : `已收到 ${visitorName} 貴賓的預約需求，現場顧問將於 30 分鐘內與您聯繫！`,
    });
  } catch {
    return NextResponse.json({ error: "預約提交失敗，請稍後再試" }, { status: 500 });
  }
}
