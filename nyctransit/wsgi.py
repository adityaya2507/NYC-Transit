"""
WSGI config for nyctransit project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/6.1/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'nyctransit.settings')

application = get_wsgi_application()

# Load (or download, in the background) the subway timetable as soon as the server starts,
# so the first trip someone plans already uses real departure times.
from myapp import timetable  # noqa: E402

timetable.ensure_loaded()
from myapp import buses  # noqa: E402

# The bus schedule loads in the background right after start-up, once the timetable isn't loading (IN-17).
buses.warm_start(busy=lambda: timetable.status()["loading"])
