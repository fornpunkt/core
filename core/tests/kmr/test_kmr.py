import copy
import gzip
import json
import tempfile
from datetime import date
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.test import TestCase

from core import kmr
from core.models import KMRLamning, KMRSeedPart

UUID = "000004e2-430d-496b-90bd-7e3e8ea57c5b"

# trimmed version of a real Fornsök response
FORNSOK = {
    "lamning_id": UUID,
    "lamningsnummer": "L1950:8166",
    "lamningstyp_id": 121,
    "lamningstyp_namn": "Område med skogsbrukslämningar",
    "beskrivning": "Område med skogsbrukslämningar. Beskrivningen är inte kvalitetssäkrad. Information kan saknas, vara felaktig eller inaktuell. Se även Inventeringsbok.",
    "nuvarande_lage": {
        "geometri": {
            "type": "FeatureCollection",
            "crs": {"type": "name", "properties": {"name": "EPSG:3006"}},
            "features": [
                {"type": "Feature", "id": "L1950:8166-1", "geometry": {"type": "Point", "coordinates": [591948.088, 6702375.576]}, "properties": {}},
                {
                    "type": "Feature",
                    "id": "L1950:8166-2",
                    "geometry": {"type": "Polygon", "coordinates": [[[591940, 6702370], [591950, 6702370], [591950, 6702380], [591940, 6702370]]]},
                    "properties": {},
                },
            ],
        },
        "centrum": {"ost": 591948.088, "nord": 6702375.576},
        "geografisk_indelning": {
            "socken": [{"socken_namn": "Årsunda"}],
            "landskap": [{"landskap_namn": "Gästrikland"}],
        },
    },
}


def fornsok(uuid=UUID, **changes):
    record = copy.deepcopy(FORNSOK)
    record["lamning_id"] = uuid
    record.update(changes)
    return record


class ConversionTest(TestCase):
    def test_sweref_point_to_wgs84(self):
        lon, lat = kmr.to_wgs84(591948.088, 6702375.576)
        self.assertAlmostEqual(lon, 16.6711971, places=6)
        self.assertAlmostEqual(lat, 60.4471319, places=6)

    def test_feature_collection_is_rfc7946(self):
        collection = kmr.feature_collection_to_wgs84(FORNSOK["nuvarande_lage"]["geometri"])
        self.assertNotIn("crs", collection)
        self.assertEqual(collection["features"][0]["id"], "L1950:8166-1")
        lon, lat = collection["features"][1]["geometry"]["coordinates"][0][0]
        self.assertTrue(16 < lon < 17 and 60 < lat < 61)

    def test_datauttag_crs_name_is_accepted(self):
        collection = copy.deepcopy(FORNSOK["nuvarande_lage"]["geometri"])
        collection["crs"]["properties"]["name"] = "urn:ogc:def:crs:EPSG::3006"
        kmr.feature_collection_to_wgs84(collection)

    def test_unknown_crs_is_rejected(self):
        collection = copy.deepcopy(FORNSOK["nuvarande_lage"]["geometri"])
        collection["crs"]["properties"]["name"] = "EPSG:3857"
        with self.assertRaises(ValueError):
            kmr.feature_collection_to_wgs84(collection)


class IngestTest(TestCase):
    def test_ingest(self):
        lamning = kmr.ingest(fornsok(), version=5)
        self.assertEqual(lamning.title, "Område med skogsbrukslämningar (L1950:8166) Årsunda socken, Gästrikland")
        self.assertEqual(lamning.description, "Område med skogsbrukslämningar. ")
        self.assertAlmostEqual(lamning.center_lat, 60.4471319, places=6)
        self.assertEqual(lamning.raw_fornsok["nuvarande_lage"]["geometri"]["crs"]["properties"]["name"], "EPSG:3006")
        self.assertEqual(json.loads(lamning.geojson)["type"], "FeatureCollection")

    def test_is_newer(self):
        kmr.ingest(fornsok(), version=5)
        self.assertFalse(kmr.is_newer(UUID, 5))
        self.assertTrue(kmr.is_newer(UUID, 6))
        self.assertTrue(kmr.is_newer("00000000-0000-4000-8000-000000000000", 1))


def write_dump(directory, records, part_size=2):
    writer = kmr.DumpWriter(directory, harvest_started=date(2026, 12, 18), part_size=part_size)
    for record, version in records:
        writer.add(record, version=version)
    writer.finish()
    return Path(directory) / "manifest.json"


RECORDS = [
    (fornsok("10000000-0000-4000-8000-000000000001"), 1),
    (fornsok("10000000-0000-4000-8000-000000000002"), 2),
    (fornsok("10000000-0000-4000-8000-000000000003"), 3),
]


class SeedTest(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.manifest = write_dump(self.tmp.name, RECORDS)

    def tearDown(self):
        self.tmp.cleanup()

    def test_seed_from_path(self):
        call_command("kmr_seed", "--from", str(self.manifest), stdout=mock.MagicMock())
        self.assertEqual(KMRLamning.objects.count(), 3)
        self.assertEqual(KMRSeedPart.objects.count(), 2)
        self.assertEqual(kmr.get_changes_from(), date(2026, 12, 17))

    def test_seed_is_resumable(self):
        kmr.seed(str(self.manifest), log=lambda *a: None)
        KMRLamning.objects.all().delete()
        kmr.seed(str(self.manifest), log=lambda *a: None)
        self.assertEqual(KMRLamning.objects.count(), 0)  # every part was already imported

    def test_seed_does_not_overwrite_newer_versions(self):
        kmr.ingest(fornsok("10000000-0000-4000-8000-000000000001", lamningsnummer="L2000:1"), version=10)
        kmr.seed(str(self.manifest), log=lambda *a: None)
        self.assertEqual(KMRLamning.objects.get(uuid="10000000-0000-4000-8000-000000000001").lamningsnummer, "L2000:1")

    def test_seed_rejects_corrupt_part(self):
        with gzip.open(Path(self.tmp.name) / "part-000.jsonl.gz", "at") as f:
            f.write("{}\n")
        with self.assertRaises(ValueError):
            kmr.seed(str(self.manifest), log=lambda *a: None)
        self.assertEqual(KMRSeedPart.objects.count(), 0)

    def test_seed_with_limit_does_not_set_cursor(self):
        kmr.seed(str(self.manifest), limit=1, log=lambda *a: None)
        self.assertEqual(KMRLamning.objects.count(), 1)
        self.assertIsNone(kmr.get_changes_from())

    def test_seed_from_url(self):
        base = Path(self.tmp.name)

        def fake_get(url, headers=None, stream=False, timeout=None):
            response = mock.MagicMock()
            response.__enter__.return_value = response
            response.raise_for_status.return_value = None
            content = (base / url.rsplit("/", 1)[1]).read_bytes()
            if url.endswith(".json"):
                response.json.return_value = json.loads(content)
            response.iter_content.return_value = [content]
            self.assertEqual(headers, {"Authorization": "Bearer secret"})
            return response

        with mock.patch.object(kmr._session, "get", side_effect=fake_get), mock.patch.dict(
            "os.environ", {"KMR_SEED_AUTH": "Bearer secret"}
        ):
            kmr.seed("https://example.org/dump/manifest.json", log=lambda *a: None)
        self.assertEqual(KMRLamning.objects.count(), 3)

    def test_seed_refuses_plain_http(self):
        with self.assertRaises(ValueError):
            kmr.seed("http://example.org/dump/manifest.json", log=lambda *a: None)


class SyncTest(TestCase):
    def setUp(self):
        kmr.ingest(fornsok("20000000-0000-4000-8000-000000000001"), version=5)
        kmr.ingest(fornsok("20000000-0000-4000-8000-000000000002"), version=5)
        kmr.set_changes_from(date(2026, 12, 17))

    def run_sync(self, changes, fetched=None):
        fetched = fetched or {}

        def fake_fetch(uuid):
            return fetched[uuid]

        with mock.patch.object(kmr, "iter_changes", return_value=changes) as iter_changes, mock.patch.object(
            kmr, "fetch_fornsok", side_effect=fake_fetch
        ) as fetch:
            failures = kmr.sync_changes(date(2026, 12, 19), log=lambda *a: None)
        return failures, iter_changes, fetch

    def test_sync(self):
        new = fornsok("20000000-0000-4000-8000-000000000003")
        changed = fornsok("20000000-0000-4000-8000-000000000001", lamningsnummer="L2000:2")
        failures, iter_changes, fetch = self.run_sync(
            [
                {"id": "20000000-0000-4000-8000-000000000001", "version": 6, "uppdateringstyp": ["OVRIG_UPPDATERING"]},
                {"id": "20000000-0000-4000-8000-000000000002", "version": 7, "uppdateringstyp": ["UTGAR"]},
                {"id": "20000000-0000-4000-8000-000000000003", "version": 8, "uppdateringstyp": ["NY"]},
            ],
            {new["lamning_id"]: new, changed["lamning_id"]: changed},
        )
        self.assertEqual(failures, 0)
        iter_changes.assert_called_once_with(date(2026, 12, 17), date(2026, 12, 19))
        self.assertEqual(KMRLamning.objects.get(uuid="20000000-0000-4000-8000-000000000001").lamningsnummer, "L2000:2")
        self.assertEqual(KMRLamning.objects.get(uuid="20000000-0000-4000-8000-000000000002").status, "removed")
        self.assertTrue(KMRLamning.objects.filter(uuid="20000000-0000-4000-8000-000000000003").exists())
        self.assertEqual(kmr.get_changes_from(), date(2026, 12, 19))

    def test_sync_skips_known_versions(self):
        _, _, fetch = self.run_sync([{"id": "20000000-0000-4000-8000-000000000001", "version": 5, "uppdateringstyp": ["OVRIG_UPPDATERING"]}])
        fetch.assert_not_called()

    def test_failed_sync_keeps_cursor(self):
        failures, _, _ = self.run_sync([{"id": "20000000-0000-4000-8000-000000000009", "version": 9, "uppdateringstyp": ["NY"]}])
        self.assertEqual(failures, 1)
        self.assertEqual(kmr.get_changes_from(), date(2026, 12, 17))
