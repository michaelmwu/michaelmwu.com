#!/usr/bin/env python3
"""Fetch the Beacons profile with a stealth browser and package a verified snapshot ZIP.

The profile HTML route is Cloudflare WAF fingerprint-blocked for stock
clients from this network (curl, urllib, headless Chromium all 403);
camoufox (stealth Firefox) and botasaurus (system Chrome + Google
referrer) both pass. The image CDN is unblocked and stays on urlopen.
"""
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

BLOCK_MARKERS = ("attention required", "you have been blocked", "just a moment")


def _fetch_camoufox(url, timeout_s):
    from camoufox.sync_api import Camoufox

    with Camoufox(headless=True, humanize=True, geoip=True) as browser:
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.goto(url, wait_until="networkidle", timeout=timeout_s * 1000)
        page.wait_for_timeout(3000)  # let late SPA hydration settle
        return page.content()


def _fetch_botasaurus(url, timeout_s):
    from botasaurus.browser import browser, Driver

    box = {}

    @browser(headless=True)
    def _grab(driver: Driver, data):
        driver.google_get(url)
        box["html"] = driver.page_html

    _grab()
    if not isinstance(box.get("html"), str):
        raise RuntimeError("botasaurus returned no document")
    return box["html"]
def stealth_fetch(url, *, timeout_s=60, attempts=2, engine="camoufox"):
    """Return the profile HTML as bytes, or raise HTTPError(403) if all engines are blocked.

    A capture only counts when the SPA has actually rendered the profile:
    `aria-label="profile page"` is the importer's contract node, and its
    absence means we raced hydration (transient) or got a WAF page. Both
    are retryable; empty engines are not.
    """
    order = {"camoufox": (_fetch_camoufox, _fetch_botasaurus),
             "botasaurus": (_fetch_botasaurus, _fetch_camoufox),
             "urllib": (lambda url, t: None,)}[engine]
    last = None
    for fetch in order:
        for attempt in range(max(1, attempts)):
            try:
                html = fetch(url, timeout_s)
            except ImportError as e:
                last = e
                break  # engine not installed; next engine
            except Exception as e:
                last = e
                continue
            low = html.lower()
            if any(m in low for m in BLOCK_MARKERS):
                last = "WAF interstitial instead of profile"
                continue
            if 'aria-label="profile page"' not in low:
                last = "profile node not rendered yet (hydration race)"
                continue
            return html.encode()
    raise HTTPError(url, 403, f"stealth fetch failed ({last})", None, None)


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
    parser.add_argument("--source", type=Path,
                        help="Chrome complete-page ZIP or saved HTML with absolute image URLs")
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--attempts", type=int, default=2,
                        help="stealth fetch attempts per engine before falling back (default 2)")
    parser.add_argument("--engine", choices=("camoufox", "botasaurus", "urllib"),
                        default="camoufox", help="primary stealth engine (default camoufox)")
    parser.add_argument("--fetch-images", action="store_true",
                        help="Allow downloading missing artwork for a saved source")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("snapshots"))
    args = parser.parse_args()
    if not args.dry_run:
        args.out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=None if args.dry_run else args.out) as tmp:
        stage = Path(tmp)
        if args.source and args.source.suffix.lower() == ".zip":
            engine = "saved"
            source = args.source
        else:
            if args.source:
                page = args.source.read_bytes()
                engine = "saved"
            else:
                page = stealth_fetch(PROFILE, timeout_s=args.timeout,
                                     attempts=args.attempts, engine=args.engine)
                engine = "stealth"
            if len(page) > 2 * 1024 * 1024:
                raise ValueError("Live profile exceeded 2 MiB")
            source = BytesIO()
            with ZipFile(source, "w") as archive:
                archive.writestr("profile.html", page)

        target = stage / "snapshot.zip"
        with ZipFile(source) as archive:
            html = write_snapshot(archive, target, stage=stage, engine=engine,
                                  fetch_images=args.fetch_images or not args.source)
        baseline = Path(__file__).resolve().parents[2] / "templates/home.html"
        print("Offline rebuild passed.",
              "Homepage unchanged." if html == baseline.read_text() else "Homepage changed.")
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