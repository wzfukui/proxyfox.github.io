#!/usr/bin/env python3
"""Read Google Search Console web performance as JSON or CSV."""

import argparse
import csv
from datetime import date, datetime, timedelta
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
from urllib.parse import quote
from zoneinfo import ZoneInfo

from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.credentials import Credentials as UserCredentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.oauth2.service_account import Credentials
from requests import RequestException

CONFIG = Path.home() / ".config/proxyfox-gsc"
KEY = CONFIG / "service-account.json"
CLIENT = CONFIG / "oauth-client.json"
TOKEN = CONFIG / "oauth-token.json"
SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
SITES = "https://www.googleapis.com/webmasters/v3/sites"
SITE = "sc-domain:proxyfox.io"
METRICS = ("clicks", "impressions", "ctr", "position")
DIMENSIONS = ("query", "page", "country", "device")


def check_private(path):
    folder = CONFIG.lstat()
    info = path.lstat()
    if (not stat.S_ISDIR(folder.st_mode) or folder.st_uid != os.getuid()
            or folder.st_mode & 0o077 or not stat.S_ISREG(info.st_mode)
            or stat.S_IMODE(info.st_mode) != 0o600 or info.st_uid != os.getuid()):
        raise RuntimeError("Use a private configuration directory (0700) and files (0600).")


def login():
    check_private(CLIENT)
    flow = InstalledAppFlow.from_client_secrets_file(
        str(CLIENT), scopes=[SCOPE], autogenerate_code_verifier=True)
    if flow.client_type != "installed":
        raise RuntimeError("Expected a Desktop app OAuth client.")
    print("Complete read-only authorization in the local browser.", file=sys.stderr, flush=True)
    user = flow.run_local_server(
        host="127.0.0.1", port=0, timeout_seconds=900,
        authorization_prompt_message=None, prompt="consent", access_type="offline",
        success_message="Authorization returned. Check your terminal before closing this tab.")
    if not user.refresh_token or set(user.granted_scopes or user.scopes or []) != {SCOPE}:
        raise RuntimeError("Expected offline access with only webmasters.readonly.")
    with AuthorizedSession(user) as session:
        if not any(row["permissionLevel"] != "siteUnverifiedUser" for row in sites(session)):
            raise RuntimeError("No accessible Search Console properties. Existing credentials were preserved.")
    # Never print the callback, token response or client secret. Persist no access token.
    with tempfile.NamedTemporaryFile(dir=CONFIG, mode="w", delete=False) as tmp:
        tmp.write(user.to_json(strip=["token", "expiry", "id_token"]))
    os.replace(tmp.name, TOKEN)
    print("Saved read-only Search Console credentials.")


def connect(auth):
    if auth == "service-account":
        check_private(KEY)
        credentials = Credentials.from_service_account_file(str(KEY), scopes=[SCOPE])
    else:
        check_private(TOKEN)
        credentials = UserCredentials.from_authorized_user_file(str(TOKEN), scopes=[SCOPE])
    return AuthorizedSession(credentials)


def sites(session):
    return sorted(request(session).get("siteEntry", []), key=lambda row: row["siteUrl"])


def request(session, body=None, site=SITE):
    if body is None:
        response = session.get(SITES, timeout=30)
    else:
        url = f"{SITES}/{quote(site, safe='')}/searchAnalytics/query"
        response = session.post(url, json=body, timeout=60)
    if response.status_code != 200:
        hint = {
            401: "Check authorization and the system clock.",
            403: "Check Search Console API enablement and access to the requested property.",
            429: "Quota reached. Retry later.",
        }.get(response.status_code, "Check the date range and Google API availability.")
        raise RuntimeError(f"GSC HTTP {response.status_code}. {hint}")
    return response.json()


def latest_final(session, site):
    # Avoid counting incomplete days as zero. GSC omits days without traffic.
    today = datetime.now(ZoneInfo("America/Los_Angeles")).date()
    result = request(session, {
        "startDate": (today - timedelta(days=30)).isoformat(),
        "endDate": today.isoformat(), "type": "web",
        "dataState": "final", "dimensions": ["date"],
    }, site)
    days = [date.fromisoformat(r["keys"][0]) for r in result.get("rows", [])]
    if not days:
        raise RuntimeError("No recent finalized traffic. Specify --end-date YYYY-MM-DD.")
    return max(days)


def performance(session, mode, days, end, limit, site=SITE):
    end = end or latest_final(session, site)
    start = end - timedelta(days=days - 1)
    fields = [] if mode == "total" else [mode]
    params = {"startDate": start.isoformat(), "endDate": end.isoformat(),
              "type": "web", "dataState": "final", "dimensions": fields}
    rows = []
    while True:
        size = min(25000, limit - len(rows)) if limit else 25000
        data = request(session, dict(params, rowLimit=size, startRow=len(rows)), site)
        batch = data.get("rows", [])
        for item in batch:
            row = {k: item[k] for k in METRICS}
            if fields:
                row[mode] = item["keys"][0]
            rows.append(row)
        if not fields or len(batch) < size or len(rows) == limit:
            break
    return {"site": site, **params, "rows": rows}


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
    parser.add_argument("mode", choices=["login", "sites", "total", *DIMENSIONS])
    parser.add_argument("--auth", choices=["oauth", "service-account"], default="oauth",
                        help="read credentials locally (default oauth)")
    parser.add_argument("--site", default=SITE, help="exact property from sites (default %(default)s)")
    parser.add_argument("--days", type=int, default=28, help="inclusive calendar days (default 28)")
    parser.add_argument("--end-date", type=date.fromisoformat, metavar="YYYY-MM-DD",
                        help="Pacific date, defaults to the latest day with finalized data")
    parser.add_argument("--limit", type=int, help="maximum dimension rows (default all available)")
    parser.add_argument("--format", choices=["json", "csv"], default="json")
    parser.add_argument("-o", "--output", type=Path, help="create a new file instead of stdout")
    args = parser.parse_args()
    if not 1 <= args.days <= 500 or (args.limit is not None and args.limit < 1):
        parser.error("use 1–500 days and a positive limit")
    if args.mode == "login":
        if args.auth != "oauth":
            parser.error("login only supports OAuth")
        login()
        return
    with connect(args.auth) as session:
        if args.mode == "sites":
            report = {"rows": sites(session)}
        else:
            report = performance(session, args.mode, args.days, args.end_date, args.limit, args.site)
    if args.output:
        os.umask(0o077)
        with args.output.open("x", encoding="utf-8", newline="") as out:
            export(out, report, args.format)
    else:
        export(sys.stdout, report, args.format)


if __name__ == "__main__":
    try:
        main()
    except GoogleAuthError:
        sys.exit("Authentication failed. For OAuth run login again.")
    except RuntimeError as exc:
        sys.exit(str(exc))
    except FileNotFoundError:
        sys.exit("File missing. Check configuration and output paths. For OAuth run login first.")
    except FileExistsError:
        sys.exit("Output already exists. Choose a new path.")
    except Exception as exc:
        # OAuth exceptions may contain redirect URLs or response bodies.
        sys.exit(f"{type(exc).__name__}. Check credentials, network, date and output path.")
