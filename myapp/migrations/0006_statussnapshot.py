from django.db import migrations, models


class Migration(migrations.Migration):
    """History of line statuses (for reliability statistics). Only adds a table."""

    dependencies = [
        ("myapp", "0005_copy_from_old_database"),
    ]

    operations = [
        migrations.CreateModel(
            name="StatusSnapshot",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("taken_at", models.DateTimeField(db_index=True)),
                ("statuses", models.JSONField(default=dict)),
            ],
            options={"ordering": ["-taken_at"]},
        ),
    ]
