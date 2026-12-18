import { getJson } from "./api.js";
import { renderAssetRelation } from "./asset-relation-page.js";
import { renderDashboard } from "./dashboard-page.js";

const PAGE_META = {
  "funding-dashboard": { title: "资金总览", desc: "只看市场有没有钱，钱是进来还是出去。" },
  "asset-relation": { title: "资产关系表", desc: "用 BTC、美股指数和 4 个指标做同时间轴对比。" },
};

const rawPageKey = (window.location.pathname === "/" ? "funding-dashboard" : window.location.pathname.replace(/^\//, "")) || "funding-dashboard";
const pageKey = PAGE_META[rawPageKey] ? rawPageKey : "funding-dashboard";
const context = {
  search: new URLSearchParams(window.location.search),
  state: { indicators: [], assetRelation: null },
  navTabs: document.getElementById("navTabs"),
  statusText: document.getElementById("statusText"),
  pageTitle: document.getElementById("pageTitle"),
  pageDesc: document.getElementById("pageDesc"),
  summaryCards: document.getElementById("summaryCards"),
  pageBody: document.getElementById("pageBody"),
};

function renderNav() {
  context.navTabs.innerHTML = Object.entries(PAGE_META)
    .map(([key, meta]) => `<a class="nav-link ${key === pageKey ? "active" : ""}" href="/${key}">${meta.title}</a>`)
    .join("");
}

async function loadBase() {
  renderNav();
  const [status, catalog] = await Promise.all([getJson("/api/status"), getJson("/api/catalog")]);
  context.statusText.textContent = status.last_update_summary || `已接入 ${status.catalog_size} 个资金指标`;
  context.state.indicators = catalog.indicators || [];
  const meta = PAGE_META[pageKey] || PAGE_META["funding-dashboard"];
  context.pageTitle.textContent = meta.title;
  context.pageDesc.textContent = meta.desc;
}

async function renderPage() {
  await loadBase();
  if (pageKey === "asset-relation") {
    await renderAssetRelation(context);
    return;
  }
  await renderDashboard(context);
}

renderPage().catch((error) => {
  context.statusText.textContent = error.message;
});
