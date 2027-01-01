"""Exercise established sessions only on a private disposable local Postgres."""
import json
import os
from pathlib import Path
import resource
import subprocess
import tempfile
import time

import django


def probe(directory):
    from django.db import OperationalError, connection, transaction

    if connection.vendor != "postgresql" or connection.get_connection_params().get("host") != directory:
        raise RuntimeError("Expected the private test socket")
    with connection.cursor() as cursor:
        cursor.execute("SELECT inet_server_addr(), current_setting('statement_timeout'), pg_backend_pid()")
        host, timeout, pid = cursor.fetchone()
        if host is not None or timeout != "0":
            raise RuntimeError("Expected a local connection with no statement deadline")
    try:
        for capped in (False, True):
            for cycle in range(20):
                cpu = time.process_time()
                start = time.perf_counter()
                cancelled = False
                try:
                    with transaction.atomic(), connection.cursor() as cursor:
                        if capped:
                            cursor.execute("SET LOCAL statement_timeout = '250ms'")
                        cursor.execute("SELECT pg_sleep(11)")
                except OperationalError as exc:
                    if getattr(exc.__cause__, "sqlstate", None) != "57014":
                        raise
                    cancelled = True
                end = time.perf_counter()
                with connection.cursor() as cursor:
                    cursor.execute("SELECT 1, current_setting('statement_timeout'), pg_backend_pid()")
                    if cursor.fetchone() != (1, timeout, pid) or cancelled != capped:
                        raise AssertionError("Cancellation or same-session recovery failed")
                print(json.dumps(dict(capped=capped, cycle=cycle, wall_ms=(end-start)*1000,
                                      recovery_ms=(time.perf_counter()-end)*1000,
                                      cpu_ms=(time.process_time()-cpu)*1000,
                                      peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)), flush=True)
    finally:
        connection.close()


def main():
    if any(os.environ.get(v) for v in ("DATABASE_URL", "OLD_DATABASE_URL", "PGSERVICE", "PGHOST")):
        raise RuntimeError("Use the clean environment in the README")
    with tempfile.TemporaryDirectory(prefix="cx53-", dir="/tmp") as root:
        data = Path(root) / "data"
        subprocess.run(["initdb", "-D", data, "-U", "cx53", "--auth-local=trust",
                        "--auth-host=reject", "--no-locale", "-E", "UTF8"], check=True, stdout=subprocess.DEVNULL)
        ctl = ["pg_ctl", "-D", data, "-s", "-w"]
        subprocess.run(ctl + ["-l", root + "/server.log", "-o", f"-h '' -k {root}", "start"], check=True)
        try:
            os.environ.update(DATABASE_URL=f"postgresql://cx53@/postgres?host={root}",
                              DJANGO_SETTINGS_MODULE="nyctransit.settings")
            django.setup()
            probe(root)
        finally:
            subprocess.run(ctl + ["stop"], check=True)


if __name__ == "__main__":
    main()
