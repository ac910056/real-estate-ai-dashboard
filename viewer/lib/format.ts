/** 千分位，不使用 toLocaleString 以避免伺服器／瀏覽器輸出不一致 */
export function fmtNumber(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const fixed = value.toFixed(digits);
  const [integer, decimal] = fixed.split(".");
  const withSeparator = integer.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return decimal ? `${withSeparator}.${decimal}` : withSeparator;
}

export function fmtPing(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `${fmtNumber(value, 2)} 坪`;
}

export function fmtWan(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined) return "—";
  return `${fmtNumber(value, digits)} 萬`;
}
