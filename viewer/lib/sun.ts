import type { SunSeason } from "./types";

export type SunState = {
  minutes: number; // 0 ~ 1439 (台灣時間 UTC+8)
  timeText: string;
  sunriseText: string;
  sunsetText: string;
  sunriseMin: number;
  sunsetMin: number;
  azimuthDeg: number; // 0=北, 90=東, 180=南, 270=西
  altitudeDeg: number; // -90 ~ +90
  directionLabel: string;
  position: [number, number, number];
  lightIntensity: number;
  ambientIntensity: number;
  lightColor: string;
  skyTopColor: string;
  skyHorizonColor: string;
  isNight: boolean;
};

const DEG2RAD = Math.PI / 180;
const RAD2DEG = 180 / Math.PI;

export function formatMinutes(mins: number): string {
  const clamped = ((Math.round(mins) % 1440) + 1440) % 1440;
  const h = Math.floor(clamped / 60);
  const m = clamped % 60;
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

export function getTaiwanNowMinutes(): number {
  const now = new Date();
  const utcMins = now.getUTCHours() * 60 + now.getUTCMinutes();
  return (utcMins + 8 * 60) % 1440;
}

function getDayOfYear(season: SunSeason): number {
  if (season === "summer") return 172; // 夏至 6/21
  if (season === "winter") return 355; // 冬至 12/21
  const now = new Date();
  const start = new Date(now.getFullYear(), 0, 0);
  return Math.floor((now.getTime() - start.getTime()) / 86400000);
}

function directionFromAzimuth(az: number, alt: number): string {
  if (alt <= -2) return "已日落・夜間燈光";
  if (alt <= 4) return az < 180 ? "日出微光・東偏南" : "日落餘暉・西偏南";
  const dirs = ["正北", "東北", "正東", "東南", "正南", "西南", "正西", "西北"];
  const idx = Math.round((((az % 360) + 360) % 360) / 45) % 8;
  return `太陽在${dirs[idx]}`;
}

export function computeSunState(
  lat: number,
  lon: number,
  minutes: number,
  season: SunSeason,
): SunState {
  const doy = getDayOfYear(season);
  // 太陽赤緯角 (近似天文公式，精度 < 0.5°)
  const decl = 23.44 * Math.sin(DEG2RAD * ((360 / 365) * (doy - 81)));
  const declRad = decl * DEG2RAD;
  const latRad = lat * DEG2RAD;

  // 經度時差（台灣 UTC+8 基準經度為 120°E）
  const lonOffsetMin = (lon - 120) * 4;
  const solarTimeMin = minutes + lonOffsetMin;
  const hourAngleDeg = (solarTimeMin / 60 - 12) * 15;
  const haRad = hourAngleDeg * DEG2RAD;

  // 仰角
  const sinAlt =
    Math.sin(latRad) * Math.sin(declRad) +
    Math.cos(latRad) * Math.cos(declRad) * Math.cos(haRad);
  const altRad = Math.asin(Math.max(-1, Math.min(1, sinAlt)));
  const altitudeDeg = altRad * RAD2DEG;

  // 方位角
  const cosAz =
    (Math.sin(declRad) - Math.sin(altRad) * Math.sin(latRad)) /
    Math.max(Math.cos(altRad) * Math.cos(latRad), 0.0001);
  let azDeg = Math.acos(Math.max(-1, Math.min(1, cosAz))) * RAD2DEG;
  if (hourAngleDeg > 0) azDeg = 360 - azDeg;

  // 日出日落時間計算
  const cosH0 = Math.max(
    -1,
    Math.min(1, -Math.tan(latRad) * Math.tan(declRad)),
  );
  const halfDayMin = (Math.acos(cosH0) * RAD2DEG / 15) * 60;
  const solarNoonMin = 12 * 60 - lonOffsetMin;
  const sunriseMin = Math.round(solarNoonMin - halfDayMin);
  const sunsetMin = Math.round(solarNoonMin + halfDayMin);

  // 轉成 Three.js 座標：+Z=南, -Z=北, +X=東, -X=西, +Y=上
  const dist = 48;
  const azRad = azDeg * DEG2RAD;
  const clampedAltRad = Math.max(altitudeDeg, 4) * DEG2RAD;
  const x = dist * Math.cos(clampedAltRad) * Math.sin(azRad);
  const y = dist * Math.sin(clampedAltRad);
  const z = -dist * Math.cos(clampedAltRad) * Math.cos(azRad);

  const isNight = altitudeDeg < -1.5;

  // 光源強度與天空色溫平滑過渡
  let lightIntensity = 0.25;
  let ambientIntensity = 0.36;
  let lightColor = "#b8d0ff";
  let skyTopColor = "#132238";
  let skyHorizonColor = "#243b55";

  if (!isNight) {
    const t = Math.max(0, Math.min(1, altitudeDeg / 55));
    if (altitudeDeg < 14) {
      // 清晨 / 黃昏暖金
      lightIntensity = 0.9 + (altitudeDeg / 14) * 1.1;
      ambientIntensity = 0.52 + (altitudeDeg / 14) * 0.2;
      lightColor = "#ffcf96";
      skyTopColor = "#9db8d4";
      skyHorizonColor = "#f4dfc8";
    } else {
      // 白天明亮精品建築灰白藍天
      lightIntensity = 2.0 + t * 0.65;
      ambientIntensity = 0.72 + t * 0.18;
      lightColor = "#fffaf0";
      skyTopColor = "#c8ddf0";
      skyHorizonColor = "#edf2f7";
    }
  }

  return {
    minutes,
    timeText: formatMinutes(minutes),
    sunriseText: formatMinutes(sunriseMin),
    sunsetText: formatMinutes(sunsetMin),
    sunriseMin,
    sunsetMin,
    azimuthDeg: Math.round(azDeg),
    altitudeDeg: Number(altitudeDeg.toFixed(1)),
    directionLabel: directionFromAzimuth(azDeg, altitudeDeg),
    position: [x, y, z],
    lightIntensity,
    ambientIntensity,
    lightColor,
    skyTopColor,
    skyHorizonColor,
    isNight,
  };
}
