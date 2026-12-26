import Link from "next/link";
import HomeMarketMap3D from "@/components/HomeMarketMap3D";
import { listMarketCases } from "@/lib/queries";
import { isSupabaseConfigured, supabaseUrl } from "@/lib/supabase";

export const dynamic = "force-dynamic";

const STREAMLIT_URL = "https://real-estate-ai-dashboard-6w3ytet9zvpwv6lmssqrqv.streamlit.app/";

export default async function HomePage() {
  const { cases, districtAvg, availableYears } = await listMarketCases("all");
  const topList = cases.slice(0, 48);

  return (
    <main className="landing">
      <section className="landing-hero">
        <div className="landing-hero-top">
          <p className="landing-eyebrow">FUTURE HOME · AI REAL ESTATE 3D</p>
          <a href={STREAMLIT_URL} target="_blank" rel="noreferrer" className="streamlit-link-pill">
            📊 切換至 Streamlit 戰情儀表板 ↗
          </a>
        </div>
        <h1>雙北實登 3D 行情地圖 × 自主賞屋前台</h1>
        <p className="landing-lead">
          直接串接 Supabase 雙北實價登錄（99,000+ 筆）與 176351 精準地號座標。
          地圖以行政區均價自動區分 <b>珊瑚紅（高於區均價）</b> 與 <b>翡翠綠（低於區均價）</b> 3D 玻璃立體大樓，
          依各案真實樓高建模；點選任何一棟大樓即可進入 3D 自主賞屋、逐層打開剖面、日照下雨模擬、周邊步行路線與 24H AI 顧問。
        </p>
      </section>

      <HomeMarketMap3D cases={cases} districtAvg={districtAvg} availableYears={availableYears} />

      <div className="landing-sec-head">
        <h2 className="landing-sec-title">熱門實登建案快選（已精準建置 {cases.length} 棟 3D 大樓）</h2>
        <Link href="/view/義泰信" className="quick-demo-link">
          ✨ 搶先體驗：義泰信（18F 實登整合）→
        </Link>
      </div>

      <div className="project-grid">
        {topList.map((c) => {
          const badgeClass =
            c.price_tier === "high"
              ? "tier-pill high"
              : c.price_tier === "low"
              ? "tier-pill low"
              : "tier-pill none";
          const badgeText =
            c.avg_unit_price !== null
              ? `${c.avg_unit_price.toFixed(1)} 萬/坪`
              : "新預售案";
          return (
            <Link
              key={c.case_key}
              href={`/view/${encodeURIComponent(c.case_key)}`}
              className="project-card"
            >
              <div className="project-card-top">
                <h2>{c.case_key}</h2>
                <span className={badgeClass}>{badgeText}</span>
              </div>
              <p>
                {c.district} · 真實 {c.floors}F
                {c.tx_count > 0 ? ` · 實登 ${c.tx_count} 筆` : ""}
              </p>
              <span className="enter">進入 3D 自主賞屋 →</span>
            </Link>
          );
        })}
      </div>

      <section className="setup-note">
        <strong>雲端同步狀態：</strong>
        {isSupabaseConfigured ? (
          <>
            已即時連線 Supabase（<code>{supabaseUrl}</code>），與 Streamlit 戰情儀表板共享 <code>projects</code>、
            <code>lvr_transactions</code>、<code>case_geo_cache</code>、<code>sales_boards</code> 與{" "}
            <code>viewer_appointments</code>。
          </>
        ) : (
          <>本機示範模式</>
        )}
      </section>
    </main>
  );
}
