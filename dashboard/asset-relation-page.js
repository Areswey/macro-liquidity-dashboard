import { getJson } from "./api.js";
import { bindAssetRelationChart, buildDualAxisChart } from "./chart.js";
import { card, escapeHtml, todayIso } from "./utils.js";

export async function renderAssetRelation(context) {
  const { pageBody, search, state } = context;
  const asset = search.get("asset") || "BTC";
  const indicator = search.get("indicator") || (state.indicators[0] && state.indicators[0].series_id) || "";
  const period = search.get("period") || "d";
  const end = todayIso();
  const payload = await getJson(`/api/asset-relation?asset=${encodeURIComponent(asset)}&indicator=${encodeURIComponent(indicator)}&period=${encodeURIComponent(period)}&end=${encodeURIComponent(end)}`);
  const data = payload.data;
  const points = data.points || [];
  state.assetRelation = { data, startIndex: 0, endIndex: Math.max(points.length - 1, 0) };

  pageBody.innerHTML = `
    <section class="panel wide">
      <div class="selector-block">
        <div>
          <div class="panel-title">选择资产</div>
          <div class="chip-row">
            ${(data.available_assets || [])
              .map((item) => `<a class="chip ${item.asset_id === data.asset.asset_id ? "active" : ""}" href="${relationUrl(item.asset_id, data.indicator.series_id, data.period)}">${escapeHtml(item.name)}</a>`)
              .join("")}
          </div>
        </div>
        <div>
          <div class="panel-title">基础周期</div>
          <div class="chip-row">
            ${(data.available_periods || [])
              .map((item) => `<a class="chip ${item.id === data.period ? "active" : ""}" href="${relationUrl(data.asset.asset_id, data.indicator.series_id, item.id)}">${escapeHtml(item.name)}</a>`)
              .join("")}
          </div>
        </div>
      </div>
    </section>
    <section class="panel wide">
      <div class="panel-title">选择资金指标</div>
      <div class="chip-row">
        ${(data.available_indicators || [])
          .map((item) => `<a class="chip ${item.series_id === data.indicator.series_id ? "active" : ""}" href="${relationUrl(data.asset.asset_id, item.series_id, data.period)}">${escapeHtml(item.name)}</a>`)
          .join("")}
      </div>
    </section>
    <section class="panel wide" id="assetRelationChartPanel"></section>
    <section class="panel wide" id="assetRelationEventsPanel"></section>
  `;
  renderAssetRelationWindow(context);
}

function relationUrl(asset, indicator, period) {
  return `/asset-relation?asset=${encodeURIComponent(asset)}&indicator=${encodeURIComponent(indicator)}&period=${encodeURIComponent(period)}`;
}

function renderAssetRelationWindow(context) {
  const { state } = context;
  const relation = state.assetRelation;
  if (!relation) return;
  const visibleData = visibleAssetRelationData(relation.data, relation.startIndex, relation.endIndex);
  const chartPanel = document.getElementById("assetRelationChartPanel");
  const eventsPanel = document.getElementById("assetRelationEventsPanel");
  if (!chartPanel || !eventsPanel) return;
  renderAssetRelationSummary(context, visibleData);
  if (!document.getElementById("assetRelationChartCanvas")) {
    chartPanel.innerHTML = `
      <div class="panel-title">资产价格与资金指标对比</div>
      <div id="assetRelationChartCanvas"></div>
      <div id="assetRelationRangeCanvas">${buildRangeSelector(relation.data, relation.startIndex, relation.endIndex)}</div>
    `;
  }
  document.getElementById("assetRelationChartCanvas").innerHTML = buildDualAxisChart(visibleData);
  syncRangeSelector(relation.data, relation.startIndex, relation.endIndex);
  eventsPanel.innerHTML = `
    <div class="panel-title">关键时间点指标</div>
    ${renderEventMarkers(visibleData.event_markers || [])}
  `;
  bindAssetRelationChart(visibleData);
  bindAssetRelationRange(context);
}

function renderAssetRelationSummary({ state, summaryCards }, visibleData) {
  const fullData = state.assetRelation.data;
  const points = fullData.points || [];
  const visiblePoints = visibleData.points || [];
  const visibleStart = visiblePoints[0] ? visiblePoints[0].date : fullData.start || "";
  const visibleEnd = visiblePoints[visiblePoints.length - 1] ? visiblePoints[visiblePoints.length - 1].date : fullData.end || "";
  const relationStatus = fullData.source_error ? `${fullData.status} · ${fullData.source_error}` : fullData.status;
  summaryCards.innerHTML = [
    card("资产", fullData.asset.name, fullData.asset.source_name),
    card("资金指标", fullData.indicator.name, `右轴单位：${fullData.indicator.unit}`),
    card("时间周期", fullData.period_label, "横坐标基础周期"),
    card("展示点数", `${visiblePoints.length}/${points.length}`, `${relationStatus} · ${visibleStart} 至 ${visibleEnd}`),
  ].join("");
}

function renderEventMarkers(events) {
  if (!events.length) return `<div class="empty">当前时间范围内暂无关键时间点。</div>`;
  const rows = events
    .map(
      (item) => `
        <tr>
          <td>${escapeHtml(item.event_date)}</td>
          <td><span class="event-pill ${escapeHtml(item.kind)}">${escapeHtml(item.short_label)}</span></td>
          <td>${escapeHtml(item.label)}</td>
          <td>${escapeHtml(item.date)}</td>
        </tr>
      `
    )
    .join("");
  return `
    <div class="table-wrap">
      <table class="table">
        <thead><tr><th>事件日期</th><th>类型</th><th>事件</th><th>图表落点</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;
}

function buildRangeSelector(fullData, startIndex, endIndex) {
  const points = fullData.points || [];
  if (points.length < 2) return "";
  const max = points.length - 1;
  const startPct = (startIndex / max) * 100;
  const endPct = (endIndex / max) * 100;
  return `
    <div class="range-selector">
      <div class="range-head">
        <strong>选择时间范围</strong>
        <span id="assetRangeText">${escapeHtml(points[startIndex].date)} 至 ${escapeHtml(points[endIndex].date)} · ${endIndex - startIndex + 1} 个点</span>
      </div>
      <div class="range-track-wrap">
        <div id="assetRangeFill" class="range-fill" style="left:${startPct}%;width:${Math.max(endPct - startPct, 0)}%;"></div>
        <input id="assetRangeStart" class="range-input" type="range" min="0" max="${max}" value="${startIndex}" aria-label="选择起始时间">
        <input id="assetRangeEnd" class="range-input" type="range" min="0" max="${max}" value="${endIndex}" aria-label="选择结束时间">
      </div>
      <div class="range-labels">
        <span>${escapeHtml(points[0].date)}</span>
        <span>${escapeHtml(points[max].date)}</span>
      </div>
    </div>
  `;
}

function syncRangeSelector(fullData, startIndex, endIndex) {
  const points = fullData.points || [];
  if (points.length < 2) return;
  const max = points.length - 1;
  const startPct = (startIndex / max) * 100;
  const endPct = (endIndex / max) * 100;
  const text = document.getElementById("assetRangeText");
  const fill = document.getElementById("assetRangeFill");
  const startInput = document.getElementById("assetRangeStart");
  const endInput = document.getElementById("assetRangeEnd");
  if (text) text.textContent = `${points[startIndex].date} 至 ${points[endIndex].date} · ${endIndex - startIndex + 1} 个点`;
  if (fill) {
    fill.style.left = `${startPct}%`;
    fill.style.width = `${Math.max(endPct - startPct, 0)}%`;
  }
  if (startInput) startInput.value = String(startIndex);
  if (endInput) endInput.value = String(endIndex);
}

function visibleAssetRelationData(data, startIndex, endIndex) {
  const points = data.points || [];
  const visiblePoints = points.slice(startIndex, endIndex + 1).map((item) => ({ ...item }));
  const firstPrice = Number(visiblePoints[0] && visiblePoints[0].asset_price);
  if (firstPrice > 0) {
    visiblePoints.forEach((item) => {
      item.asset_return_pct = Number(((Number(item.asset_price) / firstPrice - 1) * 100).toFixed(4));
    });
  }
  return {
    ...data,
    points: visiblePoints,
    event_markers: (data.event_markers || [])
      .filter((item) => Number(item.point_index) >= startIndex && Number(item.point_index) <= endIndex)
      .map((item) => ({ ...item, point_index: Number(item.point_index) - startIndex })),
    status: visiblePoints.length >= 2 ? data.status : "数据不足，暂不展示",
  };
}

function bindAssetRelationRange(context) {
  const relation = context.state.assetRelation;
  const startInput = document.getElementById("assetRangeStart");
  const endInput = document.getElementById("assetRangeEnd");
  if (!relation || !startInput || !endInput) return;
  if (startInput.dataset.bound === "1" && endInput.dataset.bound === "1") return;
  startInput.dataset.bound = "1";
  endInput.dataset.bound = "1";
  const max = Math.max((relation.data.points || []).length - 1, 0);
  const clamp = (value, min, maxValue) => Math.max(min, Math.min(maxValue, value));
  const applyRange = (changed) => {
    let startIndex = clamp(Number(startInput.value), 0, max);
    let endIndex = clamp(Number(endInput.value), 0, max);
    if (endIndex - startIndex < 1) {
      if (changed === "start") {
        startIndex = Math.max(0, endIndex - 1);
      } else {
        endIndex = Math.min(max, startIndex + 1);
      }
    }
    relation.startIndex = startIndex;
    relation.endIndex = endIndex;
    renderAssetRelationWindow(context);
  };
  startInput.addEventListener("input", () => applyRange("start"));
  endInput.addEventListener("input", () => applyRange("end"));
}
