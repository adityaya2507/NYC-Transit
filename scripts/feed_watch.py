"""Is there a current official schedule for the modes we can't plan yet? (IN-05 PATH, IN-07 AirTrain)

Read-only: downloads each GTFS, reads calendar.txt / calendar_dates.txt and prints the service dates.
Exit code is always 0; the answer goes to the GitHub job summary. Run by .github/workflows/feed-watch.yml.
"""
import csv
import datetime as dt
import io
import os
import sys
import urllib.request
import zipfile

FEEDS = {
    "PATH (IN-05)": "https://rapid.nationalrtap.org/GTFSFileManagement/UserUploadFiles/14843/PATHGTFS.zip",
    "AirTrain JFK (IN-07)": "https://s3.amazonaws.com/datatools-511ny/public/Airtrain_JFK.zip",
}
MIN_DAYS_AHEAD = 14  # a feed that ends sooner than this isn't worth building from


def service_dates(raw):
    z = zipfile.ZipFile(io.BytesIO(raw))
    names = set(z.namelist())
    rows = lambda n: list(csv.DictReader(io.TextIOWrapper(z.open(n), "utf-8-sig"))) if n in names else []
    dates = [r["end_date"] for r in rows("calendar.txt") if r.get("end_date")]
    dates += [r["date"] for r in rows("calendar_dates.txt") if r.get("exception_type") == "1"]
    starts = [r["start_date"] for r in rows("calendar.txt") if r.get("start_date")]
    return (min(starts) if starts else None), (max(dates) if dates else None), sorted(names)


def check(name, url, today):
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "nyc-transit-class-project"})
        raw = urllib.request.urlopen(request, timeout=60).read()
        start, end, files = service_dates(raw)
    except Exception as error:  # noqa: BLE001 - report, never fail the job
        return f"| {name} | unreachable ({type(error).__name__}) | — | — |"
    if not end:
        return f"| {name} | no service dates | — | {', '.join(files)} |"
    last = dt.datetime.strptime(end, "%Y%m%d").date()
    if last < today:
        verdict = f"**expired** {last.isoformat()}"
    elif (last - today).days < MIN_DAYS_AHEAD:
        verdict = f"ends soon ({last.isoformat()})"
    else:
        verdict = f"**current** until {last.isoformat()}: ready to build"
    return f"| {name} | {verdict} | {start or '—'} | fares: {'yes' if 'fare_attributes.txt' in files else 'no'} |"


def main():
    today = dt.date.today()
    lines = [f"### Official feed watch, {today.isoformat()}", "", "| Feed | Status | Starts | Notes |", "|---|---|---|---|"]
    lines += [check(name, url, today) for name, url in FEEDS.items()]
    text = "\n".join(lines) + "\n"
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
