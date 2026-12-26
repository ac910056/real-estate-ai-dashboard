"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useMemo, useState } from "react";
import UnitPanel from "./UnitPanel";
import { STATUS_LABEL, unitId, type ProjectUnit, type ViewerData } from "@/lib/types";

const Scene = dynamic(() => import("./Scene"), {
  ssr: false,
  loading: () => (
    <div className="stage-loading">
      <span className="spinner" />
      正在準備 3D 場景…
    </div>
  ),
});

type StatusFilter = "all" | "available" | "reserved" | "sold";

export default function ViewerShell({ data }: { data: ViewerData }) {
  const { project, units, isDemo } = data;

  const buildings = useMemo(() => {
    const set = new Set<string>();
    for (const unit of units) set.add(unit.building?.trim() || "A");
    return Array.from(set).sort((a, b) => a.localeCompare(b, "zh-Hant"));
  }, [units]);

  const floors = useMemo(() => {
    const set = new Set<number>();
    for (const unit of units) if (unit.floor > 0) set.add(unit.floor);
    return Array.from(set).sort((a, b) => a - b);
  }, [units]);

  const maxFloor = floors.length > 0 ? floors[floors.length - 1] : 1;
  const minFloor = floors.length > 0 ? floors[0] : 1;

  const [buildingFilter, setBuildingFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [floorFocusOn, setFloorFocusOn] = useState(false);
  const [focusFloorValue, setFocusFloorValue] = useState(maxFloor);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const filteredUnits = useMemo(() => {
    return units.filter((unit) => {
      const building = unit.building?.trim() || "A";
      if (buildingFilter !== "all" && building !== buildingFilter) return false;
      if (statusFilter !== "all" && unit.status !== statusFilter) return false;
      return true;
    });
  }, [units, buildingFilter, statusFilter]);

  const selectedUnit =
    filteredUnits.find((unit) => unitId(unit) === selectedId) ??
    units.find((unit) => unitId(unit) === selectedId) ??
    null;

  const stats = useMemo(() => {
    const available = units.filter((unit) => unit.status === "available");
    const prices = available
      .map((unit) => unit.unit_price)
      .filter((price): price is number => typeof price === "number" && price > 0);
    const avgPrice = prices.length > 0 ? prices.reduce((a, b) => a + b, 0) / prices.length : null;

    return {
      total: units.length,
      available: available.length,
      avgPrice,
    };
  }, [units]);

  const handleSelect = (unit: ProjectUnit) => setSelectedId(unitId(unit));

  const handleSelectByObjectName = (objectName: string) => {
    const match = units.find((unit) => unit.object_name === objectName);
    if (match) setSelectedId(unitId(match));
  };

  return (
    <div className="viewer">
      <header className="viewer-header">
        <div className="viewer-title">
          <Link href="/" className="back-link">
            ← 建案列表
          </Link>
          <h1>{project.display_name || project.case_key}</h1>
          <p className="viewer-sub">
            {buildings.length} 棟 · {stats.total} 戶 · 最高 {maxFloor}F · 可售 {stats.available} 戶
            {stats.avgPrice ? ` · 可售均價 ${stats.avgPrice.toFixed(1)} 萬/坪` : ""}
          </p>
        </div>
        <div className="viewer-header-actions">
          {isDemo ? <span className="badge badge-demo">示範資料</span> : null}
          {project.building_model_url ? (
            <span className="badge badge-model">GLB 模型</span>
          ) : (
            <span className="badge">量體模式</span>
          )}
        </div>
      </header>

      <div className="toolbar">
        <div className="toolbar-group">
          <span className="toolbar-label">棟別</span>
          <button
            type="button"
            className={buildingFilter === "all" ? "chip active" : "chip"}
            onClick={() => setBuildingFilter("all")}
          >
            全部
          </button>
          {buildings.map((building) => (
            <button
              key={building}
              type="button"
              className={buildingFilter === building ? "chip active" : "chip"}
              onClick={() => setBuildingFilter(building)}
            >
              {building} 棟
            </button>
          ))}
        </div>

        <div className="toolbar-group">
          <span className="toolbar-label">狀態</span>
          <button
            type="button"
            className={statusFilter === "all" ? "chip active" : "chip"}
            onClick={() => setStatusFilter("all")}
          >
            全部
          </button>
          {(["available", "reserved", "sold"] as const).map((status) => (
            <button
              key={status}
              type="button"
              className={statusFilter === status ? "chip active" : "chip"}
              onClick={() => setStatusFilter(status)}
            >
              {STATUS_LABEL[status]}
            </button>
          ))}
        </div>

        <div className="toolbar-group toolbar-floor">
          <label className="toolbar-checkbox">
            <input
              type="checkbox"
              checked={floorFocusOn}
              onChange={(event) => setFloorFocusOn(event.target.checked)}
            />
            聚焦樓層
          </label>
          <input
            type="range"
            min={minFloor}
            max={maxFloor}
            step={1}
            value={focusFloorValue}
            disabled={!floorFocusOn}
            onChange={(event) => setFocusFloorValue(Number(event.target.value))}
            aria-label="選擇樓層"
          />
          <span className="floor-value">{floorFocusOn ? `${focusFloorValue}F` : "全棟"}</span>
        </div>
      </div>

      <div className="viewer-body">
        <div className="stage">
          <Scene
            units={filteredUnits}
            modelUrl={project.building_model_url}
            selectedId={selectedId}
            focusFloor={floorFocusOn ? focusFloorValue : null}
            onSelect={handleSelect}
            onSelectByObjectName={handleSelectByObjectName}
          />

          <div className="stage-legend">
            {(["available", "reserved", "sold"] as const).map((status) => (
              <span key={status} className="legend-item">
                <i className={`legend-dot status-${status}`} />
                {STATUS_LABEL[status]}
              </span>
            ))}
          </div>

          {!project.building_model_url ? (
            <div className="stage-note">
              目前為「量體模式」：由資料即時生成棟別與戶別，尚未上傳 GLB 模型。
            </div>
          ) : null}

          {filteredUnits.length === 0 ? (
            <div className="stage-empty">目前篩選條件沒有符合的戶別。</div>
          ) : null}
        </div>

        <UnitPanel
          units={filteredUnits}
          selected={selectedUnit}
          onSelect={handleSelect}
          onClearSelection={() => setSelectedId(null)}
        />
      </div>
    </div>
  );
}
