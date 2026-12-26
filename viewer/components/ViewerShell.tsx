"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import {
  Building2,
  CloudRain,
  Grid2x2,
  Map as MapIcon,
  Sun,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import AiAdvisorDrawer from "./AiAdvisorDrawer";
import type { BuildingViewMode } from "./ArchitecturalBuilding";
import FloorRuler from "./FloorRuler";
import SunLightBar from "./SunLightBar";
import { MediaCarouselModal, WelcomeOverlay } from "./WelcomeOverlay";
import { fmtNumber, fmtWan } from "@/lib/format";
import { computeSunState, getTaiwanNowMinutes } from "@/lib/sun";
import {
  STATUS_LABEL,
  unitId,
  type AdvisorAction,
  type NeighborBuilding,
  type PoiItem,
  type ProjectUnit,
  type SunSeason,
  type ViewerData,
  type WeatherInfo,
} from "@/lib/types";
import { fetchLiveWeather } from "@/lib/weather";

const Scene = dynamic(() => import("./Scene"), {
  ssr: false,
  loading: () => (
    <div className="stage-loading">
      <span className="spinner" />
      正在建置 3D 建築與日照場景…
    </div>
  ),
});

const NeighborhoodMap3D = dynamic(() => import("./NeighborhoodMap3D"), {
  ssr: false,
  loading: () => (
    <div className="stage-loading">
      <span className="spinner" />
      正在載入 3D 鄰棟與周邊生活圈…
    </div>
  ),
});

const TOUR_STEPS = [
  "步驟 1/4：滑動右側「樓層尺」，即時高光想看的樓層高度",
  "步驟 2/4：點「整層打開」俯看標準層配置，再點任一戶看 3D 整戶抽出",
  "步驟 3/4：點右上「光線」拖拉日出到日落，或切換「周邊地圖」看步行路線與模擬一天",
  "步驟 4/4：隨時點底部「AI 顧問」問單價、捷運、急診或直接預約現場賞屋",
];

export default function ViewerShell({ data }: { data: ViewerData }) {
  const { project, units, salesBoards, lvrSummary, nearbyCases = [], isDemo } = data;
  const lat = project.latitude ?? 25.0085;
  const lon = project.longitude ?? 121.4593;

  const buildings = useMemo(() => {
    const set = new Set<string>();
    for (const u of units) set.add(u.building?.trim() || "A");
    const arr = Array.from(set).sort((a, b) => a.localeCompare(b, "zh-Hant"));
    return arr.length > 0 ? arr : ["A", "B", "C"];
  }, [units]);

  const maxFloor = useMemo(() => {
    const fromUnits = units.reduce((m, u) => Math.max(m, u.floor || 0), 0);
    return Math.max(project.max_floor ?? 0, fromUnits, 12);
  }, [project.max_floor, units]);

  // 1. 首參／回訪迎賓狀態
  const [isEmbed, setIsEmbed] = useState(false);
  const [showWelcome, setShowWelcome] = useState(true);
  const [visitCount, setVisitCount] = useState(0);
  const [tourStep, setTourStep] = useState<number | null>(null);

  // 2. 主舞台切換：3D 建築 vs 3D 周邊生活圈地圖
  const [mainStage, setMainStage] = useState<"building" | "map">("building");

  // 3. 3D 建築互動狀態（棟別／樓層／整層打開／單戶抽出／線稿）
  const [selectedBuilding, setSelectedBuilding] = useState<string>(buildings[1] || buildings[0] || "A");
  const [activeFloor, setActiveFloor] = useState<number | null>(Math.min(12, maxFloor));
  const [viewMode, setViewMode] = useState<BuildingViewMode>("tower");
  const [selectedUnit, setSelectedUnit] = useState<ProjectUnit | null>(null);
  const [wireframe, setWireframe] = useState(false);

  // 4. 天文日照模擬
  const [sunPanelOpen, setSunPanelOpen] = useState(false);
  const [sunMinutes, setSunMinutes] = useState<number>(10 * 60 + 30);
  const [sunSeason, setSunSeason] = useState<SunSeason>("today");
  const [sunPlaying, setSunPlaying] = useState(false);

  // 5. 即時天氣同步（可手動覆蓋體驗下雨效果）
  const [weather, setWeather] = useState<WeatherInfo>({
    temperatureC: 22,
    condition: "clear",
    label: "載入中",
    rainIntensity: 0,
    localTimeText: "14:00",
    isLive: false,
  });
  const [weatherOverride, setWeatherOverride] = useState<"auto" | "clear" | "rain" | "storm">("auto");

  // 6. 周邊 POI & 鄰棟 3D 資料
  const [pois, setPois] = useState<PoiItem[]>([]);
  const [neighbors, setNeighbors] = useState<NeighborBuilding[]>([]);
  const [activeRoutePoiId, setActiveRoutePoiId] = useState<string | null>(null);
  const [simulateTrigger, setSimulateTrigger] = useState(0);

  // 7. 電子表板燈箱 & AI 顧問面板
  const [mediaIdx, setMediaIdx] = useState<number | null>(null);
  const [advisorOpen, setAdvisorOpen] = useState(false);

  // 讀取回訪次數 + 拉取即時氣象 + 拉取周邊真實 POI 與 3D 鄰棟
  useEffect(() => {
    try {
      const sp = new URLSearchParams(window.location.search);
      if (sp.get("embed") === "1") {
        setIsEmbed(true);
        setShowWelcome(false);
      }
      if (sp.get("tab") === "map") {
        setMainStage("map");
      }
    } catch {
      // ignore
    }
    try {
      const storageKey = `fh_visits_${project.case_key}`;
      const prev = Number(window.localStorage.getItem(storageKey) || "0");
      setVisitCount(Number.isFinite(prev) ? prev : 0);
    } catch {
      // ignore storage blocked
    }

    void fetchLiveWeather(lat, lon).then((w) => setWeather(w));

    fetch(`/api/poi?lat=${lat}&lon=${lon}`)
      .then((r) => r.json())
      .then((d: { pois?: PoiItem[]; neighbors?: NeighborBuilding[] }) => {
        if (Array.isArray(d.pois)) setPois(d.pois);
        if (Array.isArray(d.neighbors)) setNeighbors(d.neighbors);
      })
      .catch(() => undefined);
  }, [lat, lon, project.case_key]);

  // 日照時間軸自動播放
  useEffect(() => {
    if (!sunPlaying) return;
    const id = window.setInterval(() => {
      setSunMinutes((m) => (m >= 1170 ? 360 : m + 8));
    }, 120);
    return () => window.clearInterval(id);
  }, [sunPlaying]);

  const sun = useMemo(
    () => computeSunState(lat, lon, sunMinutes, sunSeason),
    [lat, lon, sunMinutes, sunSeason],
  );

  const effectiveRain = useMemo(() => {
    if (weatherOverride === "clear") return 0;
    if (weatherOverride === "rain") return 0.6;
    if (weatherOverride === "storm") return 1.0;
    return weather.rainIntensity;
  }, [weather.rainIntensity, weatherOverride]);

  const weatherBadgeText =
    weatherOverride === "rain"
      ? "體驗小雨"
      : weatherOverride === "storm"
      ? "體驗大雨"
      : weatherOverride === "clear"
      ? "晴朗"
      : weather.label;

  const currentFloorUnits = useMemo(() => {
    if (!activeFloor) return [];
    return units
      .filter((u) => (u.building?.trim() || "A") === selectedBuilding && u.floor === activeFloor)
      .sort((a, b) => a.unit_no.localeCompare(b.unit_no, "zh-Hant", { numeric: true }));
  }, [units, selectedBuilding, activeFloor]);

  const recordVisit = () => {
    const next = visitCount + 1;
    setVisitCount(next);
    try {
      window.localStorage.setItem(`fh_visits_${project.case_key}`, String(next));
    } catch {
      // ignore
    }
  };

  const handleEnterFirst = () => {
    recordVisit();
    setShowWelcome(false);
    setTourStep(0);
  };

  const handleEnterReturn = () => {
    recordVisit();
    setShowWelcome(false);
    setAdvisorOpen(true);
  };

  const handleOpenFloor = (building: string, floor: number) => {
    setSelectedBuilding(building);
    setActiveFloor(floor);
    setSelectedUnit(null);
    setViewMode("floor-open");
    setMainStage("building");
  };

  const handleSelectUnit = (unit: ProjectUnit) => {
    setSelectedBuilding(unit.building?.trim() || "A");
    setActiveFloor(unit.floor);
    setSelectedUnit(unit);
    setViewMode("unit-pullout");
    setMainStage("building");
  };

  const handleSelectByObjectName = (objectName: string) => {
    const m = units.find((u) => u.object_name === objectName);
    if (m) handleSelectUnit(m);
  };

  const handleAdvisorAction = (action: AdvisorAction) => {
    if (action.type === "route") {
      setMainStage("map");
      setActiveRoutePoiId(action.poiId);
    } else if (action.type === "open_map") {
      setMainStage("map");
    } else if (action.type === "simulate_day") {
      setMainStage("map");
      setSimulateTrigger((n) => n + 1);
    } else if (action.type === "focus_floor") {
      setMainStage("building");
      setActiveFloor(Math.max(2, Math.min(maxFloor, action.floor)));
      setViewMode("tower");
    } else if (action.type === "toggle_sun") {
      setMainStage("building");
      setSunPanelOpen(true);
      if (action.minutes) setSunMinutes(action.minutes);
    }
  };

  const cycleWeatherDemo = () => {
    setWeatherOverride((prev) =>
      prev === "auto" ? "rain" : prev === "rain" ? "storm" : prev === "storm" ? "clear" : "auto",
    );
  };

  const selectedUnitLabel = selectedUnit
    ? `${selectedUnit.building || "A"}棟 ${selectedUnit.floor}F ${selectedUnit.unit_no}`
    : null;

  return (
    <div className="fh-app">
      {/* 頂部精簡狀態列 */}
      <header className="fh-topbar">
        <div className="fh-topbar-left">
          <Link href="/" className="fh-back-pill">
            ← 雙北行情地圖
          </Link>
          {!isEmbed ? (
            <a
              href="https://real-estate-ai-dashboard-6w3ytet9zvpwv6lmssqrqv.streamlit.app/"
              target="_blank"
              rel="noreferrer"
              className="fh-back-pill"
              title="返回 Streamlit 戰情儀表板"
            >
              📊 戰情室
            </a>
          ) : null}
          <div className="fh-case-meta">
            <h1>{project.display_name || project.case_key}</h1>
            <span>
              {project.district || "雙北核心"} · 最高 {maxFloor}F
              {lvrSummary.avg_unit_price ? ` · 實登均價 ${lvrSummary.avg_unit_price} 萬/坪` : ""}
              {lvrSummary.tx_count > 0 ? `（${lvrSummary.tx_count}筆）` : ""}
              {isDemo ? " · 示範模式" : ""}
            </span>
          </div>
        </div>

        <div className="fh-topbar-right">
          {/* 主舞台切換：3D 建築 vs 3D 周邊地圖 */}
          <div className="stage-switch">
            <button
              type="button"
              className={mainStage === "building" ? "active" : ""}
              onClick={() => setMainStage("building")}
            >
              <Building2 size={14} />
              3D 建築
            </button>
            <button
              type="button"
              className={mainStage === "map" ? "active" : ""}
              onClick={() => setMainStage("map")}
            >
              <MapIcon size={14} />
              周邊地圖
            </button>
          </div>

          {/* 即時時間與天氣同步鈕（點擊可體驗下雨） */}
          <button
            type="button"
            className={`status-pill ${effectiveRain > 0 ? "rain" : ""}`}
            onClick={cycleWeatherDemo}
            title="與現場 Open-Meteo 天氣即時同步；點擊可切換體驗晴天／下雨／大雨"
          >
            <CloudRain size={13} />
            <span>
              {weather.localTimeText} · {weather.temperatureC}° {weatherBadgeText}
            </span>
          </button>

          {/* 日照光線模擬開關 */}
          <button
            type="button"
            className={`status-pill ${sunPanelOpen ? "active" : ""}`}
            onClick={() => {
              setMainStage("building");
              setSunPanelOpen((o) => !o);
            }}
          >
            <Sun size={13} />
            <span>光線</span>
          </button>
        </div>
      </header>

      {/* 首參貴賓互動導覽提示條 */}
      {tourStep !== null ? (
        <div className="tour-banner">
          <span>{TOUR_STEPS[tourStep]}</span>
          <div className="tour-actions">
            {tourStep < TOUR_STEPS.length - 1 ? (
              <button type="button" onClick={() => setTourStep(tourStep + 1)}>
                下一步 →
              </button>
            ) : null}
            <button type="button" className="muted" onClick={() => setTourStep(null)}>
              略過
            </button>
          </div>
        </div>
      ) : null}

      {/* 中央主互動舞台 */}
      <main className="fh-stage">
        {mainStage === "building" ? (
          <>
            <Scene
              units={units}
              maxFloor={maxFloor}
              modelUrl={project.building_model_url}
              selectedBuilding={selectedBuilding}
              activeFloor={activeFloor}
              selectedUnit={selectedUnit}
              viewMode={viewMode}
              wireframe={wireframe}
              sun={sun}
              rainIntensity={effectiveRain}
              hideLabels={showWelcome}
              onSelectUnit={handleSelectUnit}
              onSelectByObjectName={handleSelectByObjectName}
              onOpenFloor={handleOpenFloor}
            />

            {/* 左上角視角模式與目前狀態 */}
            <div className="hud-mode-bar">
              <button
                type="button"
                className={viewMode === "tower" ? "active" : ""}
                onClick={() => {
                  setViewMode("tower");
                  setSelectedUnit(null);
                }}
              >
                大樓
              </button>
              <button
                type="button"
                className={viewMode === "surround" ? "active" : ""}
                onClick={() => {
                  setViewMode("surround");
                  setSelectedUnit(null);
                }}
              >
                四面鄰地
              </button>
              <button
                type="button"
                className={viewMode === "lobby" ? "active" : ""}
                onClick={() => {
                  setViewMode("lobby");
                  setSelectedUnit(null);
                }}
              >
                一樓
              </button>
              {viewMode === "floor-open" || viewMode === "unit-pullout" ? (
                <button
                  type="button"
                  className="back-tower-btn"
                  onClick={() => {
                    if (viewMode === "unit-pullout") {
                      setViewMode("floor-open");
                      setSelectedUnit(null);
                    } else {
                      setViewMode("tower");
                    }
                  }}
                >
                  {viewMode === "unit-pullout" ? "← 回整層平面" : "← 回全棟外觀"}
                </button>
              ) : null}
            </div>

            {/* 左下角線稿切換按鈕（還原影片左下「線稿」） */}
            <button
              type="button"
              className={`wireframe-btn ${wireframe ? "active" : ""}`}
              onClick={() => setWireframe((w) => !w)}
            >
              <Grid2x2 size={14} />
              線稿
            </button>

            {/* 單戶 3D 抽出時的精準規格浮動卡 */}
            {viewMode === "unit-pullout" && selectedUnit ? (
              <div className="pulled-unit-card">
                <div className="pulled-unit-head">
                  <div>
                    <span className="pulled-badge">
                      {selectedUnit.unit_no} · {selectedUnit.floor} 樓 · 整戶 3D 抽出
                    </span>
                    <strong>
                      {selectedUnit.unit_type || "標準格局"} ·{" "}
                      {selectedUnit.area_ping ? `${selectedUnit.area_ping} 坪` : "—"}
                    </strong>
                  </div>
                  <button
                    type="button"
                    className="icon-btn"
                    onClick={() => {
                      setViewMode("floor-open");
                      setSelectedUnit(null);
                    }}
                  >
                    <X size={16} />
                  </button>
                </div>
                <div className="pulled-metrics">
                  <div>
                    <span>參考單價</span>
                    <b>{selectedUnit.unit_price ? `${fmtNumber(selectedUnit.unit_price, 1)} 萬/坪` : "—"}</b>
                  </div>
                  <div>
                    <span>參考總價</span>
                    <b>{fmtWan(selectedUnit.total_price)}</b>
                  </div>
                  <div>
                    <span>狀態</span>
                    <b>{STATUS_LABEL[selectedUnit.status]}</b>
                  </div>
                  <div>
                    <span>座向視野</span>
                    <b>{selectedUnit.view_direction || "雙面採光"}</b>
                  </div>
                </div>
                {selectedUnit.floorplan_url ? (
                  <a
                    href={selectedUnit.floorplan_url}
                    target="_blank"
                    rel="noreferrer"
                    className="pulled-fp-link"
                  >
                    檢視高解析原始平面圖 ↗
                  </a>
                ) : null}
              </div>
            ) : null}

            {/* 右側樓層滑尺 */}
            <FloorRuler
              maxFloor={maxFloor}
              activeFloor={activeFloor}
              isLobby={viewMode === "lobby"}
              onSelectFloor={(f) => {
                setActiveFloor(f);
                if (viewMode === "lobby") setViewMode("tower");
              }}
              onSelectLobby={() => {
                setActiveFloor(null);
                setSelectedUnit(null);
                setViewMode("lobby");
              }}
              onOpenFloor={(f) => handleOpenFloor(selectedBuilding, f)}
            />

            {/* 建築底部抽屜：日照拉桿 OR 整層戶別選擇列 OR 電子表板圖卡列 */}
            <div className="building-bottom-dock">
              {sunPanelOpen ? (
                <SunLightBar
                  sun={sun}
                  season={sunSeason}
                  playing={sunPlaying}
                  onChangeMinutes={(m) => {
                    setSunPlaying(false);
                    setSunMinutes(m);
                  }}
                  onChangeSeason={setSunSeason}
                  onTogglePlay={() => setSunPlaying((p) => !p)}
                  onResetNow={() => {
                    setSunPlaying(false);
                    setSunSeason("today");
                    setSunMinutes(getTaiwanNowMinutes());
                  }}
                  onClose={() => {
                    setSunPlaying(false);
                    setSunPanelOpen(false);
                  }}
                />
              ) : viewMode === "floor-open" && activeFloor ? (
                <div className="floor-units-sheet">
                  <div className="floor-sheet-head">
                    <strong>{activeFloor} 樓</strong>
                    <div className="floor-building-tabs">
                      {buildings.map((b) => (
                        <button
                          key={b}
                          type="button"
                          className={selectedBuilding === b ? "active" : ""}
                          onClick={() => setSelectedBuilding(b)}
                        >
                          {b} 棟
                        </button>
                      ))}
                    </div>
                    <span className="floor-sheet-tip">點任一戶 3D 抽出來看室內格局</span>
                  </div>
                  <div className="floor-units-grid">
                    {currentFloorUnits.map((u) => (
                      <button
                        key={unitId(u)}
                        type="button"
                        className={`floor-unit-card ${
                          selectedUnit && unitId(selectedUnit) === unitId(u) ? "active" : ""
                        }`}
                        onClick={() => handleSelectUnit(u)}
                      >
                        <div className="fuc-top">
                          <strong>{u.unit_no}</strong>
                          {u.has_lvr ? <span className="lvr-tag">實價登錄</span> : null}
                        </div>
                        <div className="fuc-meta">
                          {u.unit_type?.slice(0, 2) || "3房"} · {u.area_ping ? `${Math.round(u.area_ping)}坪` : ""}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="media-strip">
                  {salesBoards.slice(0, 10).map((slide, idx) => (
                    <button
                      key={slide.id}
                      type="button"
                      className="media-thumb-card"
                      onClick={() => setMediaIdx(idx)}
                    >
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={slide.image_url} alt={slide.title} />
                      <span>{slide.category}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </>
        ) : (
          <NeighborhoodMap3D
            project={project}
            pois={pois}
            neighbors={neighbors}
            nearbyCases={nearbyCases}
            activeRoutePoiId={activeRoutePoiId}
            rainIntensity={effectiveRain}
            simulateTrigger={simulateTrigger}
            onSelectPoi={() => undefined}
          />
        )}
      </main>

      {/* 底部 24 小時 AI 專屬賞屋顧問（常駐且可展開／收合） */}
      <AiAdvisorDrawer
        project={project}
        lvrSummary={lvrSummary}
        pois={pois}
        neighbors={neighbors}
        visitCount={Math.max(1, visitCount)}
        selectedUnitLabel={selectedUnitLabel}
        open={advisorOpen}
        onToggleOpen={setAdvisorOpen}
        onAdvisorAction={handleAdvisorAction}
      />

      {/* 首參／回訪迎賓覆蓋層 */}
      {showWelcome ? (
        <WelcomeOverlay
          caseName={project.display_name || project.case_key}
          district={project.district}
          visitCount={visitCount}
          onEnterFirst={handleEnterFirst}
          onEnterReturn={handleEnterReturn}
        />
      ) : null}

      {/* 電子表板大圖輪播燈箱 */}
      {mediaIdx !== null ? (
        <MediaCarouselModal
          slides={salesBoards}
          index={mediaIdx}
          onChangeIndex={setMediaIdx}
          onClose={() => setMediaIdx(null)}
        />
      ) : null}
    </div>
  );
}
