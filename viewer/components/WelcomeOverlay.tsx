"use client";

import { ChevronLeft, ChevronRight, X } from "lucide-react";
import type { SalesBoardSlide } from "@/lib/types";

export function WelcomeOverlay({
  caseName,
  district,
  visitCount,
  onEnterFirst,
  onEnterReturn,
}: {
  caseName: string;
  district?: string | null;
  visitCount: number;
  onEnterFirst: () => void;
  onEnterReturn: () => void;
}) {
  return (
    <div className="welcome-overlay">
      <div className="welcome-top">
        <div className="welcome-cn">自主賞屋</div>
        <div className="welcome-en">FUTURE HOME · AI AGENT</div>
        <div className="welcome-case">
          {caseName}
          {district ? ` · ${district}` : ""}
        </div>
      </div>

      <div className="welcome-bottom">
        <div className="welcome-sub">3D 立體模型・實價登錄・AI 專屬顧問即時導覽</div>
        <div className="welcome-btns">
          <button type="button" className="welcome-btn primary" onClick={onEnterFirst}>
            首參貴賓
          </button>
          <button type="button" className="welcome-btn secondary" onClick={onEnterReturn}>
            回訪貴賓{visitCount > 0 ? `（第 ${visitCount + 1} 次）` : ""}
          </button>
        </div>
        <p className="welcome-note">
          3D 示意，最終依現場銷售為準 · 國土測繪與 OpenStreetMap 圖資
        </p>
      </div>
    </div>
  );
}

export function MediaCarouselModal({
  slides,
  index,
  onChangeIndex,
  onClose,
}: {
  slides: SalesBoardSlide[];
  index: number;
  onChangeIndex: (idx: number) => void;
  onClose: () => void;
}) {
  const slide = slides[index];
  if (!slide) return null;

  return (
    <div className="media-modal-backdrop" onClick={onClose}>
      <div className="media-modal" onClick={(e) => e.stopPropagation()}>
        <div className="media-modal-head">
          <div>
            <span className="media-tag">{slide.category}</span>
            <strong>{slide.title}</strong>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="關閉">
            <X size={18} />
          </button>
        </div>

        <div className="media-modal-img-wrap">
          <button
            type="button"
            className="media-nav left"
            onClick={() => onChangeIndex((index - 1 + slides.length) % slides.length)}
            aria-label="上一張"
          >
            <ChevronLeft size={20} />
          </button>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={slide.image_url} alt={slide.title} className="media-modal-img" />
          <button
            type="button"
            className="media-nav right"
            onClick={() => onChangeIndex((index + 1) % slides.length)}
            aria-label="下一張"
          >
            <ChevronRight size={20} />
          </button>
        </div>

        {slide.caption ? <p className="media-modal-caption">{slide.caption}</p> : null}
        <div className="media-modal-counter">
          {index + 1} / {slides.length}
        </div>
      </div>
    </div>
  );
}
