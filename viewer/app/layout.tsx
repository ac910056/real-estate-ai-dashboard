import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "自主賞屋 3D｜建案互動看屋",
  description:
    "整合建案棟別、樓層、戶別、坪數與銷售狀態的 3D 自主賞屋平台，資料由 Supabase 即時提供。",
};

export const viewport: Viewport = {
  themeColor: "#0b1220",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-Hant">
      <body>{children}</body>
    </html>
  );
}
