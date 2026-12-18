from __future__ import annotations

import csv
import io
import subprocess
import urllib.parse
import urllib.request


def _fred_observations(remote_id: str, start: str, end: str, timeout_s: int = 30) -> list[tuple[str, float | None]]:
    params = {"id": remote_id, "cosd": start, "coed": end}
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?" + urllib.parse.urlencode(params)
    return _parse_fred_csv(_http_get_text(url, timeout_s=timeout_s), remote_id)


def _parse_fred_csv(text: str, remote_id: str) -> list[tuple[str, float | None]]:
    reader = csv.DictReader(io.StringIO(text))
    output: list[tuple[str, float | None]] = []
    for row in reader:
        point_date = str(row.get("observation_date", "")).strip()
        raw_value = str(row.get(remote_id, "")).strip()
        if not point_date:
            continue
        if raw_value in {"", ".", "NaN", "nan", "null", "None"}:
            output.append((point_date, None))
            continue
        try:
            output.append((point_date, float(raw_value)))
        except ValueError:
            output.append((point_date, None))
    return output


def _http_get_text(url: str, timeout_s: int = 30) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "macro-funding-dashboard/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            raw = response.read()
    except Exception as primary_error:
        try:
            raw = _http_get_text_with_curl(url, timeout_s)
        except Exception as fallback_error:
            raise RuntimeError(f"网络请求失败：{fallback_error}") from primary_error
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="ignore")
    return raw.decode("utf-8", errors="ignore")


def _http_get_text_with_curl(url: str, timeout_s: int) -> bytes:
    result = subprocess.run(
        ["curl", "-fsSL", "--max-time", str(int(timeout_s)), url],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if result.returncode != 0:
        error = result.stderr.decode("utf-8", errors="ignore").strip()
        raise RuntimeError(error or f"curl 退出码 {result.returncode}")
    return result.stdout
