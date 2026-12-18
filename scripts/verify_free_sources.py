from __future__ import annotations

import urllib.parse
import urllib.request


FRED_SERIES = [
    ("BAMLH0A0HYM2", "高收益债利差"),
    ("VIXCLS", "美股 VIX"),
]


def check_fred_csv(series_id: str) -> tuple[int, str]:
    params = {"id": series_id, "cosd": "2026-01-01"}
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": "macro-funding-dashboard/1.0"})
    with urllib.request.urlopen(request, timeout=25) as response:
        text = response.read(160).decode("utf-8", errors="ignore").replace("\n", " ")
        return response.status, text


def main() -> None:
    for series_id, name in FRED_SERIES:
        status, snippet = check_fred_csv(series_id)
        print(f"{series_id}\t{name}\t{status}\t{snippet}")


if __name__ == "__main__":
    main()
