"""Linux only. Compare two reviewed commits from the local origin/main history."""
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import resource
import socket
from statistics import median
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
PATHS = ("/api/stations/", "/api/map/")
PAIRS = 5
SAMPLES = 100
TIMEOUT = 60
# Minimum absolute and proportional increases, applied to disjoint ranges.
LIMITS = {"p50_us": (100, 0.25), "p95_us": (200, 0.35), "peak_kib": (8192, 0.15),
          "queries": (1, 0)}


def p95(sorted_samples):
    """Nearest rank, based on the actual sample count."""
    return sorted_samples[math.ceil(0.95 * len(sorted_samples)) - 1]


def worker(path):
    import django
    with patch.object(socket.socket, "connect", side_effect=AssertionError("network disabled")):
        django.setup()
        from django.db import connection
        from django.test import RequestFactory
        from django.urls import resolve

        request = RequestFactory().get(path)
        view = resolve(path).func
        reference = view(request)
        if reference.status_code != 200 or not reference.content:
            raise AssertionError("invalid warm-up")
        queries = 0

        def count(execute, sql, params, many, context):
            nonlocal queries
            queries += 1
            return execute(sql, params, many, context)

        samples = []
        with connection.execute_wrapper(count):
            for _ in range(SAMPLES):
                started = perf_counter_ns()
                response = view(request)
                samples.append((perf_counter_ns() - started) / 1000)
                if response.status_code != 200 or response.content != reference.content:
                    raise AssertionError("unstable response")
        samples.sort()
        print(json.dumps(dict(p50_us=median(samples), p95_us=p95(samples),
                              peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                              queries=queries / SAMPLES,
                              digest=hashlib.sha256(reference.content).hexdigest())))


def compare(before, after):
    if len(before) != PAIRS or len(after) != PAIRS:
        raise ValueError("Incomplete pairs")
    if len({row["digest"] for row in before + after}) != 1:
        return {"status": "changed response", "flags": []}
    ranges, flags = {}, []
    for key, (floor, fraction) in LIMITS.items():
        a, b = ([row[key] for row in group] for group in (before, after))
        ranges[key] = [[min(g), median(g), max(g)] for g in (a, b)]
        if min(b) > max(a) and median(b) - median(a) >= max(floor, fraction * median(a)):
            flags.append(key)
    return {"status": "review" if flags else "no flag", "flags": flags, "ranges": ranges}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, timeout=TIMEOUT)


def export(revision, target):
    if not re.fullmatch(r"[0-9a-f]{7,40}", revision):
        raise ValueError("Use a reviewed commit SHA")
    sha = git("rev-parse", "--verify", revision + "^{commit}").decode().strip()
    git("merge-base", "--is-ancestor", sha, "origin/main")
    archive = git("archive", sha, "myapp", "nyctransit")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(target, filter="data")
    return sha


def run():
    with TemporaryDirectory() as tmp:
        roots = [Path(tmp) / name for name in ("before", "after")]
        shas = [export(rev, root) for rev, root in zip(sys.argv[1:], roots, strict=True)]
        print("before / after", *shas, flush=True)
        status = 0
        for path in PATHS:
            rows = [[], []]
            for trial in range(PAIRS):
                for i in (trial % 2, 1 - trial % 2):
                    env = dict(PATH=os.environ["PATH"], HOME=tmp, PYTHONPATH=str(roots[i]),
                               DJANGO_SETTINGS_MODULE="nyctransit.settings",
                               TIMETABLE_DOWNLOAD="0", PYTHONDONTWRITEBYTECODE="1")
                    command = [sys.executable, str(Path(__file__).resolve()), "--worker", path]
                    result = subprocess.check_output(command, env=env, cwd=roots[i], timeout=TIMEOUT)
                    rows[i].append(json.loads(result))
            report = compare(*rows)
            if report["status"] != "no flag":
                status = 1
                files = git("diff", "--name-only", *shas, "--", "myapp/*.py", "myapp/data").decode()
                report["inspect"] = files.splitlines()
            print(path, json.dumps(report), flush=True)
        return status


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--worker" and sys.argv[2] in PATHS:
        worker(sys.argv[2])
    elif len(sys.argv) == 3:
        sys.exit(run())
    else:
        sys.exit("Usage: python compare.py BASE_SHA CANDIDATE_SHA")
