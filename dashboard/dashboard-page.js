import { getJson } from "./api.js";
import { card, escapeHtml, fmt, fmtChange } from "./utils.js";

export async function renderDashboard({ summaryCards, pageBody }) {
  const payload = await getJson("/api/dashboard");
  const data = payload.data;
  summaryCards.innerHTML = [
    card("当前资金状态", data.state || "待更新", "5 档判断"),
    card("资金状态指数", data.score === null ? "数据不足" : fmt(data.score), `${data.valid_count}/${data.required_count} 个有效指标`),
    card("最近 1 个月", fmtChange(data.change_1m), "指数变化"),
    card("最近 3 个月", fmtChange(data.change_3m), "指数变化"),
  ].join("");

  pageBody.innerHTML = `
    <section class="panel wide">
      <div class="panel-title">先看这一句</div>
      <p class="summary">${escapeHtml(data.summary)}</p>
    </section>
    <section class="panel">
      <div class="panel-title">最支持放水的指标</div>
      ${renderRankList(data.top_easing || [])}
    </section>
    <section class="panel">
      <div class="panel-title">最需要警惕的抽水指标</div>
      ${renderRankList(data.top_tightening || [])}
    </section>
    <section class="panel wide">
      <div class="panel-title">保留指标</div>
      ${renderIndicatorTable(data.indicators || [])}
    </section>
  `;
}

function renderRankList(rows) {
  if (!rows.length) return `<div class="empty">暂无</div>`;
  return `
    <div class="rank-list">
      ${rows
        .map(
          (row, index) => `
            <div class="rank-row">
              <strong>${index + 1}. ${escapeHtml(row.name)}</strong>
              <span>${escapeHtml(row.status)} · ${fmt(row.score)}</span>
            </div>
          `
        )
        .join("")}
    </div>
  `;
}

function renderIndicatorTable(rows) {
  const body = rows
    .map(
      (row) => `
        <tr>
          <td>${escapeHtml(row.name)}</td>
          <td>${escapeHtml(row.frequency_label)}</td>
          <td>${fmt(row.latest_value)}</td>
          <td>${fmt(row.score)}</td>
          <td>${escapeHtml(row.status)}</td>
          <td>${fmtChange(row.change_1m)}</td>
          <td>${fmtChange(row.change_3m)}</td>
          <td>
            <span class="status-pill">${escapeHtml(row.data_status)}</span>
            <div class="table-note">真实变化 ${escapeHtml(row.real_change_date || "—")}</div>
            <div class="table-note">页面显示 ${escapeHtml(row.display_date || "—")}</div>
          </td>
        </tr>
      `
    )
    .join("");
  return `
    <div class="table-wrap">
      <table class="table">
        <thead><tr><th>指标</th><th>频率</th><th>当前值</th><th>分数</th><th>状态</th><th>1个月</th><th>3个月</th><th>数据状态</th></tr></thead>
        <tbody>${body}</tbody>
      </table>
    </div>
  `;
}
