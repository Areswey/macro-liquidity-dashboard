import { escapeHtml, fmt, fmtChange, paddedRange } from "./utils.js";

const COLORS = ["#b24a2a", "#246b4f", "#3757b4", "#bc8d2f", "#117c88"];
const DUAL_CHART = Object.freeze({
  width: 960,
  height: 340,
  pad: { left: 70, right: 86, top: 38, bottom: 44 },
});

export function buildDualAxisChart(data) {
  const points = data.points || [];
  if (points.length < 2) {
    return `<div class="empty">${escapeHtml(data.status || "数据不足，暂不展示")}</div>`;
  }
  const { width, height, pad } = DUAL_CHART;
  const leftValues = points.map((item) => Number(item.asset_return_pct));
  const rightValues = points.map((item) => Number(item.indicator_value));
  const leftRange = paddedRange(leftValues);
  const rightRange = paddedRange(rightValues);
  const x = (index) => pad.left + (index / Math.max(points.length - 1, 1)) * (width - pad.left - pad.right);
  const yLeft = (value) => height - pad.bottom - ((value - leftRange.min) / Math.max(leftRange.max - leftRange.min, 1)) * (height - pad.top - pad.bottom);
  const yRight = (value) => height - pad.bottom - ((value - rightRange.min) / Math.max(rightRange.max - rightRange.min, 1)) * (height - pad.top - pad.bottom);
  const assetPath = points.map((item, index) => `${index === 0 ? "M" : "L"} ${x(index)} ${yLeft(Number(item.asset_return_pct))}`).join(" ");
  const indicatorPath = points.map((item, index) => `${index === 0 ? "M" : "L"} ${x(index)} ${yRight(Number(item.indicator_value))}`).join(" ");
  const grid = Array.from({ length: 5 })
    .map((_, index) => {
      const gy = pad.top + ((height - pad.top - pad.bottom) * index) / 4;
      return `<line x1="${pad.left}" y1="${gy}" x2="${width - pad.right}" y2="${gy}" class="grid-line"></line>`;
    })
    .join("");
  const eventMarkers = (data.event_markers || [])
    .map((item, index) => {
      const markerX = x(Number(item.point_index));
      const labelY = pad.top + 14 + (index % 3) * 16;
      return `
        <g class="event-marker ${escapeHtml(item.kind)}">
          <line x1="${markerX}" y1="${pad.top}" x2="${markerX}" y2="${height - pad.bottom}" class="event-line"></line>
          <text x="${markerX + 4}" y="${labelY}" class="event-label">${escapeHtml(item.short_label)}</text>
          <title>${escapeHtml(item.event_date)} ${escapeHtml(item.label)}</title>
        </g>
      `;
    })
    .join("");
  const eventLegend = eventMarkers
    ? `
        <span><i class="legend-dot fed-hike"></i>加息</span>
        <span><i class="legend-dot fed-cut"></i>降息</span>
        <span><i class="legend-dot political"></i>政治周期</span>
      `
    : "";
  const rightAxis = `
      <line x1="${width - pad.right}" y1="${pad.top}" x2="${width - pad.right}" y2="${height - pad.bottom}" class="axis"></line>
      <text x="${width - pad.right}" y="22" class="axis-label" text-anchor="end">右轴：${escapeHtml(data.indicator.unit)}</text>
      <text x="${width - pad.right + 8}" y="${yRight(rightRange.max)}" class="axis-label">${fmt(rightRange.max)}</text>
      <text x="${width - pad.right + 8}" y="${yRight(rightRange.min)}" class="axis-label">${fmt(rightRange.min)}</text>
    `;
  return `
    <div class="chart-shell asset-relation-chart">
      <div class="dual-legend">
        <span><i class="legend-dot asset"></i>${escapeHtml(data.asset.name)}涨跌幅（左轴，%）</span>
        <span><i class="legend-dot indicator"></i>${escapeHtml(data.indicator.name)}（右轴，${escapeHtml(data.indicator.unit)}）</span>
        ${eventLegend}
      </div>
      <div class="chart-tooltip hidden" id="assetRelationTooltip"></div>
      <svg class="svg-chart" viewBox="0 0 ${width} ${height}">
      ${grid}
      ${eventMarkers}
      <line x1="${pad.left}" y1="${height - pad.bottom}" x2="${width - pad.right}" y2="${height - pad.bottom}" class="axis"></line>
      <line x1="${pad.left}" y1="${pad.top}" x2="${pad.left}" y2="${height - pad.bottom}" class="axis"></line>
      <text x="${pad.left}" y="22" class="axis-label">左轴：资产涨跌幅 %</text>
      ${rightAxis}
      <text x="${pad.left - 8}" y="${yLeft(leftRange.max)}" class="axis-label" text-anchor="end">${fmt(leftRange.max)}%</text>
      <text x="${pad.left - 8}" y="${yLeft(leftRange.min)}" class="axis-label" text-anchor="end">${fmt(leftRange.min)}%</text>
      <path d="${assetPath}" fill="none" stroke="${COLORS[0]}" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"></path>
      <path d="${indicatorPath}" fill="none" stroke="${COLORS[2]}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"></path>
      <g class="crosshair-layer hidden">
        <line class="crosshair-line crosshair-v" x1="0" y1="${pad.top}" x2="0" y2="${height - pad.bottom}"></line>
        <line class="crosshair-line crosshair-h" x1="${pad.left}" y1="0" x2="${width - pad.right}" y2="0"></line>
        <circle class="crosshair-dot asset-point" r="4.5"></circle>
        <circle class="crosshair-dot indicator-point" r="4.5"></circle>
      </g>
      <rect class="chart-hit-area" x="${pad.left}" y="${pad.top}" width="${width - pad.left - pad.right}" height="${height - pad.top - pad.bottom}"></rect>
      <text x="${pad.left}" y="${height - 12}" class="axis-label">${escapeHtml(points[0].date)}</text>
      <text x="${width - pad.right}" y="${height - 12}" class="axis-label" text-anchor="end">${escapeHtml(points[points.length - 1].date)}</text>
      </svg>
    </div>
  `;
}

export function bindAssetRelationChart(data) {
  const points = data.points || [];
  if (points.length < 2) return;
  const shell = document.querySelector(".asset-relation-chart");
  if (!shell) return;
  const svg = shell.querySelector("svg");
  const tooltip = shell.querySelector(".chart-tooltip");
  const layer = shell.querySelector(".crosshair-layer");
  if (!svg || !tooltip || !layer) return;

  const { width, height, pad } = DUAL_CHART;
  const leftRange = paddedRange(points.map((item) => Number(item.asset_return_pct)));
  const rightRange = paddedRange(points.map((item) => Number(item.indicator_value)));
  const x = (index) => pad.left + (index / Math.max(points.length - 1, 1)) * (width - pad.left - pad.right);
  const yLeft = (value) => height - pad.bottom - ((value - leftRange.min) / Math.max(leftRange.max - leftRange.min, 1)) * (height - pad.top - pad.bottom);
  const yRight = (value) => height - pad.bottom - ((value - rightRange.min) / Math.max(rightRange.max - rightRange.min, 1)) * (height - pad.top - pad.bottom);
  const eventByIndex = new Map();
  (data.event_markers || []).forEach((event) => {
    const key = Number(event.point_index);
    eventByIndex.set(key, [...(eventByIndex.get(key) || []), event]);
  });

  const cursorPoint = svg.createSVGPoint();
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const nearestIndex = (cursorX) => {
    const ratio = (cursorX - pad.left) / Math.max(width - pad.left - pad.right, 1);
    return clamp(Math.round(ratio * (points.length - 1)), 0, points.length - 1);
  };
  const setLine = (selector, attrs) => {
    const item = layer.querySelector(selector);
    Object.entries(attrs).forEach(([key, value]) => item.setAttribute(key, String(value)));
  };

  function toSvgPoint(event) {
    cursorPoint.x = event.clientX;
    cursorPoint.y = event.clientY;
    return cursorPoint.matrixTransform(svg.getScreenCTM().inverse());
  }

  function hideCrosshair() {
    layer.classList.add("hidden");
    tooltip.classList.add("hidden");
  }

  svg.addEventListener("mousemove", (event) => {
    const svgPoint = toSvgPoint(event);
    const cursorX = clamp(svgPoint.x, pad.left, width - pad.right);
    const cursorY = clamp(svgPoint.y, pad.top, height - pad.bottom);
    const index = nearestIndex(cursorX);
    const point = points[index];
    const pointX = x(index);
    const assetY = yLeft(Number(point.asset_return_pct));
    const indicatorY = yRight(Number(point.indicator_value));
    const events = eventByIndex.get(index) || [];
    layer.classList.remove("hidden");
    tooltip.classList.remove("hidden");
    setLine(".crosshair-v", { x1: cursorX, x2: cursorX });
    setLine(".crosshair-h", { y1: cursorY, y2: cursorY });
    layer.querySelector(".asset-point").setAttribute("cx", String(pointX));
    layer.querySelector(".asset-point").setAttribute("cy", String(assetY));
    layer.querySelector(".indicator-point").setAttribute("cx", String(pointX));
    layer.querySelector(".indicator-point").setAttribute("cy", String(indicatorY));
    tooltip.innerHTML = `
      <strong>${escapeHtml(point.date)}</strong>
      <span>${escapeHtml(data.asset.name)}价格：${fmt(point.asset_price)}</span>
      <span>${escapeHtml(data.asset.name)}涨跌幅：${fmtChange(point.asset_return_pct)}%</span>
      <span>${escapeHtml(data.indicator.name)}：${fmt(point.indicator_value)} ${escapeHtml(data.indicator.unit)}</span>
      ${point.indicator_label ? `<span>时间点：${escapeHtml(point.indicator_label)}</span>` : ""}
      <span>指标日期：${escapeHtml(point.indicator_date || point.date)}</span>
      ${!point.indicator_label && events.length ? `<span>时间点：${events.map((item) => escapeHtml(item.short_label)).join("、")}</span>` : ""}
    `;
    const shellBox = shell.getBoundingClientRect();
    const left = clamp(event.clientX - shellBox.left + 14, 8, shellBox.width - 230);
    const top = clamp(event.clientY - shellBox.top + 14, 8, shellBox.height - 130);
    tooltip.style.left = `${left}px`;
    tooltip.style.top = `${top}px`;
  });
  svg.addEventListener("mouseleave", hideCrosshair);
}
