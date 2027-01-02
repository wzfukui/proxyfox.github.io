#!/usr/bin/env python3
"""Read ProxyFox Search Console web search performance as JSON or CSV."""

import argparse
import csv
from datetime import date, datetime, timedelta
import json
import os
from pathlib import Path
import stat
import sys
from urllib.parse import quote
from zoneinfo import ZoneInfo

from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.service_account import Credentials
from requests import RequestException

KEY = Path.home() / ".config/proxyfox-gsc/service-account.json"
SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
SITES = "https://www.googleapis.com/webmasters/v3/sites"
SITE = "sc-domain:proxyfox.io"
QUERY = f"{SITES}/{quote(SITE, safe='')}/searchAnalytics/query"
METRICS = ("clicks", "impressions", "ctr", "position")
DIMENSIONS = ("query", "page", "country", "device")


def connect():
    info = KEY.lstat()
    if (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_uid != os.getuid()):
        raise RuntimeError("Use an owner-only regular service-account.json file (0600).")
    credentials = Credentials.from_service_account_file(str(KEY), scopes=[SCOPE])
    return AuthorizedSession(credentials)


def request(session, body=None):
    if body is None:
        response = session.get(SITES, timeout=30)
    else:
        response = session.post(QUERY, json=body, timeout=60)
    if response.status_code != 200:
        hint = {
            401: "Check the service account and system clock.",
            403: "Check Search Console API enablement and Restricted access to proxyfox.io.",
            429: "Quota reached. Retry later.",
        }.get(response.status_code, "Check the date range and Google API availability.")
        raise RuntimeError(f"GSC HTTP {response.status_code}. {hint}")
    return response.json()


def latest_final(session):
    # Avoid counting incomplete days as zero. GSC omits days without traffic.
    today = datetime.now(ZoneInfo("America/Los_Angeles")).date()
    result = request(session, {
        "startDate": (today - timedelta(days=30)).isoformat(),
        "endDate": today.isoformat(), "type": "web",
        "dataState": "final", "dimensions": ["date"],
    })
    days = [date.fromisoformat(r["keys"][0]) for r in result.get("rows", [])]
    if not days:
        raise RuntimeError("No recent finalized traffic. Specify --end-date YYYY-MM-DD.")
    return max(days)


def performance(session, mode, days, end, limit):
    end = end or latest_final(session)
    start = end - timedelta(days=days - 1)
    fields = [] if mode == "total" else [mode]
    params = {"startDate": start.isoformat(), "endDate": end.isoformat(),
              "type": "web", "dataState": "final", "dimensions": fields}
    rows = []
    while True:
        size = min(25000, limit - len(rows)) if limit else 25000
        data = request(session, dict(params, rowLimit=size, startRow=len(rows)))
        batch = data.get("rows", [])
        for item in batch:
            row = {k: item[k] for k in METRICS}
            if fields:
                row[mode] = item["keys"][0]
            rows.append(row)
        if not fields or len(batch) < size or len(rows) == limit:
            break
    return {"site": SITE, **params, "rows": rows}


def csv_safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export(out, report, fmt):
    if fmt == "json":
        json.dump(report, out, ensure_ascii=False, indent=2)
        out.write("\n")
        return
    if "site" in report:
        common = {k: report[k] for k in ("site", "startDate", "endDate")}
        columns = [*common, *report["dimensions"], *METRICS]
    else:
        common = {}
        columns = ["siteUrl", "permissionLevel"]
    writer = csv.DictWriter(out, columns, extrasaction="ignore")
    writer.writeheader()
    for row in report["rows"]:
        writer.writerow({k: csv_safe(v) for k, v in (common | row).items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["sites", "total", *DIMENSIONS])
    parser.add_argument("--days", type=int, default=28, help="inclusive calendar days (default 28)")
    parser.add_argument("--end-date", type=date.fromisoformat, metavar="YYYY-MM-DD",
                        help="Pacific date, defaults to the latest day with finalized data")
    parser.add_argument("--limit", type=int, help="maximum dimension rows (default all available)")
    parser.add_argument("--format", choices=["json", "csv"], default="json")
    parser.add_argument("-o", "--output", type=Path, help="create a new file instead of stdout")
    args = parser.parse_args()
    if not 1 <= args.days <= 500 or (args.limit is not None and args.limit < 1):
        parser.error("use 1–500 days and a positive limit")
    with connect() as session:
        if args.mode == "sites":
            report = {"rows": request(session).get("siteEntry", [])}
        else:
            report = performance(session, args.mode, args.days, args.end_date, args.limit)
    if args.output:
        os.umask(0o077)
        with args.output.open("x", encoding="utf-8", newline="") as out:
            export(out, report, args.format)
    else:
        export(sys.stdout, report, args.format)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        sys.exit(str(exc))
    except FileExistsError:
        sys.exit("Output already exists. Choose a new path.")
    except (GoogleAuthError, RequestException, OSError, ValueError, KeyError, OverflowError) as exc:
        sys.exit(f"{type(exc).__name__}. Check credentials, network, date and output path.")
