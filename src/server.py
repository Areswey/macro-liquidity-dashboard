from __future__ import annotations

import json
import mimetypes
import os
import threading
import traceback
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .analytics import build_dashboard_payload, refresh_analytics
from .asset_catalog import ASSET_RELATION_ASSETS, asset_relation_start_date
from .asset_relation import build_asset_relation_payload
from .config import load_config
from .db import connect, fetch_meta, get_asset_relation_date_bounds, get_latest_dates, init_db
from .fetch import refresh_asset_relation_asset, update_all
from .scheduler import start_beijing_daily_scheduler


PAGE_ROUTES = {
    "/": "funding-dashboard",
    "/funding-dashboard": "funding-dashboard",
    "/asset-relation": "asset-relation",
}


def _json_bytes(obj: object) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _today_str() -> str:
    return datetime.now(timezone.utc).date().isoformat()


class Handler(BaseHTTPRequestHandler):
    server_version = "FundingDashboard/1.0"

    def do_GET(self) -> None:
        try:
            parsed = urlparse(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)
            if path in PAGE_ROUTES:
                return self._serve_file(self.server.base_dir / "dashboard" / "index.html")
            if path.startswith("/static/"):
                return self._serve_file(self.server.base_dir / "dashboard" / path[len("/static/") :])
            if path == "/api/status":
                return self._handle_status()
            if path == "/api/catalog":
                return self._handle_catalog()
            if path == "/api/dashboard":
                return self._handle_dashboard()
            if path == "/api/asset-relation":
                return self._handle_asset_relation(query)
            self.send_response(404)
            self.end_headers()
        except Exception:
            self.send_response(500)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(_json_bytes({"ok": False, "error": traceback.format_exc()}))

    def log_message(self, fmt: str, *args) -> None:
        message = "%s - - [%s] %s\n" % (self.client_address[0], self.log_date_time_string(), fmt % args)
        self.server.log_file.write(message)
        self.server.log_file.flush()

    def _serve_file(self, file_path: Path) -> None:
        if not file_path.exists() or not file_path.is_file():
            self.send_response(404)
            self.end_headers()
            return
        content_type, _ = mimetypes.guess_type(str(file_path))
        if not content_type:
            content_type = "application/octet-stream"
        data = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8" if content_type.startswith("text/") else content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _handle_status(self) -> None:
        cfg = self.server.cfg
        with connect(cfg.db_path) as conn:
            meta = fetch_meta(conn)
        active_ids = [item.series_id for item in cfg.indicator_catalog]
        self._send_json(
            {
                "ok": True,
                "catalog_size": len(cfg.indicator_catalog),
                "updated_at_by_series": {series_id: meta.get(series_id, {}).get("updated_at", "") for series_id in active_ids},
                "updating": bool(self.server.update_state.get("updating")),
                "last_update_summary": self.server.update_state.get("last_update_summary", ""),
                "server_time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "next_update_beijing": cfg.update_time_beijing,
            }
        )

    def _handle_catalog(self) -> None:
        cfg = self.server.cfg
        with connect(cfg.db_path) as conn:
            meta = fetch_meta(conn)
            latest_rows = get_latest_dates(conn, [item.series_id for item in cfg.indicator_catalog])
        latest_by_id = {row.series_id: row.latest_date for row in latest_rows}
        self._send_json(
            {
                "ok": True,
                "indicators": [
                    {
                        "series_id": item.series_id,
                        "name": item.name_zh,
                        "frequency": item.frequency,
                        "latest_date": latest_by_id.get(item.series_id) or "",
                        "updated_at": meta.get(item.series_id, {}).get("updated_at", ""),
                    }
                    for item in cfg.indicator_catalog
                ],
                "assets": [
                    {
                        "asset_id": item.asset_id,
                        "name": item.name,
                        "category": item.category,
                        "source_name": item.source_name,
                    }
                    for item in ASSET_RELATION_ASSETS
                ],
                "pages": ["funding-dashboard", "asset-relation"],
            }
        )

    def _handle_dashboard(self) -> None:
        self._send_json({"ok": True, "page": "funding-dashboard", "data": build_dashboard_payload(self.server.cfg)})

    def _handle_asset_relation(self, query: dict) -> None:
        asset_id = (query.get("asset") or ["BTC"])[0].strip()
        asset_ids = {item.asset_id for item in ASSET_RELATION_ASSETS}
        if asset_id not in asset_ids:
            asset_id = "BTC"
        indicator_id = (query.get("indicator") or [""])[0].strip()
        if not indicator_id and self.server.cfg.indicator_catalog:
            indicator_id = self.server.cfg.indicator_catalog[0].series_id
        period = (query.get("period") or ["d"])[0].strip()
        start = max((query.get("start") or [asset_relation_start_date(asset_id)])[0], asset_relation_start_date(asset_id))
        end = (query.get("end") or [_today_str()])[0]
        source_error = self._refresh_asset_relation_if_needed(asset_id, start, end)
        payload = build_asset_relation_payload(self.server.cfg, asset_id, indicator_id, period, start, end)
        if source_error:
            payload["source_error"] = source_error
            if not payload.get("points"):
                payload["status"] = f"数据不足，暂不展示（{source_error}）"
        self._send_json({"ok": True, "page": "asset-relation", "data": payload})

    def _refresh_asset_relation_if_needed(self, asset_id: str, start: str, end: str) -> str:
        asset_ids = {item.asset_id for item in ASSET_RELATION_ASSETS}
        if asset_id not in asset_ids:
            asset_id = "BTC"
        now_ts = datetime.now(timezone.utc).timestamp()
        last_ts = float(self.server.asset_refresh_last.get(asset_id, 0) or 0)
        with connect(self.server.cfg.db_path) as conn:
            first_date, latest_date = get_asset_relation_date_bounds(conn, asset_id)
        if _asset_cache_covers_range(first_date, latest_date, start, end):
            return ""
        if latest_date and (now_ts - last_ts) < 300:
            return ""
        try:
            refresh_asset_relation_asset(self.server.cfg, asset_id, start, end, timeout_s=8)
            self.server.asset_refresh_last[asset_id] = now_ts
        except Exception as exc:
            return _short_error(exc)
        return ""

    def _send_json(self, payload: dict) -> None:
        data = _json_bytes(payload)
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

def _short_error(exc: Exception) -> str:
    text = str(exc).strip().replace("\n", " ")
    if len(text) > 120:
        text = text[:117] + "..."
    return "资产数据获取失败：" + (text or exc.__class__.__name__)


def _asset_cache_covers_range(first_date: str | None, latest_date: str | None, start: str, end: str) -> bool:
    if not first_date or not latest_date:
        return False
    if first_date > start or latest_date < start:
        return False
    lag_days = (datetime.fromisoformat(end) - datetime.fromisoformat(latest_date)).days
    return lag_days <= 7


class AppServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, cfg, base_dir: Path, server_address):
        super().__init__(server_address, Handler)
        self.cfg = cfg
        self.base_dir = base_dir
        self.log_file = open(cfg.logs_dir / "access.log", "a", encoding="utf-8")
        self.update_state = {"updating": False, "last_update_summary": ""}
        self.asset_refresh_last = {}
        self._update_lock = threading.Lock()

    def trigger_update(self, reason: str) -> None:
        def run() -> None:
            with self._update_lock:
                self.update_state["updating"] = True
                self.update_state["last_update_summary"] = f"{reason}：更新中"
                try:
                    results = update_all(self.cfg)
                    ok_count = sum(1 for item in results if item.ok)
                    if ok_count == len(results):
                        self.update_state["last_update_summary"] = f"{reason}：自动更新完成 {ok_count}/{len(results)}"
                    elif ok_count:
                        self.update_state["last_update_summary"] = f"{reason}：部分更新 {ok_count}/{len(results)}，已使用本地数据"
                    else:
                        self.update_state["last_update_summary"] = f"{reason}：自动更新未完成，已使用本地数据"
                except Exception:
                    self.update_state["last_update_summary"] = f"{reason}：失败"
                finally:
                    self.update_state["updating"] = False

        threading.Thread(target=run, name=f"update-{reason}", daemon=True).start()


def main() -> None:
    base_dir = Path(__file__).resolve().parent.parent
    cfg = load_config(base_dir)
    cfg.logs_dir.mkdir(parents=True, exist_ok=True)
    init_db(cfg.db_path)
    refresh_analytics(cfg)

    host = os.environ.get("HOST", "127.0.0.1")
    httpd = AppServer(cfg, base_dir, (host, int(cfg.port)))
    httpd.trigger_update("启动")
    start_beijing_daily_scheduler(lambda: httpd.trigger_update("定时"), cfg.update_time_beijing)

    print(f"本地服务已启动：http://{host}:{cfg.port}/funding-dashboard")
    httpd.serve_forever()


if __name__ == "__main__":
    main()
