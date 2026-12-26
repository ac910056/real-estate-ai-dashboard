import Link from "next/link";
import { listProjects } from "@/lib/queries";
import { isSupabaseConfigured, supabaseUrl } from "@/lib/supabase";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const projects = await listProjects();
  const onlyDemo = projects.length === 1 && projects[0]?.case_key === "demo";

  return (
    <main className="landing">
      <p className="landing-eyebrow">FUTURE HOME · AI AGENT</p>
      <h1>自主賞屋 3D</h1>
      <p className="landing-lead">
        由棟別、樓層與戶別資料即時生成的互動看屋介面。客戶可以自行旋轉建築、點選戶別、查看坪數與銷售狀態；
        上傳 GLB 模型後，同一頁面會自動切換為真實建築模型。
      </p>

      {projects.length > 0 ? (
        <section>
          <div className="project-grid">
            {projects.map((project) => (
              <Link
                key={project.case_key}
                href={`/view/${encodeURIComponent(project.case_key)}`}
                className="project-card"
              >
                <h2>{project.display_name || project.case_key}</h2>
                <p>
                  {project.max_floor ? `最高 ${project.max_floor}F · ` : ""}
                  {project.building_model_url ? "已上傳 3D 模型" : "量體模式（未上傳模型）"}
                </p>
                <span className="enter">進入 3D 看屋 →</span>
              </Link>
            ))}
          </div>
        </section>
      ) : (
        <p className="landing-lead">目前尚無已發布的建案，請先在 Streamlit 後台發布建案。</p>
      )}

      <section className="setup-note">
        <strong>目前狀態：</strong>
        {isSupabaseConfigured ? (
          <>
            已連線 Supabase（<code>{supabaseUrl}</code>）。
            {onlyDemo
              ? " 但 project_models 尚無已發布建案，因此顯示示範資料。請在 Streamlit 後台按「發布此案到 3D 看屋」。"
              : " 建案資料由 Supabase 即時讀取。"}
          </>
        ) : (
          <>
            尚未設定 Supabase 環境變數，目前顯示示範資料。請在部署平台設定{" "}
            <code>NEXT_PUBLIC_SUPABASE_URL</code> 與 <code>NEXT_PUBLIC_SUPABASE_ANON_KEY</code>，
            並在 Supabase 執行 <code>supabase/migrations/001_viewer_schema.sql</code>。
          </>
        )}
      </section>
    </main>
  );
}
