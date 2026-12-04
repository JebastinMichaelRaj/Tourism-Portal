import django.core.validators
from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="TourPackage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=150)),
                ("destination", models.CharField(max_length=100)),
                ("description", models.TextField()),
                (
                    "duration_days",
                    models.PositiveSmallIntegerField(validators=[django.core.validators.MinValueValidator(1)]),
                ),
                (
                    "price",
                    models.DecimalField(
                        decimal_places=2,
                        max_digits=10,
                        validators=[django.core.validators.MinValueValidator(Decimal("0.01"))],
                    ),
                ),
                (
                    "total_seats",
                    models.PositiveIntegerField(validators=[django.core.validators.MinValueValidator(1)]),
                ),
                ("available_seats", models.PositiveIntegerField(default=0, editable=False)),
                ("start_date", models.DateField()),
                ("end_date", models.DateField()),
                ("image", models.ImageField(blank=True, upload_to="packages/")),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["start_date", "title"],
                "constraints": [
                    models.CheckConstraint(
                        check=models.Q(available_seats__lte=models.F("total_seats")),
                        name="pkg_available_lte_total",
                    ),
                    models.CheckConstraint(
                        check=models.Q(end_date__gte=models.F("start_date")),
                        name="pkg_end_gte_start",
                    ),
                ],
            },
        ),
    ]
