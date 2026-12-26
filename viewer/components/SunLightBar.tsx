"use client";

import { Pause, Play, RotateCcw } from "lucide-react";
import type { SunState } from "@/lib/sun";
import type { SunSeason } from "@/lib/types";

type Props = {
  sun: SunState;
  season: SunSeason;
  playing: boolean;
  onChangeMinutes: (mins: number) => void;
  onChangeSeason: (season: SunSeason) => void;
  onTogglePlay: () => void;
  onResetNow: () => void;
  onClose: () => void;
};

export default function SunLightBar({
  sun,
  season,
  playing,
  onChangeMinutes,
  onChangeSeason,
  onTogglePlay,
  onResetNow,
  onClose,
}: Props) {
  return (
    <div className="sun-bar">
      <div className="sun-bar-top">
        <button
          type="button"
          className="sun-play-btn"
          onClick={onTogglePlay}
          aria-label={playing ? "暫停日照動畫" : "播放日照動畫"}
        >
          {playing ? <Pause size={16} /> : <Play size={16} />}
        </button>

        <div className="sun-time-block">
          <div className="sun-time-val">{sun.timeText}</div>
          <div className="sun-time-dir">
            {sun.directionLabel}（仰角 {sun.altitudeDeg}°）
          </div>
        </div>

        <div className="sun-season-group">
          {(
            [
              ["today", "今天"],
              ["summer", "夏天"],
              ["winter", "冬天"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`sun-season-btn ${season === key ? "active" : ""}`}
              onClick={() => onChangeSeason(key)}
            >
              {label}
            </button>
          ))}
        </div>

        <button type="button" className="sun-reset-btn" onClick={onResetNow} title="回到現在時間">
          <RotateCcw size={13} />
          回到現在
        </button>
        <button type="button" className="sun-close-btn" onClick={onClose} aria-label="關閉光線模擬">
          ×
        </button>
      </div>

      <div className="sun-slider-wrap">
        <input
          type="range"
          min={330}
          max={1230}
          step={5}
          value={Math.max(330, Math.min(1230, sun.minutes))}
          onChange={(e) => onChangeMinutes(Number(e.target.value))}
          aria-label="日照時間"
        />
        <div className="sun-slider-marks">
          <span>日出 {sun.sunriseText}</span>
          <span>正午 12:00</span>
          <span>日落 {sun.sunsetText}</span>
        </div>
      </div>
    </div>
  );
}
