# 自主賞屋 3D（Viewer）

房地產建案的 3D 互動看屋前台，資料由 Supabase 提供，與根目錄的 Streamlit 後台分工如下：

| 角色 | 技術 | 用途 |
|---|---|---|
| 後台 | Streamlit（`../app.py`） | 實價登錄分析、建案管理、媒體上傳、發布資料到 3D 前台 |
| 前台 | Next.js + React Three Fiber（本目錄） | 客戶端 3D 看屋、棟別／樓層／戶別互動、坪數與銷售狀態 |
| 資料 | Supabase（Postgres + Storage） | `project_models`、`project_units_3d`、GLB 模型檔案 |

## 一、目前提供的功能

- 首頁列出所有已發布建案
- `/view/[case_key]` 3D 看屋頁
- **量體模式**：沒有 GLB 模型時，依棟別／樓層／戶別資料即時生成 3D 建築
- **模型模式**：設定 `building_model_url` 後自動改載入 GLB 建築模型
- 棟別、銷售狀態、樓層聚焦三種篩選
- 點選 3D 戶別 → 右側面板顯示坪數、格局、單價、總價、銷售狀態
- 戶別清單可直接點選，3D 同步高亮
- 未設定 Supabase 時自動使用示範資料（`/view/demo`），可先看畫面

## 二、本機啟動

```bash
cd viewer
npm install
cp .env.example .env.local   # 填入 Supabase URL 與 anon key
npm run dev                  # http://localhost:3000
```

沒有 `.env.local` 也能啟動，此時會顯示示範建案。

## 三、Supabase 設定

1. 到 Supabase Dashboard → SQL Editor
2. 貼上並執行 `../supabase/migrations/001_viewer_schema.sql`
3. 建立兩個資料表：`project_models`、`project_units_3d`
4. RLS 已設定為「公開唯讀已發布建案」，寫入需使用 `service_role` key（由 Streamlit 後台執行）

### 資料表欄位重點

`project_models`

| 欄位 | 說明 |
|---|---|
| `case_key` | 建案唯一鍵，需與 Streamlit 的建案名稱一致 |
| `display_name` | 前台顯示名稱 |
| `building_model_url` | GLB／GLTF 模型公開網址，留空則使用量體模式 |
| `max_floor` | 最高樓層，供相機與樓層滑桿使用 |
| `is_published` | `false` 時前台不顯示此案 |

`project_units_3d`

| 欄位 | 說明 |
|---|---|
| `building` / `floor` / `unit_no` | 棟別、樓層、戶號（三者唯一） |
| `area_ping` | 坪數（建議為扣除車位後的建坪） |
| `unit_price` / `total_price` | 單價（萬/坪）、總價（萬） |
| `status` | `available` 可售、`reserved` 保留、`sold` 已售、`hidden` 不顯示 |
| `object_name` | 對應 GLB 模型內的物件名稱，用於 3D 高亮 |
| `floorplan_url` | 該戶平面圖網址 |

## 四、Streamlit 後台串接

在 Streamlit Secrets 加入：

```toml
VIEWER_BASE_URL = "https://你的-viewer.vercel.app"
SUPABASE_SERVICE_ROLE_KEY = "你的 service_role key"
```

設定後，個案頁面會出現：

- 右側資訊欄最上方：「🏠 開啟 3D 自主賞屋」
- 「🏠 3D 自主賞屋（發布與預覽）」區塊：「🚀 發布此案到 3D 看屋」

發布時會把該案的棟別、戶別、坪數、單價寫入 `project_units_3d`，
並在 `project_models` 建立對應設定。實價登錄揭露的戶別會標記為 `sold`；
若要把未售戶顯示為可售，直接在 Supabase 將該列 `status` 改為 `available`。

## 五、GLB 模型規範

- 格式：`.glb`（建議）或 `.gltf`
- 模型會自動縮放並貼齊地面，不需要固定單位
- 若要支援「點擊 3D 戶別」與高亮，模型內每個戶別的物件名稱需與
  `project_units_3d.object_name` 一致，例如 `A_12_A5`
- 建議壓縮：Draco（幾何）+ KTX2（貼圖），可大幅降低手機載入時間

## 六、部署（Vercel）

1. 在 Vercel 匯入本 GitHub Repository
2. **Root Directory 設為 `viewer`**
3. Framework Preset 會自動偵測為 Next.js
4. 設定環境變數：
   - `NEXT_PUBLIC_SUPABASE_URL`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY`
5. 部署完成後，把網址填入 Streamlit 的 `VIEWER_BASE_URL`

> `SUPABASE_SERVICE_ROLE_KEY` 只能放在 Streamlit，**不可**放進 Vercel 前端環境變數。

## 七、目錄結構

```
viewer/
├── app/
│   ├── page.tsx                 建案列表
│   ├── view/[caseKey]/page.tsx  3D 看屋頁（server component）
│   ├── layout.tsx
│   └── globals.css
├── components/
│   ├── ViewerShell.tsx          前端狀態、篩選、版面
│   ├── Scene.tsx                Canvas、光源、控制器
│   ├── ProceduralBuilding.tsx   依資料生成的建築量體
│   ├── GlbBuilding.tsx          GLB 模型載入與戶別高亮
│   └── UnitPanel.tsx            戶別資訊與清單
└── lib/
    ├── supabase.ts              Supabase client
    ├── queries.ts               建案／戶別查詢
    ├── demo.ts                  示範資料
    ├── types.ts                 型別定義
    └── format.ts                數字格式化
```

## 八、後續階段

1. 地圖與生活機能（Mapbox / Google Maps + POI）
2. 日照與陰影模擬（時間滑桿 + SunCalc）
3. AI 顧問（建案資料 RAG + 語音）
4. 預約表單與客戶行為追蹤
