from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError

from core.kmr import sync_changes


class Command(BaseCommand):
    help = "Applies changes from RAÄ:s datauttag API to the local KMR copy. Run daily after 04:00."

    def handle(self, *args, **options):
        failures = sync_changes(date.today() - timedelta(days=1), log=self.stderr.write)
        if failures:
            raise CommandError(f"{failures} lamningar failed to sync, the cursor was not advanced.")
        self.stdout.write(self.style.SUCCESS("KMR changes synced."))
