"""Persistence for daily event totals. Callers validate the event allowlist."""
from django.db import connections, router

from .models import DailyCount


def increment_daily_count(day, name, n=1):
    """Increment a validated event, including concurrent first writes."""
    if not isinstance(n, int) or n < 1:
        raise ValueError("Expected a positive integer increment")
    db = connections[router.db_for_write(DailyCount)]
    # SQLite and PostgreSQL share this syntax. Qualify the existing count
    # because PostgreSQL also exposes the proposed row through excluded.
    table = db.ops.quote_name(DailyCount._meta.db_table)
    with db.cursor() as cursor:
        cursor.execute(
            f'INSERT INTO {table} ("day", "name", "count") VALUES (%s, %s, %s) '
            f'ON CONFLICT ("day", "name") DO UPDATE '
            f'SET "count" = {table}."count" + excluded."count"',
            [day, name, n],
        )
