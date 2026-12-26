"use client";

import { STATUS_COLOR, STATUS_LABEL, unitId, type ProjectUnit } from "@/lib/types";
import { fmtNumber, fmtPing, fmtWan } from "@/lib/format";

type Props = {
  units: ProjectUnit[];
  selected: ProjectUnit | null;
  onSelect: (unit: ProjectUnit) => void;
  onClearSelection: () => void;
};

export default function UnitPanel({ units, selected, onSelect, onClearSelection }: Props) {
  return (
    <aside className="panel">
      <div className="panel-block">
        <div className="panel-heading">
          <span>已選戶別</span>
          {selected ? (
            <button type="button" className="link-button" onClick={onClearSelection}>
              取消選取
            </button>
          ) : null}
        </div>

        {selected ? (
          <div className="unit-detail">
            <div className="unit-detail-top">
              <div>
                <div className="unit-detail-no">{selected.unit_no}</div>
                <div className="unit-detail-sub">
                  {selected.building ?? "A"} 棟 · {selected.floor}F
                  {selected.view_direction ? ` · 朝${selected.view_direction}` : ""}
                </div>
              </div>
              <span
                className="status-chip"
                style={{
                  color: STATUS_COLOR[selected.status],
                  borderColor: STATUS_COLOR[selected.status],
                }}
              >
                {STATUS_LABEL[selected.status]}
              </span>
            </div>

            <dl className="unit-metrics">
              <div>
                <dt>格局</dt>
                <dd>{selected.unit_type ?? "—"}</dd>
              </div>
              <div>
                <dt>坪數</dt>
                <dd>{fmtPing(selected.area_ping)}</dd>
              </div>
              <div>
                <dt>單價</dt>
                <dd>{selected.unit_price ? `${fmtNumber(selected.unit_price, 1)} 萬/坪` : "—"}</dd>
              </div>
              <div>
                <dt>總價</dt>
                <dd>{fmtWan(selected.total_price)}</dd>
              </div>
            </dl>

            {selected.floorplan_url ? (
              <a
                className="ghost-button"
                href={selected.floorplan_url}
                target="_blank"
                rel="noreferrer"
              >
                查看此戶平面圖
              </a>
            ) : null}
          </div>
        ) : (
          <p className="empty-hint">
            在 3D 模型上點選戶別，或從下方清單挑選，即可查看坪數、單價與銷售狀態。
          </p>
        )}
      </div>

      <div className="panel-block panel-list">
        <div className="panel-heading">
          <span>戶別清單</span>
          <span className="muted-count">{units.length} 戶</span>
        </div>

        <ul className="unit-list">
          {units.map((unit) => {
            const id = unitId(unit);
            const active = selected ? unitId(selected) === id : false;

            return (
              <li key={id}>
                <button
                  type="button"
                  className={active ? "unit-row active" : "unit-row"}
                  onClick={() => onSelect(unit)}
                >
                  <span
                    className="unit-dot"
                    style={{ background: STATUS_COLOR[unit.status] }}
                    aria-hidden
                  />
                  <span className="unit-row-main">
                    <span className="unit-row-no">{unit.unit_no}</span>
                    <span className="unit-row-meta">
                      {unit.floor}F · {unit.unit_type ?? "—"}
                    </span>
                  </span>
                  <span className="unit-row-price">
                    {unit.unit_price ? `${fmtNumber(unit.unit_price, 1)} 萬/坪` : "—"}
                  </span>
                </button>
              </li>
            );
          })}
          {units.length === 0 ? (
            <li className="empty-hint">目前篩選條件沒有符合的戶別。</li>
          ) : null}
        </ul>
      </div>
    </aside>
  );
}
