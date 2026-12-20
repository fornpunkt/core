"""Local copy of RAÄ:s KMR lamningar.

Content comes from the Fornsök API, changes are detected using RAÄ:s datauttag API
and a database can be seeded from a dump (a manifest plus gzipped JSONL parts),
read from a local path or a URL.
"""

import copy
import gzip
import hashlib
import json
import os
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urljoin

import requests
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from pyproj import Transformer

from .models import KMRLamning, KMRSeedPart, KMRSyncState
from .utilities import create_meta_description, fix_raa_record_description, is_possible_raa_id, raa_lamning_title

FORNSOK_URL = "https://app.raa.se/open/fornsok/api/lamning/lamning/{uuid}"
DATAUTTAG_URL = "https://pub.raa.se/datauttag/lamningar"
USER_AGENT = "FornPunkt KMR sync (https://fornpunkt.se)"
DUMP_FORMAT_VERSION = 1
CHANGES_FROM_KEY = "changes_from"

_sweref_to_wgs84 = Transformer.from_crs("EPSG:3006", "EPSG:4326", always_xy=True)
_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT


class RecordNotFound(Exception):
    pass


def _get(url, attempts=3, **kwargs):
    """GET with retries on connection errors and 5xx responses."""
    for attempt in range(attempts):
        try:
            response = _session.get(url, timeout=120, **kwargs)
            if response.status_code < 500:
                return response
        except requests.RequestException:
            if attempt == attempts - 1:
                raise
        time.sleep(2**attempt)
    response.raise_for_status()
    return response


# geodata

def to_wgs84(x, y):
    lon, lat = _sweref_to_wgs84.transform(x, y)
    return round(lon, 7), round(lat, 7)


def _transform_coordinates(coordinates):
    if isinstance(coordinates[0], (int, float)):
        return list(to_wgs84(coordinates[0], coordinates[1]))
    return [_transform_coordinates(c) for c in coordinates]


def feature_collection_to_wgs84(collection: dict) -> dict:
    """Converts a SWEREF99 TM FeatureCollection from RAÄ to RFC 7946 GeoJSON (no crs member)."""
    crs = (collection.get("crs") or {}).get("properties", {}).get("name", "")
    if not crs.endswith("3006"):
        raise ValueError(f"Unexpected CRS: {crs!r}")

    features = []
    for feature in collection.get("features", []):
        geometry = feature["geometry"]
        features.append(
            {
                "type": "Feature",
                "id": feature.get("id"),
                "geometry": {"type": geometry["type"], "coordinates": _transform_coordinates(geometry["coordinates"])},
                "properties": feature.get("properties") or {},
            }
        )
    return {"type": "FeatureCollection", "features": features}


# ingest

def ingest(fornsok: dict, version=None) -> KMRLamning:
    """Creates or replaces the local copy of a lamning from a Fornsök response."""
    lage = fornsok["nuvarande_lage"]
    center_lon = center_lat = None
    if lage.get("centrum"):
        center_lon, center_lat = to_wgs84(lage["centrum"]["ost"], lage["centrum"]["nord"])

    defaults = {
        "lamningsnummer": fornsok["lamningsnummer"],
        "raa_nummer": (fornsok.get("legacy") or {}).get("raa_nummer") or "",
        "lamningstyp_id": fornsok.get("lamningstyp_id"),
        "status": "active",
        "title": raa_lamning_title(fornsok),
        "description": fix_raa_record_description(fornsok.get("beskrivning") or ""),
        "geojson": json.dumps(feature_collection_to_wgs84(lage["geometri"])),
        "center_lat": center_lat,
        "center_lon": center_lon,
        "raw_fornsok": fornsok,
        "fetched_time": timezone.now(),
    }
    if version is not None:
        defaults["version"] = version

    lamning, _ = KMRLamning.objects.update_or_create(uuid=fornsok["lamning_id"], defaults=defaults)
    return lamning


def is_newer(uuid, version) -> bool:
    """False if the stored copy already has the given version or a later one."""
    if version is None:
        return True
    stored = KMRLamning.objects.filter(uuid=uuid).values_list("version", flat=True).first()
    return stored is None or stored < version


# lookups

def get_lamning(uuid):
    """Returns the local copy of an active lamning. Lamningar not yet synced are fetched from Fornsök
    and stored. Returns None if the lamning does not exist, raises if Fornsök can't be reached."""
    if not is_possible_raa_id(uuid):
        return None
    lamning = KMRLamning.objects.filter(uuid=uuid).first()
    if lamning is None:
        try:
            lamning = ingest(fetch_fornsok(uuid))
        except RecordNotFound:
            return None
    return lamning if lamning.status == "active" else None


def find_by_number(number):
    """Finds an active lamning by its lamningsnummer (L1950:8166) or RAÄ-nummer (Årsunda 670)."""
    matches = KMRLamning.objects.filter(status="active").filter(Q(lamningsnummer=number) | Q(raa_nummer=number))[:2]
    return matches[0] if len(matches) == 1 else None


def view_context(lamning: KMRLamning) -> dict:
    """Context for templates and feeds, in the format previously built from a live Fornsök response."""
    raa_data = copy.deepcopy(lamning.raw_fornsok)
    raa_data["beskrivning"] = lamning.description
    return {
        "object": raa_data,
        "geojson": lamning.geojson,
        "description": create_meta_description(lamning.description),
        "author": raa_data.get("publicerad_av_organisation"),
        "uuid": str(lamning.uuid),
        "title": lamning.title,
    }


# RAÄ APIs

def fetch_fornsok(uuid) -> dict:
    response = _get(FORNSOK_URL.format(uuid=uuid))
    if response.status_code == 404:
        raise RecordNotFound(uuid)
    response.raise_for_status()
    return response.json()


def iter_changes(from_date: date, to_date: date, page_size=10000):
    """Yields datauttag records for lamningar changed within the period (inclusive)."""
    page = 0
    while True:
        response = _get(
            DATAUTTAG_URL,
            params={"from": from_date.isoformat(), "to": to_date.isoformat(), "page": page, "size": page_size, "sort": "id"},
        )
        response.raise_for_status()
        data = response.json()
        yield from data["content"]
        if data["last"]:
            return
        page += 1


def get_changes_from():
    state = KMRSyncState.objects.filter(key=CHANGES_FROM_KEY).first()
    return date.fromisoformat(state.value) if state else None


def set_changes_from(value: date):
    KMRSyncState.objects.update_or_create(key=CHANGES_FROM_KEY, defaults={"value": value.isoformat()})


def sync_changes(to_date: date, log=print) -> int:
    """Applies all changes up to to_date and returns the number of failures.

    The cursor only advances when every change was applied; re-runs are cheap as
    already applied versions are skipped.
    """
    from_date = get_changes_from()
    if from_date is None:
        raise RuntimeError("No sync cursor, seed the database first.")
    if from_date > to_date:
        return 0

    failures = 0
    for change in list(iter_changes(from_date, to_date)):
        uuid, version = change["id"], change.get("version")
        try:
            if "UTGAR" in (change.get("uppdateringstyp") or []):
                KMRLamning.objects.filter(uuid=uuid).update(status="removed", version=version)
            elif is_newer(uuid, version):
                ingest(fetch_fornsok(uuid), version=version)
        except Exception as e:  # noqa: BLE001 - one bad record should not stop the sync
            failures += 1
            log(f"Failed to sync {uuid}: {e!r}")

    if not failures:
        # overlap one day, data for a day is published by RAÄ during the following night
        set_changes_from(to_date)
    return failures


# dumps

class DumpWriter:
    """Writes a dump: part-NNN.jsonl.gz files and a manifest.json, which is rewritten after each part."""

    def __init__(self, directory, harvest_started: date, part_size=50000):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.part_size = part_size
        manifest_path = self.directory / "manifest.json"
        if manifest_path.exists():
            self.manifest = json.loads(manifest_path.read_text())
        else:
            self.manifest = {
                "format_version": DUMP_FORMAT_VERSION,
                "dump_id": harvest_started.isoformat(),
                "harvest_started": harvest_started.isoformat(),
                "harvest_finished": None,
                "count": 0,
                "parts": [],
            }
        self._buffer = []

    def done_uuids(self) -> set:
        uuids = set()
        for part in self.manifest["parts"]:
            with gzip.open(self.directory / part["name"], "rt", encoding="utf-8") as f:
                uuids.update(json.loads(line)["uuid"] for line in f)
        return uuids

    def add(self, fornsok: dict, version=None):
        self._buffer.append(
            {"uuid": fornsok["lamning_id"], "version": version, "fetched_at": timezone.now().isoformat(), "fornsok": fornsok}
        )
        if len(self._buffer) >= self.part_size:
            self.flush()

    def flush(self):
        if not self._buffer:
            return
        name = f"part-{len(self.manifest['parts']):03d}.jsonl.gz"
        path = self.directory / name
        tmp = path.with_suffix(".tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as f:
            for record in self._buffer:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        tmp.rename(path)
        self.manifest["parts"].append(
            {"name": name, "sha256": _sha256(path), "bytes": path.stat().st_size, "count": len(self._buffer)}
        )
        self.manifest["count"] += len(self._buffer)
        self._buffer = []
        self._write_manifest()

    def finish(self):
        self.flush()
        self.manifest["harvest_finished"] = date.today().isoformat()
        self._write_manifest()

    def _write_manifest(self):
        (self.directory / "manifest.json").write_text(json.dumps(self.manifest, indent=2))


def _sha256(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_url(source: str) -> bool:
    return source.startswith(("http://", "https://"))


def _auth_headers():
    # e.g. "Bearer <token>", read from the environment to keep it out of logs and shell history
    auth = os.environ.get("KMR_SEED_AUTH")
    return {"Authorization": auth} if auth else {}


def _download(url, expected_bytes, destination):
    if not url.startswith("https://"):
        raise ValueError("Seed files must be fetched over HTTPS.")
    with _session.get(url, headers=_auth_headers(), stream=True, timeout=120) as response:
        response.raise_for_status()
        written = 0
        with open(destination, "wb") as f:
            for chunk in response.iter_content(1 << 20):
                written += len(chunk)
                if written > expected_bytes:
                    raise ValueError(f"{url} is larger than stated in the manifest.")
                f.write(chunk)


def load_manifest(source: str) -> dict:
    if _is_url(source):
        if not source.startswith("https://"):
            raise ValueError("Seed files must be fetched over HTTPS.")
        response = _session.get(source, headers=_auth_headers(), timeout=60)
        response.raise_for_status()
        manifest = response.json()
    else:
        manifest = json.loads(Path(source).read_text())
    if manifest.get("format_version") != DUMP_FORMAT_VERSION:
        raise ValueError(f"Unsupported dump format: {manifest.get('format_version')!r}")
    return manifest


def _verified_part(source: str, part: dict, tmp_dir: str, attempts=3) -> Path:
    """Returns a local path to a part whose checksum matches the manifest."""
    if not _is_url(source):
        path = Path(source).parent / part["name"]
        if _sha256(path) != part["sha256"]:
            raise ValueError(f"Checksum mismatch for {path}")
        return path

    url = urljoin(source, part["name"])
    path = Path(tmp_dir) / part["name"]
    for attempt in range(attempts):
        try:
            _download(url, part["bytes"], path)
            if _sha256(path) == part["sha256"]:
                return path
        except requests.RequestException:
            pass
        if attempt < attempts - 1:
            time.sleep(2**attempt)
    raise ValueError(f"Could not download a valid copy of {url}")


def seed(source: str, limit=None, batch_size=1000, log=print) -> int:
    """Imports a dump from a manifest path or URL. Already imported parts are skipped."""
    manifest = load_manifest(source)
    dump_id = manifest["dump_id"]
    imported = 0

    with tempfile.TemporaryDirectory() as tmp_dir:
        for part in manifest["parts"]:
            if KMRSeedPart.objects.filter(dump_id=dump_id, name=part["name"]).exists():
                log(f"Skipping {part['name']}, already imported.")
                continue

            path = _verified_part(source, part, tmp_dir)
            with gzip.open(path, "rt", encoding="utf-8") as f:
                batch = []
                for line in f:
                    batch.append(json.loads(line))
                    if len(batch) >= batch_size:
                        imported += _import_batch(batch)
                        batch = []
                    if limit and imported + len(batch) >= limit:
                        break
                imported += _import_batch(batch)

            if limit and imported >= limit:
                log(f"Stopped after {imported} records (limit), {part['name']} is not marked as imported.")
                break

            KMRSeedPart.objects.create(dump_id=dump_id, name=part["name"], sha256=part["sha256"])
            if _is_url(source):
                path.unlink()
            log(f"Imported {part['name']} ({part['count']} records).")
        else:
            # changes made while the harvest ran are picked up by the next sync
            changes_from = date.fromisoformat(manifest["harvest_started"]) - timedelta(days=1)
            current = get_changes_from()
            if current is None or current < changes_from:
                set_changes_from(changes_from)

    return imported


def _import_batch(batch) -> int:
    with transaction.atomic():
        for record in batch:
            if is_newer(record["uuid"], record.get("version")):
                ingest(record["fornsok"], version=record.get("version"))
    return len(batch)
