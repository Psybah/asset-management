"""Load usability responses from the CSV the app itself exports."""

import csv
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.core.management.color import no_style
from django.utils import timezone

from survey import questions as Q
from survey.models import SurveyResponse

LAGOS = ZoneInfo("Africa/Lagos")
DEMO = [d["id"] for d in Q.DEMOGRAPHICS]
OTHERS = [d["other_field"] for d in Q.DEMOGRAPHICS if d["other_field"]]


def _tasks(value):
    return [t for t in (value or "").split() if t]


def _text(value):
    if value is None:
        return ""
    value = str(value)
    # Export prefixes a quote on cells that look like spreadsheet formulas.
    if value[:1] == "'" and value[1:2] in ("=", "+", "-", "@"):
        return value[1:]
    return value


def _created(value):
    stamp = datetime.strptime(value.strip(), "%Y-%m-%d %H:%M")
    return timezone.make_aware(stamp, LAGOS)


class Command(BaseCommand):
    help = "Import survey responses from sus-responses-YYYY-MM-DD.csv (the file the Usability page downloads)."

    def add_arguments(self, parser):
        parser.add_argument("csv_path")
        parser.add_argument(
            "--replace",
            action="store_true",
            help="Delete existing survey responses before importing.",
        )

    def handle(self, *args, **opts):
        path = Path(opts["csv_path"]).expanduser()
        if not path.is_file():
            raise CommandError(f"File not found: {path}")

        with path.open(newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))
        if not rows:
            raise CommandError("CSV has a header but no responses.")

        if opts["replace"]:
            deleted, _ = SurveyResponse.objects.all().delete()
            self.stdout.write(f"Cleared {deleted} existing response(s).")

        created = skipped = 0
        for row in rows:
            pk = int(row["id"])
            if SurveyResponse.objects.filter(id=pk).exists():
                skipped += 1
                continue
            SurveyResponse.objects.create(
                id=pk,
                **{k: row[k] for k in DEMO},
                **{k: _text(row.get(k, "")) for k in OTHERS},
                tasks_completed=_tasks(row.get("tasks_completed")),
                tasks_with_help=_tasks(row.get("tasks_with_help")),
                **{f"q{i}": int(row[f"Q{i}"]) for i in range(1, 11)},
                adjective=row["adjective"],
                comparison=row["comparison"],
                liked=_text(row.get("liked", "")),
                improvements=_text(row.get("improvements", "")),
                created_at=_created(row["created_at"]),
            )
            created += 1

        with connection.cursor() as cursor:
            for sql in connection.ops.sequence_reset_sql(no_style(), [SurveyResponse]):
                cursor.execute(sql)

        self.stdout.write(self.style.SUCCESS(
            f"Imported {created} new, skipped {skipped} existing. "
            f"Total now {SurveyResponse.objects.count()}."
        ))
