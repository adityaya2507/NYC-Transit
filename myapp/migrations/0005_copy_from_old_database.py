from django.db import migrations


def forwards(apps, schema_editor):
    from myapp.db_copy import copy_old_data

    copy_old_data(apps, schema_editor.connection.alias)


class Migration(migrations.Migration):
    """One-time copy of saved data from OLD_DATABASE_URL (if set). Never touches the old database."""

    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("myapp", "0004_push_subscription"),
    ]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
