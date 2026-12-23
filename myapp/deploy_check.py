"""Check that production runs the commit on `main` (CL-01).

Reads `version` from the live site's /api/health/ (the first 7 characters of Render's
RENDER_GIT_COMMIT) and compares it with the commit that should be live. Run by the
"Production version check" workflow after every push to `main`; it can also be run by hand:

    python myapp/deploy_check.py --expected "$(git rev-parse origin/main)" --wait-minutes 0

Outcomes:
    match     production runs the expected commit                       exit 0
    behind    production runs an older commit of `main` (deploy pending) exit 0, warning
    mismatch  production runs a commit that isn't in `main`'s history    exit 1
    unknown   health has no version, or one that isn't a commit SHA      exit 1
    down      health couldn't be read before the wait ran out            exit 1

Only the standard library is used, so the workflow needs no `pip install`. It sends GET
requests to the public health URL and changes nothing.
"""

import argparse
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_SITE_URL = "https://nyc-transit-hub-bwtw.onrender.com"
HEALTH_PATH = "/api/health/"
VERSION_LENGTH = 7  # views.health sends RENDER_GIT_COMMIT[:7]
REQUEST_TIMEOUT_SECONDS = 90  # a free Render instance can take ~40 s to wake up
RETRY_DELAY_SECONDS = 30
DEFAULT_WAIT_MINUTES = 20  # Render's build + start on the free plan is usually under 10
MAX_WAIT_MINUTES = 25  # the workflow job stops at 30 minutes
MAX_HEALTH_BYTES = 1_000_000  # the real response is a few KB
VERSION_PATTERN = re.compile(r"^[0-9a-f]{%d,40}$" % VERSION_LENGTH)
LOCAL_HOSTS = {"localhost", "127.0.0.1"}  # plain http is only allowed for these
USER_AGENT = "nyc-transit-deploy-check"

MATCH = "match"
BEHIND = "behind"
MISMATCH = "mismatch"
UNKNOWN = "unknown"
DOWN = "down"

FAILING = {MISMATCH, UNKNOWN, DOWN}
FINAL = {MATCH, MISMATCH}  # outcomes that waiting longer can't change


def fetch_version(site_url, timeout=REQUEST_TIMEOUT_SECONDS):
    """The `version` field of the site's health response (None when the site sends none).

    Raises OSError (URLError, timeouts) or ValueError (not JSON) when it can't be read.
    """
    url = site_url.rstrip("/") + HEALTH_PATH
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Cache-Control": "no-cache"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read(MAX_HEALTH_BYTES + 1)
    if len(raw) > MAX_HEALTH_BYTES:
        raise ValueError(f"health response is larger than {MAX_HEALTH_BYTES} bytes")
    body = json.loads(raw.decode("utf-8"))
    version = body.get("version") if isinstance(body, dict) else None
    return version or None


def clean_version(version):
    """The version as a lower-case hex SHA, or None when it isn't one (missing, not a string, junk)."""
    if not isinstance(version, str):
        return None
    version = version.strip().lower()
    return version if VERSION_PATTERN.match(version) else None


def valid_site_url(url):
    """True for an https URL with a host (http only for localhost), no credentials."""
    parts = urllib.parse.urlsplit(url)
    if not parts.hostname or parts.username or parts.password:
        return False
    return parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in LOCAL_HOSTS)


def escape_annotation(text):
    """Escape text for a GitHub workflow command so it can't end the line or start another command."""
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def git_is_ancestor(older, newer):
    """True when commit `older` (full or short SHA) is in `newer`'s history, False otherwise."""
    resolved = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{older}^{{commit}}"],
        capture_output=True, text=True,
    )
    if resolved.returncode != 0:
        return False  # not a commit this repository knows
    return subprocess.run(
        ["git", "merge-base", "--is-ancestor", resolved.stdout.strip(), newer],
        capture_output=True,
    ).returncode == 0


def compare(production_version, expected_sha, is_ancestor=git_is_ancestor):
    """Classify production's version against the expected commit (see the module docstring)."""
    production = clean_version(production_version)
    if not production:
        return UNKNOWN
    expected = expected_sha.strip().lower()
    if production[:VERSION_LENGTH] == expected[:VERSION_LENGTH]:
        return MATCH
    if is_ancestor(production, expected):
        return BEHIND
    return MISMATCH


def message(outcome, production_version, expected_sha, site_url):
    expected = expected_sha[:VERSION_LENGTH]
    return {
        MATCH: f"Production ({site_url}) runs {expected}, the expected commit.",
        BEHIND: (f"Production runs {production_version}, an older commit of main; {expected} isn't "
                 "deployed yet. Render's auto-deploy doesn't fire today (BUG-07), so deploy it by hand "
                 "(docs/deploy-and-rollback.md, step 4)."),
        MISMATCH: (f"Production runs {production_version}, which isn't in main's history (expected "
                   f"{expected}). Something other than main was deployed: check Render → Events."),
        UNKNOWN: ("Production's /api/health/ has no version (RENDER_GIT_COMMIT isn't set), so the "
                  "deployed commit can't be checked."),
        DOWN: f"Couldn't read {site_url}{HEALTH_PATH} before the wait ran out.",
    }[outcome]


def check(site_url, expected_sha, wait_minutes=DEFAULT_WAIT_MINUTES, fetch=fetch_version,
          is_ancestor=git_is_ancestor, sleep=time.sleep, clock=time.monotonic, log=print):
    """Poll production until it matches (or can't), up to `wait_minutes`. Returns (outcome, version)."""
    deadline = clock() + wait_minutes * 60
    while True:
        try:
            version = clean_version(fetch(site_url))
            outcome = compare(version, expected_sha, is_ancestor)
        except (OSError, ValueError) as error:
            version, outcome = None, DOWN
            log(f"Health not readable yet: {error}")
        else:
            log(f"Production version: {version or 'none'} ({outcome})")
        if outcome in FINAL or clock() + RETRY_DELAY_SECONDS > deadline:
            return outcome, version
        sleep(RETRY_DELAY_SECONDS)


def write_summary(text):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as summary:
            summary.write("### Production version check\n\n" + text + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--site", default=os.environ.get("SITE_URL") or DEFAULT_SITE_URL)
    parser.add_argument("--expected", required=True, help="the commit that should be live (full SHA)")
    parser.add_argument("--wait-minutes", type=float, default=DEFAULT_WAIT_MINUTES)
    args = parser.parse_args(argv)
    if not math.isfinite(args.wait_minutes) or not 0 <= args.wait_minutes <= MAX_WAIT_MINUTES:
        parser.error(f"--wait-minutes must be between 0 and {MAX_WAIT_MINUTES}")
    if not valid_site_url(args.site):
        parser.error("--site must be an https URL (http only for localhost)")
    if not VERSION_PATTERN.match(args.expected.strip().lower()):
        parser.error("--expected must be a commit SHA")

    site = args.site.rstrip("/")
    outcome, version = check(site, args.expected, args.wait_minutes)
    text = message(outcome, version, args.expected, site)
    print(text)
    write_summary(text)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        level = "error" if outcome in FAILING else "warning" if outcome == BEHIND else "notice"
        print(f"::{level} title=Production version::{escape_annotation(text)}")
    return 1 if outcome in FAILING else 0


if __name__ == "__main__":
    sys.exit(main())
