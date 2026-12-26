import { formatMinutes, getTaiwanNowMinutes } from "./sun";
import type { WeatherCondition, WeatherInfo } from "./types";

function parseWmoCode(code: number, precipMm: number): {
  condition: WeatherCondition;
  label: string;
  rainIntensity: number;
} {
  if (precipMm >= 4 || [65, 82, 95, 96, 99].includes(code)) {
    return { condition: "storm", label: "大雨", rainIntensity: 1 };
  }
  if (precipMm > 0.1 || [51, 53, 55, 56, 57, 61, 63, 80, 81].includes(code)) {
    return { condition: "rain", label: "下雨中", rainIntensity: 0.6 };
  }
  if ([1, 2, 3, 45, 48].includes(code)) {
    return { condition: "cloudy", label: "多雲", rainIntensity: 0 };
  }
  return { condition: "clear", label: "晴朗", rainIntensity: 0 };
}

export async function fetchLiveWeather(lat: number, lon: number): Promise<WeatherInfo> {
  const localTimeText = formatMinutes(getTaiwanNowMinutes());
  try {
    const url = `https://api.open-meteo.com/v1/forecast?latitude=${lat.toFixed(
      4,
    )}&longitude=${lon.toFixed(
      4,
    )}&current=temperature_2m,precipitation,weather_code&timezone=Asia%2FTaipei`;
    const res = await fetch(url, { cache: "no-store" });
    if (!res.ok) throw new Error("weather_http_error");
    const json = (await res.json()) as {
      current?: {
        temperature_2m?: number;
        precipitation?: number;
        weather_code?: number;
      };
    };
    const temp = Math.round(Number(json.current?.temperature_2m ?? 22));
    const precip = Number(json.current?.precipitation ?? 0);
    const code = Number(json.current?.weather_code ?? 1);
    const parsed = parseWmoCode(code, precip);
    return {
      temperatureC: temp,
      condition: parsed.condition,
      label: parsed.label,
      rainIntensity: parsed.rainIntensity,
      localTimeText,
      isLive: true,
    };
  } catch {
    return {
      temperatureC: 21,
      condition: "cloudy",
      label: "多雲",
      rainIntensity: 0,
      localTimeText,
      isLive: false,
    };
  }
}
