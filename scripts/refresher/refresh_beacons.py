#!/usr/bin/env python3
"""Package a Beacons profile and verify the resulting ZIP with the offline importer."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import urlopen
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from import_snapshot import PROFILE, build


def write_snapshot(source, target, *, engine, stage, fetch_images):
    docs = [n for n in source.namelist() if n.endswith(".html") and "__MACOSX/" not in n]
    if len(docs) != 1:
        raise ValueError("Expected one rendered profile HTML file")
    page = source.read(docs[0])
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as out:
        out.writestr(docs[0], page)

        def collect(member, data):
            if member not in out.NameToInfo:
                out.writestr(member, data)

        expected = build(source, stage, fetch_images, collect=collect)
        out.writestr("__realtime.json", json.dumps({
            "source": PROFILE, "engine": engine,
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "content_sha256": sha256(page).hexdigest(),
        }))

    with ZipFile(target) as archive, TemporaryDirectory() as verify:
        actual = build(archive, Path(verify), False, archive_only=True)
        if actual != expected:
            raise ValueError("Offline snapshot differs from the input build")
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Chrome complete-page ZIP or saved HTML with absolute image URLs")
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--fetch-images", action="store_true", help="Allow downloading missing artwork for a saved source")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("snapshots"))
    args = parser.parse_args()
    if not args.dry_run:
        args.out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=None if args.dry_run else args.out) as tmp:
        stage = Path(tmp)
        if args.source and args.source.suffix.lower() == ".zip":
            source = args.source
        else:
            if args.source:
                page = args.source.read_bytes()
            else:
                with urlopen(PROFILE, timeout=args.timeout) as response:
                    page = response.read(2 * 1024 * 1024 + 1)
                if len(page) > 2 * 1024 * 1024:
                    raise ValueError("Live profile exceeded 2 MiB")
            source = BytesIO()
            with ZipFile(source, "w") as archive:
                archive.writestr("profile.html", page)

        target = stage / "snapshot.zip"
        with ZipFile(source) as archive:
            html = write_snapshot(archive, target, stage=stage,
                                  engine="saved" if args.source else "http",
                                  fetch_images=args.fetch_images or not args.source)
        baseline = Path(__file__).resolve().parents[2] / "templates/home.html"
        print("Offline rebuild passed.", "Homepage unchanged." if html == baseline.read_text() else "Homepage changed.")
        if not args.dry_run:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            print(target.replace(args.out / f"beacons_{stamp}.zip"))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except HTTPError as error:
        print(f"HTTP {error.code} loading {error.url}. A saved complete-page ZIP can be used with --source.", file=sys.stderr)
        sys.exit(3 if error.code in (403, 429) else 1)
    except (OSError, KeyError, ValueError, AttributeError, BadZipFile) as error:
        print(f"Snapshot rejected: {error}", file=sys.stderr)
        sys.exit(2)
