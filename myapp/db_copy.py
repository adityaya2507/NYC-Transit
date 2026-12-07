"""Copy this app's saved data from the old database to a new one (Render Postgres -> Neon).

Runs once, inside migration 0005, when settings has an "old" database (OLD_DATABASE_URL).
It only ever reads the old database and only ever adds rows to the new one, so the
old database stays exactly as it was and switching back is always possible.

Copied: the accounts that own saved data, saved lines and stations, and push sign-ups.
Not copied: service alerts (the app downloads fresh ones by itself).
"""
import os

from django.conf import settings
from django.core.management.color import no_style
from django.db import connections

OLD = "old"
COPIED_MODELS = [("myapp", "Favorite"), ("myapp", "PushSubscription")]


class CopyError(RuntimeError):
    pass


def needs_old_database():
    """Moving to Neon without saying where the old data is would start everyone from empty."""
    url = os.environ.get("DATABASE_URL", "")
    return "neon.tech" in url and OLD not in settings.DATABASES and os.environ.get("SKIP_DATA_COPY") != "1"


def copy_old_data(apps, using, log=print):
    if OLD not in settings.DATABASES:
        if needs_old_database():
            raise CopyError(
                "DATABASE_URL points at Neon but OLD_DATABASE_URL isn't set, so saved data can't be copied. "
                "Add OLD_DATABASE_URL (the previous DATABASE_URL) and deploy again, or set SKIP_DATA_COPY=1 to start empty."
            )
        return {}
    if using == OLD:
        return {}
    User = apps.get_model("auth", "User")
    models = [apps.get_model(app, name) for app, name in COPIED_MODELS]

    owner_ids = set()
    for model in models:
        owner_ids.update(model.objects.using(OLD).values_list("user_id", flat=True))
    counts = {}

    def copy(model, rows):
        have = set(model.objects.using(using).filter(pk__in=[r.pk for r in rows]).values_list("pk", flat=True))
        new = [r for r in rows if r.pk not in have]
        for r in new:
            r._state.db = using
            r._state.adding = True
        model.objects.using(using).bulk_create(new, batch_size=500)
        counts[model._meta.label] = {"old": len(rows), "added": len(new), "already_there": len(have)}

    copy(User, list(User.objects.using(OLD).filter(pk__in=owner_ids)))
    for model in models:
        copy(model, list(model.objects.using(OLD).all()))

    # Check: everything in the old database is now in the new one.
    for model in [User, *models]:
        old_pks = set(
            (model.objects.using(OLD).filter(pk__in=owner_ids) if model is User else model.objects.using(OLD)).values_list("pk", flat=True)
        )
        new_pks = set(model.objects.using(using).filter(pk__in=old_pks).values_list("pk", flat=True))
        if old_pks != new_pks:
            raise CopyError(f"{model._meta.label}: {len(old_pks - new_pks)} rows did not copy")

    # New rows must not reuse the copied ids.
    connection = connections[using]
    statements = connection.ops.sequence_reset_sql(no_style(), [User, *models])
    if statements:
        with connection.cursor() as cursor:
            for sql in statements:
                cursor.execute(sql)
    for label, c in counts.items():
        log(f"  copied {label}: {c['added']} new, {c['already_there']} already there (old database has {c['old']})")
    return counts
