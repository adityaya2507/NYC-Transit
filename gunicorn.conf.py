import sys
import threading

# Gunicorn reads this file automatically (it sits where Render starts the app).
# Access log lines keep the method, path, status and size but NOT the query string, client
# address or user agent: query strings carry trip start/end points and search text, and the
# address of a rider is not something the logs need to hold.
access_log_format = '"%(m)s %(U)s" %(s)s %(B)s %(M)sms'


# With preload, gunicorn imports the app once in its parent process and then forks the workers. A fork copies the
# "loading" flags but not the threads doing the loading, so a worker would say "loading" forever and never retry:
# riders got no buses at all, and far trips waited 25 s for nothing (BUG-91). These two hooks work either way.

def post_fork(server, worker):
    """In a new worker: forget a timetable load that was running in the parent process, so it can start again here."""
    timetable = sys.modules.get("myapp.timetable")  # only there with preload; otherwise the app isn't imported yet
    if timetable is not None:
        timetable._lock = threading.Lock()  # the parent's thread may have held it during the fork
        timetable._state.update({"loading": False, "loading_since": None, "phase": None, "phase_since": None})


def post_worker_init(worker):
    """In a running worker: load the timetable if nothing has yet, then the bus schedule in the background (IN-17)."""
    from myapp import buses, timetable

    timetable.ensure_loaded()  # does nothing when wsgi.py already loaded it or is loading it in this process
    buses.warm_start(busy=lambda: timetable.status()["loading"])
