# real-estate-ai-dashboard

雙北預售／成屋實價登錄分析平台，加上客戶端 3D 自主賞屋前台。

## 專案結構

```
.
├── app.py                      Streamlit 後台（實登分析、建案管理、PPT 匯出）
├── sync_job.py                 每日資料同步工作
├── requirements.txt            Streamlit 依賴
├── supabase/
│   └── migrations/
│       └── 001_viewer_schema.sql   3D 看屋所需資料表
└── viewer/                     Next.js + React Three Fiber 3D 看屋前台
    └── README.md               前台設定、部署與資料規格
```

## 兩個應用如何分工

**Streamlit 後台（`app.py`）**

- 內政部實價登錄、建照／使照資料同步
- 建案競品分析、銷控表、去化節奏、樓層價差
- 業主簡報 PPT 匯出
- 建案媒體上傳（外觀透視圖、平面圖、GLB 模型）
- 將建案資料「發布」到 3D 看屋前台

**3D 看屋前台（`viewer/`）**

- 客戶端互動式 3D 建築與戶別瀏覽
- 棟別／樓層／銷售狀態篩選
- 坪數、單價、總價與平面圖查詢
- 手機可直接開啟，不需登入 Streamlit

## 快速開始

### Streamlit 後台

```bash
pip install -r requirements.txt
streamlit run app.py
```

需要的 Secrets：

```toml
SUPABASE_REST_URL = "https://<project>.supabase.co/rest/v1"
SUPABASE_KEY = "<publishable key>"
SUPABASE_SERVICE_ROLE_KEY = "<service_role key>"
GEMINI_API_KEY = "<google ai studio key>"
VIEWER_BASE_URL = "https://<your-viewer>.vercel.app"
```

### 3D 看屋前台

```bash
cd viewer
npm install
npm run dev
```

詳見 [`viewer/README.md`](viewer/README.md)。

## 資料庫

在 Supabase SQL Editor 執行 [`supabase/migrations/001_viewer_schema.sql`](supabase/migrations/001_viewer_schema.sql)
即可建立 3D 看屋所需的 `project_models` 與 `project_units_3d` 兩張表（含 RLS）。

## 技術棧

- 後台：Streamlit、Pandas、Plotly、Folium、python-pptx、Google GenAI
- 前台：Next.js 15、React 19、React Three Fiber、three.js、Tailwind 以外的原生 CSS
- 資料：Supabase（Postgres + Storage）
- 部署：Streamlit Community Cloud、Vercel、GitHub Actions
