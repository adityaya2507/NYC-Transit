"""After a push to main passes CI: wait until the live site serves that commit, then smoke-test it.

    python scripts/post_deploy_check.py --base https://nyc-transit-hub-bwtw.onrender.com --sha <commit>

Read-only GETs only (a handful). Exit 1 when the commit never goes live or a check fails, with the
rollback steps (docs/runbooks/deploy.md) in the job summary. Used by .github/workflows/post-deploy.yml.
"""
import argparse
import json
import os
import sys
import time
import urllib.request

PAGES = ["/", "/plan/", "/map/", "/lines/", "/stations/"]
TRIP = "/api/trip/?from=317&to=402"  # Times Sq-42 St -> Grand Central-42 St (4 5 6), always plannable
UA = {"User-Agent": "nyc-transit-post-deploy-check"}


def get(url, timeout=60):
    started = time.perf_counter()
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as response:
        body = response.read()
        return response.status, body, (time.perf_counter() - started) * 1000


def wait_for(base, sha, minutes, poll=30):
    """The version /api/health/ reports, once it's `sha` (or the last one seen when time runs out)."""
    deadline, seen = time.time() + minutes * 60, None
    while time.time() < deadline:
        try:
            _, body, _ = get(base + "/api/health/")
            seen = json.loads(body).get("version")
            if seen and sha.startswith(seen):
                return seen, True
        except Exception as error:  # noqa: BLE001 - asleep or restarting: keep waiting
            seen = f"unreachable ({type(error).__name__})"
        time.sleep(poll)
    return seen, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--sha", required=True)
    ap.add_argument("--minutes", type=int, default=25)
    args = ap.parse_args()
    base = args.base.rstrip("/")
    lines = [f"### Post-deploy check: {args.sha[:7]} on {base}", ""]
    version, live = wait_for(base, args.sha, args.minutes)
    failed = not live
    lines.append(f"- Live version: `{version}` ({'matches' if live else 'NOT the pushed commit after %d min' % args.minutes})")
    if live:
        for path in PAGES:
            try:
                status, _, ms = get(base + path)
                ok = status == 200
            except Exception as error:  # noqa: BLE001
                status, ms, ok = type(error).__name__, 0, False
            failed |= not ok
            lines.append(f"- {'✅' if ok else '❌'} `{path}` {status} in {ms:.0f} ms")
        try:
            status, body, ms = get(base + TRIP)
            options = json.loads(body).get("options") or []
            ok = status == 200 and bool(options)
            lines.append(f"- {'✅' if ok else '❌'} trip Times Sq → Grand Central: {len(options)} options in {ms:.0f} ms "
                         f"(basis: {json.loads(body).get('basis')})")
        except Exception as error:  # noqa: BLE001
            ok = False
            lines.append(f"- ❌ trip API: {type(error).__name__}")
        failed |= not ok
    if failed:
        lines += ["", "**Something is wrong.** Roll back: Render dashboard → the service → Events → the last good deploy → "
                  "Rollback (steps in `docs/runbooks/deploy.md`). Then open a PR that fixes or reverts the change."]
    text = "\n".join(lines) + "\n"
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
