"use client";

import { useRef } from "react";

type Props = {
  maxFloor: number;
  activeFloor: number | null;
  isLobby: boolean;
  onSelectFloor: (floor: number) => void;
  onSelectLobby: () => void;
  onOpenFloor: (floor: number) => void;
};

export default function FloorRuler({
  maxFloor,
  activeFloor,
  isLobby,
  onSelectFloor,
  onSelectLobby,
  onOpenFloor,
}: Props) {
  const trackRef = useRef<HTMLDivElement>(null);

  const floorFromPointer = (clientY: number) => {
    const rect = trackRef.current?.getBoundingClientRect();
    if (!rect || rect.height <= 0) return;
    const ratio = Math.max(0, Math.min(1, (clientY - rect.top) / rect.height));
    const f = Math.round(maxFloor - ratio * (maxFloor - 1));
    if (f <= 1) {
      onSelectLobby();
    } else {
      onSelectFloor(Math.max(2, Math.min(maxFloor, f)));
    }
  };

  const ticks: number[] = [];
  ticks.push(maxFloor);
  for (let f = Math.floor((maxFloor - 1) / 6) * 6; f >= 6; f -= 6) {
    if (f !== maxFloor) ticks.push(f);
  }

  const pct =
    activeFloor !== null
      ? ((maxFloor - activeFloor) / Math.max(1, maxFloor - 1)) * 100
      : isLobby
      ? 100
      : 50;

  return (
    <aside className="floor-ruler" aria-label="樓層滑尺">
      <div className="ruler-cap">{maxFloor} 樓</div>

      <div
        ref={trackRef}
        className="ruler-track"
        onPointerDown={(e) => {
          if ((e.target as HTMLElement).closest("button")) return;
          e.currentTarget.setPointerCapture(e.pointerId);
          floorFromPointer(e.clientY);
        }}
        onPointerMove={(e) => {
          if (e.buttons === 1 && e.currentTarget.hasPointerCapture(e.pointerId)) {
            floorFromPointer(e.clientY);
          }
        }}
      >
        <div className="ruler-line" />
        {ticks.map((f) => {
          const topPct = ((maxFloor - f) / Math.max(1, maxFloor - 1)) * 100;
          return (
            <button
              key={f}
              type="button"
              className={`ruler-tick ${activeFloor === f ? "active" : ""}`}
              style={{ top: `${topPct}%` }}
              onPointerDown={(e) => e.stopPropagation()}
              onClick={(e) => {
                e.stopPropagation();
                onSelectFloor(f);
              }}
            >
              <span>{f}</span>
              <i />
            </button>
          );
        })}

        {/* 琥珀金滑動圓鈕＋浮動大字樓層提示 */}
        <div className="ruler-thumb" style={{ top: `${pct}%` }}>
          <span className="ruler-thumb-dot">↕</span>
          {activeFloor !== null ? (
            <div className="ruler-callout">
              <strong>{activeFloor} 樓</strong>
              <button
                type="button"
                className="ruler-open-btn"
                onPointerDown={(e) => e.stopPropagation()}
                onClick={(e) => {
                  e.stopPropagation();
                  onOpenFloor(activeFloor);
                }}
              >
                整層打開 →
              </button>
            </div>
          ) : null}
        </div>
      </div>

      <button
        type="button"
        className={`ruler-foot-btn ${isLobby ? "active" : ""}`}
        onClick={onSelectLobby}
      >
        大廳
      </button>
      <button
        type="button"
        className="ruler-foot-btn"
        onClick={onSelectLobby}
        title="地下室停車與迎賓車道"
      >
        停車
      </button>
    </aside>
  );
}
