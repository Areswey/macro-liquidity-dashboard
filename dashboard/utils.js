export function todayIso() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function fmt(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return Number(value).toFixed(digits);
}

export function fmtChange(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  const n = Number(value);
  return `${n >= 0 ? "+" : ""}${n.toFixed(2)}`;
}

export function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export function card(title, value, sub) {
  return `<article class="card"><div class="card-label">${title}</div><div class="card-value">${escapeHtml(value)}</div><div class="card-sub">${escapeHtml(sub || "")}</div></article>`;
}

export function paddedRange(values) {
  const min = Math.min(...values);
  const max = Math.max(...values);
  const pad = min === max ? Math.abs(min) * 0.1 + 1 : (max - min) * 0.1;
  return { min: min - pad, max: max + pad };
}
