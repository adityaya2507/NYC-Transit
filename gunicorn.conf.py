# Gunicorn reads this file automatically (it sits where Render starts the app).
# Access log lines keep the method, path, status and size but NOT the query string, client
# address or user agent: query strings carry trip start/end points and search text, and the
# address of a rider is not something the logs need to hold.
access_log_format = '"%(m)s %(U)s" %(s)s %(B)s %(M)sms'


def post_fork(server, worker):
    """With `--preload` the app (and its start-up loads) runs in gunicorn's parent, and a forked worker keeps
    the parent's "loading" flags but none of its threads, so buses and the timetable never finished loading
    there (production 9bc05aa, Account 3 on #3). Start the loads again in the worker. Without preload the app
    isn't imported yet at this point, and wsgi.py starts them in the worker as usual."""
    import sys

    if "myapp.buses" not in sys.modules:
        return
    from myapp import buses, timetable

    timetable.ensure_loaded()
    buses.warm_start(busy=lambda: timetable.status()["loading"])
