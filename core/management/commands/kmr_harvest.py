import time
from datetime import date, timedelta

from django.core.management.base import BaseCommand

from core.kmr import DumpWriter, RecordNotFound, fetch_fornsok, iter_changes


class Command(BaseCommand):
    help = "Harvests all KMR lamningar from the Fornsök API into a dump that kmr_seed can import. Resumable."

    def add_arguments(self, parser):
        parser.add_argument("--out", required=True, help="Directory to write the dump to")
        parser.add_argument("--rate", type=float, default=5, help="Max Fornsök requests per second")
        parser.add_argument("--part-size", type=int, default=50000)

    def handle(self, *args, **options):
        writer = DumpWriter(options["out"], harvest_started=date.today(), part_size=options["part_size"])
        done = writer.done_uuids()
        if done:
            self.stdout.write(f"Resuming, {len(done)} lamningar already harvested.")

        # every lamning ever published, with its current version
        self.stdout.write("Listing lamningar from datauttag…")
        to_date = date.fromisoformat(writer.manifest["harvest_started"]) - timedelta(days=1)
        lamningar = [
            (r["id"], r.get("version"))
            for r in iter_changes(date(2000, 1, 1), to_date)
            if "UTGAR" not in (r.get("uppdateringstyp") or []) and r["id"] not in done
        ]
        self.stdout.write(f"{len(lamningar)} lamningar to fetch.")

        interval = 1 / options["rate"]
        for i, (uuid, version) in enumerate(lamningar, 1):
            started = time.monotonic()
            try:
                writer.add(fetch_fornsok(uuid), version=version)
            except RecordNotFound:
                self.stderr.write(f"Not found in Fornsök: {uuid}")
            if i % 1000 == 0:
                self.stdout.write(f"{i}/{len(lamningar)}")
            time.sleep(max(0, interval - (time.monotonic() - started)))

        writer.finish()
        self.stdout.write(self.style.SUCCESS(f"Done, {writer.manifest['count']} lamningar in {options['out']}"))
