"""Smoke-test the live site after a deploy (IN-15), on top of myapp/deploy_check.py's version check.

    python scripts/post_deploy_check.py [--site URL] [--sha <commit>] [--wait-minutes 0]

Read-only GETs only (a handful). It doesn't poll on its own: the version is read (and, if asked, waited for)
through deploy_check.check, which validates it as a 7-40 digit hex SHA and classifies it against main's history.
- match: the expected commit is live -> smoke-test the pages and a trip; a failure here is the one case that
  suggests a rollback.
- superseded: a newer main commit is live (the expected one was replaced while we looked) -> smoke-test that
  one, never suggest rolling back a newer build.
- behind: not deployed yet -> nothing to smoke-test or roll back; passes with a note.
- mismatch / unknown / down: fails, with what to check, but no rollback advice.
Run by hand from .github/workflows/post-deploy.yml. It never runs on push: Render deploys only after every
check on the commit passes (autoDeployTrigger: checksPass), so a check waiting for that deploy would block it.
"""
import argparse
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from myapp import deploy_check  # noqa: E402

PAGES = ["/", "/plan/", "/map/", "/lines/", "/stations/"]
TRIP = "/api/trip/?from=317&to=402"  # Times Sq-42 St -> Grand Central-42 St (4 5 6), always plannable
UA = {"User-Agent": "nyc-transit-post-deploy-check"}
SUPERSEDED = "superseded"
ROLLBACK = ("**Something is wrong with the live build.** Roll back: Render dashboard → the service → Events → "
            "the last good deploy → Rollback (steps in `docs/runbooks/deploy.md`). Then open a PR that fixes or "
            "reverts the change.")


def get(url, timeout=60):
    started = time.perf_counter()
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as response:
        body = response.read()
        return response.status, body, (time.perf_counter() - started) * 1000


def classify(site, sha, wait_minutes, check=deploy_check.check, is_ancestor=deploy_check.git_is_ancestor):
    """(outcome, live version): deploy_check's outcome, with a newer live main commit as SUPERSEDED."""
    outcome, version = check(site, sha, wait_minutes)
    if outcome == deploy_check.MISMATCH and version and is_ancestor(sha, version):
        outcome = SUPERSEDED
    return outcome, version


def smoke(base):
    """(all fine, report lines) for the main pages and one trip."""
    lines, fine = [], True
    for path in PAGES:
        try:
            status, _, ms = get(base + path)
            ok = status == 200
        except Exception as error:  # noqa: BLE001
            status, ms, ok = type(error).__name__, 0, False
        fine &= ok
        lines.append(f"- {'✅' if ok else '❌'} `{path}` {status} in {ms:.0f} ms")
    try:
        status, body, ms = get(base + TRIP)
        data = json.loads(body)
        options = data.get("options") or []
        ok = status == 200 and bool(options)
        lines.append(f"- {'✅' if ok else '❌'} trip Times Sq → Grand Central: {len(options)} options in {ms:.0f} ms "
                     f"(basis: {data.get('basis')})")
    except Exception as error:  # noqa: BLE001
        ok = False
        lines.append(f"- ❌ trip API: {type(error).__name__}")
    return fine and ok, lines


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default=os.environ.get("SITE_URL") or deploy_check.DEFAULT_SITE_URL)
    ap.add_argument("--sha", default=os.environ.get("GITHUB_SHA", ""))
    ap.add_argument("--wait-minutes", type=float, default=0)
    args = ap.parse_args(argv)
    base = args.site.rstrip("/")
    if not deploy_check.valid_site_url(base) or not deploy_check.VERSION_PATTERN.match(args.sha.strip().lower()):
        print("Give an https --site and a 7-40 digit hex --sha.")
        return 2
    wait = min(max(args.wait_minutes, 0), deploy_check.MAX_WAIT_MINUTES)
    outcome, version = classify(base, args.sha, wait)
    lines = [f"### Post-deploy check: {args.sha[:7]} on {base}", "", f"- Live version: `{version}` ({outcome})"]
    failed = False
    if outcome in (deploy_check.MATCH, SUPERSEDED):
        fine, report = smoke(base)
        lines += report
        if not fine:
            failed = True
            lines += ["", ROLLBACK if outcome == deploy_check.MATCH else
                      "**The newer live build fails a smoke test.** Check it before deciding anything: it isn't "
                      "the commit this run was asked about."]
    elif outcome == deploy_check.BEHIND:
        lines.append(f"- {args.sha[:7]} isn't live yet. Nothing to smoke-test or roll back.")
    else:
        failed = True
        lines.append("- " + deploy_check.message(outcome, version, args.sha, base))
    text = "\n".join(lines) + "\n"
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
