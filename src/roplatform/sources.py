"""Extract from the two public APIs and parse their payloads into flat records."""

import json

import requests
from requests.adapters import HTTPAdapter, Retry

from .config import GEOS, Metric

EUROSTAT_URL = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
WORLDBANK_URL = "https://api.worldbank.org/v2/country/ROU;EUU/indicator/"
WORLDBANK_GEOS = {"ROU": "RO", "EUU": "EU27_2020"}
SINCE_YEAR = 2005


def request_for(metric: Metric) -> tuple[str, list[tuple[str, str]]]:
    if metric.source == "eurostat":
        params = [("format", "JSON"), ("lang", "EN"), ("sinceTimePeriod", str(SINCE_YEAR))]
        params += [("geo", g) for g in GEOS] + list(metric.params.items())
        return EUROSTAT_URL + metric.code, params
    return WORLDBANK_URL + metric.code, [
        ("format", "json"),
        ("per_page", "1000"),
        ("date", f"{SINCE_YEAR}:2100"),
    ]


def http_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(total=4, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def fetch(metric: Metric, session: requests.Session) -> tuple[str, str]:
    """Return (final URL, response body) untouched, so the raw layer can be replayed."""
    url, params = request_for(metric)
    response = session.get(url, params=params, timeout=60)
    response.raise_for_status()
    return response.url, response.text


def parse_eurostat(payload: str) -> list[dict]:
    """Decode JSON-stat: values are keyed by a row-major index over all dimensions."""
    doc = json.loads(payload)
    ids, sizes = doc["id"], doc["size"]
    codes = [
        {pos: code for code, pos in doc["dimension"][d]["category"]["index"].items()} for d in ids
    ]
    flags = doc.get("status", {})
    records = []
    for key, value in doc["value"].items():
        remainder, row = int(key), {}
        for dim, size, lookup in reversed(list(zip(ids, sizes, codes, strict=True))):
            remainder, position = divmod(remainder, size)
            row[dim] = lookup[position]
        if value is not None:
            records.append({"geo": row["geo"], "period": row["time"], "value": float(value),
                            "flag": flags.get(key, "")})
    return records


def parse_worldbank(payload: str) -> list[dict]:
    doc = json.loads(payload)
    # Errors come back as HTTP 200 with a single "message" object.
    if len(doc) < 2 or doc[1] is None:
        raise ValueError(f"World Bank API returned no data: {payload[:200]}")
    meta, rows = doc
    if meta["pages"] > 1:
        raise ValueError("World Bank response is paginated; raise per_page")
    return [
        {"geo": WORLDBANK_GEOS[r["countryiso3code"]], "period": r["date"], "value": float(r["value"]),
         "flag": ""}
        for r in rows
        if r["value"] is not None
    ]


PARSERS = {"eurostat": parse_eurostat, "worldbank": parse_worldbank}
