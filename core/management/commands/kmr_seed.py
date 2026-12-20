from django.core.management.base import BaseCommand

from core.kmr import seed


class Command(BaseCommand):
    help = (
        "Seeds the local KMR copy from a dump manifest (local path or HTTPS URL). Resumable. "
        "An Authorization header can be given in the KMR_SEED_AUTH environment variable."
    )

    def add_arguments(self, parser):
        parser.add_argument("--from", dest="source", required=True, help="Path or URL to manifest.json")
        parser.add_argument("--limit", type=int, help="Stop after this many records, e.g. for development")

    def handle(self, *args, **options):
        count = seed(options["source"], limit=options["limit"], log=self.stdout.write)
        self.stdout.write(self.style.SUCCESS(f"Seeded {count} lamningar."))
