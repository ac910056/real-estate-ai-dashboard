import Link from "next/link";
import { listProjects } from "@/lib/queries";
import { isSupabaseConfigured, supabaseUrl } from "@/lib/supabase";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const projects = await listProjects();

  return (
    <main className="landing">
      <section className="landing-hero">
        <p className="landing-eyebrow">FUTURE HOME · AI AGENT</p>
        <h1>自主賞屋 3D 旗艦前台</h1>
        <p className="landing-lead">
          完整整合雙北實價登錄、176351 地號精準座標與銷售電子表板。貴賓可自行滑動樓層尺、整層打開剖面、
          3D 抽出單戶格局、模擬日出到日落真實日照、同步現場即時天氣下雨、瀏覽 3D 周邊生活圈與步行路線，
          並與 24 小時 AI 專屬顧問語音問答及預約賞屋。
        </p>
        <div className="landing-features">
          <span>首參／回訪迎賓</span>
          <span>樓層滑尺・整層打開・單戶 3D 抽出</span>
          <span>日出至日落日照模擬</span>
          <span>即時天氣同步下雨</span>
          <span>3D 鄰棟與步行導航</span>
          <span>捷運公車動態・模擬一天</span>
          <span>24H AI 顧問・即時預約</span>
        </div>
      </section>

      <h2 className="landing-sec-title">選擇建案進入 3D 自主賞屋（共 {projects.length} 案）</h2>
      <div className="project-grid">
        {projects.map((project) => (
          <Link
            key={project.case_key}
            href={`/view/${encodeURIComponent(project.case_key)}`}
            className="project-card"
          >
            <h2>{project.display_name || project.case_key}</h2>
            <p>
              {project.district ? `${project.district} · ` : ""}
              {project.max_floor ? `最高 ${project.max_floor}F · ` : ""}
              {project.building_model_url ? "專屬 GLB 模型" : "參數化 3D 大樓＋實登整合"}
            </p>
            <span className="enter">進入 3D 自主賞屋 →</span>
          </Link>
        ))}
      </div>

      <section className="setup-note">
        <strong>雲端連線狀態：</strong>
        {isSupabaseConfigured ? (
          <>
            已連線 Supabase（<code>{supabaseUrl}</code>），即時讀取雙北建案定位、實價登錄、電子表板與預約紀錄。
          </>
        ) : (
          <>目前為本機示範模式，於部署環境設定 Supabase 金鑰後將自動同步所有雙北真實建案。</>
        )}
      </section>
    </main>
  );
}
