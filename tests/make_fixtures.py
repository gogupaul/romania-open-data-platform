"""Refresh tests/fixtures from the live APIs, trimmed to recent years. Run by hand, not by pytest."""

import json
from pathlib import Path

from roplatform import sources
from roplatform.config import METRICS

FIXTURES = Path(__file__).parent / "fixtures"

if __name__ == "__main__":
    session = sources.http_session()
    for metric in METRICS:
        url, params = sources.request_for(metric)
        since = {"sinceTimePeriod": "2023"} if metric.source == "eurostat" else {"date": "2023:2100"}
        params = [(k, since.get(k, v)) for k, v in params]
        doc = session.get(url, params=params, timeout=60).json()
        if metric.source == "eurostat":
            doc = {
                "id": doc["id"], "size": doc["size"], "value": doc["value"], "status": doc.get("status", {}),
                "dimension": {d: {"category": {"index": doc["dimension"][d]["category"]["index"]}}
                              for d in doc["id"]},
            }
        (FIXTURES / f"{metric.id}.json").write_text(json.dumps(doc, separators=(",", ":")) + "\n")
