"use client";

import { CalendarCheck, Mic, MicOff, Send, Volume2, VolumeX, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type {
  AdvisorAction,
  AdvisorMessage,
  LvrSummary,
  NeighborBuilding,
  PoiItem,
  ProjectModel,
} from "@/lib/types";

type Props = {
  project: ProjectModel;
  lvrSummary: LvrSummary;
  pois: PoiItem[];
  neighbors: NeighborBuilding[];
  visitCount: number;
  selectedUnitLabel: string | null;
  open: boolean;
  onToggleOpen: (open: boolean) => void;
  onAdvisorAction: (action: AdvisorAction) => void;
};

const QUICK_PROMPTS = [
  "我要預約",
  "一坪多少？",
  "隔壁蓋多高、離多遠？",
  "走到捷運幾分鐘？",
  "半夜發燒去哪看急診？",
  "買菜去哪裡？",
  "看日照光線",
];

type SpeechRecognitionCtor = new () => {
  lang: string;
  interimResults: boolean;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onend: (() => void) | null;
  onerror: (() => void) | null;
  start: () => void;
  stop: () => void;
};

export default function AiAdvisorDrawer({
  project,
  lvrSummary,
  pois,
  neighbors,
  visitCount,
  selectedUnitLabel,
  open,
  onToggleOpen,
  onAdvisorAction,
}: Props) {
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [muted, setMuted] = useState(false);
  const [listening, setListening] = useState(false);
  const [showApptForm, setShowApptForm] = useState(false);
  const [apptName, setApptName] = useState("");
  const [apptPhone, setApptPhone] = useState("");
  const [apptTime, setApptTime] = useState("本週末下午 14:00");
  const [apptStatus, setApptStatus] = useState<string | null>(null);
  const [submittingAppt, setSubmittingAppt] = useState(false);

  const [messages, setMessages] = useState<AdvisorMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      headline: visitCount > 1 ? "歡迎回來" : "專屬顧問 24 小時在線",
      text:
        visitCount > 1
          ? `第 ${visitCount} 次回訪，想先看哪裡，直接問我；點快捷問題也能馬上在地圖畫路線給你看。`
          : `您好！我是「${project.display_name || project.case_key}」AI 賞屋顧問。想查實價、捷運距離、鄰棟棟距或急診醫療，直接問我就好。`,
      createdAt: Date.now(),
    },
  ]);

  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, showApptForm, open]);

  const speakText = (text: string) => {
    if (muted || typeof window === "undefined" || !("speechSynthesis" in window)) return;
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = "zh-TW";
      utter.rate = 1.06;
      window.speechSynthesis.speak(utter);
    } catch {
      // ignore TTS unsupported
    }
  };

  const askQuestion = async (qRaw: string) => {
    const q = qRaw.trim();
    if (!q || loading) return;
    setInput("");
    onToggleOpen(true);

    const userMsg: AdvisorMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      text: q,
      createdAt: Date.now(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setLoading(true);

    try {
      const res = await fetch("/api/advisor", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q, project, lvrSummary, pois, neighbors }),
      });
      const data = (await res.json()) as {
        headline?: string;
        text?: string;
        sourceNote?: string;
        action?: AdvisorAction;
      };

      const reply: AdvisorMessage = {
        id: `a-${Date.now()}`,
        role: "assistant",
        headline: data.headline,
        text: data.text || "已收到您的提問，歡迎進一步告訴我您偏好的房型或預算。",
        sourceNote: data.sourceNote,
        action: data.action,
        createdAt: Date.now(),
      };
      setMessages((prev) => [...prev, reply]);
      speakText(`${reply.headline ? `${reply.headline}。` : ""}${reply.text}`);

      if (data.action) {
        if (data.action.type === "open_appointment") {
          setShowApptForm(true);
        } else {
          onAdvisorAction(data.action);
        }
      }
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: "assistant",
          text: "連線忙碌中，請再試一次或直接點擊「我要預約」由現場顧問為您服務。",
          createdAt: Date.now(),
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const toggleVoice = () => {
    if (typeof window === "undefined") return;
    const w = window as unknown as {
      SpeechRecognition?: SpeechRecognitionCtor;
      webkitSpeechRecognition?: SpeechRecognitionCtor;
    };
    const Ctor = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Ctor) {
      setInput("走到捷運幾分鐘？");
      return;
    }
    const rec = new Ctor();
    rec.lang = "zh-TW";
    rec.interimResults = false;
    setListening(true);
    rec.onresult = (ev) => {
      const transcript = ev.results?.[0]?.[0]?.transcript;
      if (transcript) void askQuestion(transcript);
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    rec.start();
  };

  const submitAppointment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!apptName.trim() || !apptPhone.trim()) return;
    setSubmittingAppt(true);
    setApptStatus(null);
    try {
      const res = await fetch("/api/appointment", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          case_key: project.case_key,
          case_name: project.display_name || project.case_key,
          visitor_name: apptName.trim(),
          phone: apptPhone.trim(),
          visit_type: visitCount > 1 ? "return" : "first",
          preferred_time: apptTime,
          preferred_unit: selectedUnitLabel || "",
        }),
      });
      const json = (await res.json()) as { message?: string; error?: string };
      if (res.ok) {
        setApptStatus(json.message || "預約成功！現場顧問將儘速聯繫您。");
        setApptName("");
        setApptPhone("");
      } else {
        setApptStatus(json.error || "預約失敗，請檢查姓名與電話。");
      }
    } catch {
      setApptStatus("網路異常，請稍後再試。");
    } finally {
      setSubmittingAppt(false);
    }
  };

  const latestAssistant = [...messages].reverse().find((m) => m.role === "assistant");

  return (
    <section className={`advisor-shell ${open ? "expanded" : "compact"}`}>
      {open ? (
        <div className="advisor-body">
          <div className="advisor-head">
            <div className="advisor-head-left">
              <span className="advisor-avatar">AI</span>
              <div>
                <strong>24H 專屬賞屋顧問</strong>
                <span>{project.display_name || project.case_key}</span>
              </div>
            </div>
            <div className="advisor-head-actions">
              <button
                type="button"
                className="icon-btn"
                onClick={() => {
                  setMuted((m) => !m);
                  if (typeof window !== "undefined" && "speechSynthesis" in window) {
                    window.speechSynthesis.cancel();
                  }
                }}
                title={muted ? "開啟語音朗讀" : "靜音"}
              >
                {muted ? <VolumeX size={15} /> : <Volume2 size={15} />}
              </button>
              <button
                type="button"
                className="icon-btn"
                onClick={() => onToggleOpen(false)}
                title="收合顧問面板"
              >
                <X size={16} />
              </button>
            </div>
          </div>

          <div ref={scrollRef} className="advisor-messages">
            {messages.map((m) => (
              <div key={m.id} className={`adv-msg adv-${m.role}`}>
                {m.headline ? <div className="adv-headline">{m.headline}</div> : null}
                <p>{m.text}</p>
                {m.sourceNote ? <span className="adv-source">{m.sourceNote}</span> : null}
              </div>
            ))}
            {loading ? <div className="adv-typing">顧問正在查詢實價與周邊資料…</div> : null}

            {showApptForm ? (
              <form className="appt-card" onSubmit={submitAppointment}>
                <div className="appt-card-title">
                  <CalendarCheck size={15} />
                  預約現場專人賞屋{selectedUnitLabel ? `（關注：${selectedUnitLabel}）` : ""}
                </div>
                <div className="appt-grid">
                  <input
                    type="text"
                    required
                    placeholder="您的姓名 / 稱呼"
                    value={apptName}
                    onChange={(e) => setApptName(e.target.value)}
                  />
                  <input
                    type="tel"
                    required
                    placeholder="手機號碼"
                    value={apptPhone}
                    onChange={(e) => setApptPhone(e.target.value)}
                  />
                </div>
                <select value={apptTime} onChange={(e) => setApptTime(e.target.value)}>
                  <option>本週末下午 14:00</option>
                  <option>本週末上午 10:30</option>
                  <option>平日晚間 19:00</option>
                  <option>平日下午 15:00</option>
                </select>
                <div className="appt-actions">
                  <button type="submit" className="appt-submit" disabled={submittingAppt}>
                    {submittingAppt ? "送出中…" : "確認預約（同步至現場顧問）"}
                  </button>
                  <button
                    type="button"
                    className="appt-cancel"
                    onClick={() => setShowApptForm(false)}
                  >
                    收合
                  </button>
                </div>
                {apptStatus ? <div className="appt-status">{apptStatus}</div> : null}
              </form>
            ) : null}
          </div>
        </div>
      ) : latestAssistant ? (
        <button
          type="button"
          className="advisor-teaser"
          onClick={() => onToggleOpen(true)}
        >
          <span className="advisor-avatar">AI</span>
          <div className="advisor-teaser-text">
            <strong>{latestAssistant.headline || "AI 專屬顧問"}</strong>
            <span>{latestAssistant.text}</span>
          </div>
        </button>
      ) : null}

      {/* 快捷提問膠囊 */}
      <div className="advisor-quick-row">
        {QUICK_PROMPTS.map((q) => (
          <button
            key={q}
            type="button"
            className={`quick-pill ${q === "我要預約" ? "gold" : ""}`}
            onClick={() => void askQuestion(q)}
          >
            {q}
          </button>
        ))}
      </div>

      {/* 底部對話輸入框 + 麥克風語音 */}
      <form
        className="advisor-input-bar"
        onSubmit={(e) => {
          e.preventDefault();
          void askQuestion(input);
        }}
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="直接問，或點麥克風說「我要預約」…"
          onFocus={() => onToggleOpen(true)}
        />
        <button
          type="button"
          className={`mic-btn ${listening ? "listening" : ""}`}
          onClick={toggleVoice}
          title="語音提問"
        >
          {listening ? <MicOff size={16} /> : <Mic size={16} />}
        </button>
        <button type="submit" className="send-btn" disabled={loading || !input.trim()} title="送出">
          <Send size={15} />
        </button>
      </form>
    </section>
  );
}
