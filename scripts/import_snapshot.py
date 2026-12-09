"""Build the homepage from Chrome's Save Page, Complete ZIP."""
import argparse
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
import re
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen
from xml.etree import ElementTree as ET
from zipfile import ZipFile

PUBLIC = Path(__file__).resolve().parents[1] / "public"
PROFILE = "https://beacons.ai/michaelmwu"
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


class Document(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.root = ET.Element("document")
        self.stack = [self.root]
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        node = ET.SubElement(self.stack[-1], tag, dict(attrs))
        if tag not in VOID:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        node = self.stack[-1]
        if len(node):
            node[-1].tail = (node[-1].tail or "") + data
        else:
            node.text = (node.text or "") + data


def phrase(node):
    if node is None:
        raise ValueError("Expected profile content is missing")
    return escape(" ".join("".join(node.itertext()).split()))


def link(url, label, body, kind):
    if urlsplit(url).scheme not in {"https", "http", "mailto"} or not label:
        raise ValueError("Missing link label or unsupported destination")
    ident = sha256(url.split("#")[0].encode()).hexdigest()[:16]
    return (f'<a class="{kind}" href="{escape(url)}" aria-label="{escape(label)}" '
            f'data-link-id="{ident}">{body}</a>')


def icon(svg):
    # Retain geometry only, never event handlers or external SVG references.
    result = ET.Element("svg", {"viewBox": svg.get("viewbox", "0 0 24 24"),
                                "aria-hidden": "true", "fill": "currentColor"})
    for path in svg.iter("path"):
        ET.SubElement(result, "path", {"d": path.attrib["d"]})
    return ET.tostring(result, encoding="unicode")


def build(archive, stage, fetch, *, collect=None, archive_only=False):
    docs = [n for n in archive.namelist() if n.endswith(".html") and "__MACOSX/" not in n]
    if len(docs) != 1:
        raise ValueError("Expected one saved HTML page")
    root = Document(archive.read(docs[0]).decode()).root
    page = root.find('.//*[@aria-label="profile page"]')
    if page is None:
        raise ValueError("Missing rendered profile")

    def image(src, *, product=False):
        url = urlsplit(src)
        if url.scheme:
            if url.scheme != "https" or url.hostname not in {"cdn.beacons.ai", "images.unsplash.com"}:
                raise ValueError("Unsupported image host")
            digest = sha256(src.encode()).hexdigest()
            member = f"remote/{digest}"
            cached = PUBLIC / "assets" / ("offer-" + digest[:16] + ".jpg")
            if member in archive.NameToInfo:
                data = archive.read(member)
            elif not archive_only and cached.is_file():
                data = cached.read_bytes()
            elif fetch and not archive_only:
                with urlopen(src, timeout=30) as response:
                    data = response.read()
            else:
                raise ValueError("Missing remote artwork in archive: " + url.path)
        else:
            member = str(PurePosixPath(docs[0]).parent / unquote(url.path))
            if PurePosixPath(member).is_absolute() or ".." in PurePosixPath(member).parts:
                raise ValueError("Unsafe image path in snapshot")
            data = archive.read(member)
        if data.startswith(b"\xff\xd8\xff"):
            ext = ".jpg"
        elif data.startswith(b"\x89PNG\r\n\x1a\n"):
            ext = ".png"
        elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            ext = ".webp"
        else:
            raise ValueError("Expected a JPEG, PNG or WebP image")
        if collect is not None:
            collect(member, data)
        if url.scheme and ext == ".jpg" and product:
            filename = "offer-" + digest[:16] + ext
        else:
            filename = "profile-" + sha256(data).hexdigest()[:16] + ext
        (stage / filename).write_bytes(data)
        return "/assets/" + filename

    header = page.find('.//*[@data-profile-header]')
    name = phrase(header.find(".//h1"))
    bio = phrase(header.find('.//*[@class="mt-1 px-8"]/div'))
    portrait = image(header.find('.//img[@alt="profile"]').attrib["src"])
    socials, rows, offers = [], [], []
    for anchor in page.iter("a"):
        url = anchor.attrib["href"]
        destination = urlsplit(url)
        if destination.hostname == "beacons.ai" and destination.path.rstrip("/") == "/signup":
            continue
        label = anchor.get("aria-label") or urlsplit(url).hostname
        if anchor in header.iter("a"):
            if label == "email":
                url = "mailto:CONTACT_EMAIL"
            socials.append(link(url, label, icon(anchor.find("svg")), "social"))
        elif "MuiButton-contained" in anchor.get("class", ""):
            title = phrase(anchor.find('.//*[@class="text-lg-normal"]'))
            desc = phrase(anchor.find('.//*[@class="text-sm-normal"]'))
            img = anchor.find(".//img")
            thumb = f'<img alt="" src="{image(img.attrib["src"])}">' if img is not None else ""
            if img is None and anchor.find(".//svg") is not None:
                thumb = icon(anchor.find(".//svg"))
            rows.append(link(url, label, f'{thumb}<span>{title}<small>{desc}</small></span>', "project"))
        elif urlsplit(url).hostname == "shop.beacons.ai":
            title, duration, price, action = [escape(x.strip()) for x in anchor.itertext() if x.strip()]
            style = anchor.find('.//*[@role="figure"]').attrib["style"]
            src = re.search(r'url\((.*?)\)', style)[1].strip('"\'')
            dest = url.split("?")[0]
            offers.append(link(dest, label.removeprefix("Store item LIB card - "),
                               f'<img src="{image(src, product=True)}" alt=""><span><strong>{title}</strong>'
                               f'<small>{duration}</small><b>{price}</b><em>{action}</em></span>', "offer"))
        elif urlsplit(url).hostname != "account.beacons.ai":
            raise ValueError(f"Unrecognized link block: {label}")
    if not all((socials, rows, offers)):
        raise ValueError("The export is missing social, project or shop links")
    subscribe = link(PROFILE + "#:~:text=Subscribe%20to%20michaelmwu", "Subscribe on Beacons",
                     "Subscribe on Beacons", "subscribe")
    section = phrase(page.find('.//*[@data-bx-part="block-title"]'))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>@michaelmwu | {name}</title><meta name="description" content="{bio}">
<link rel="canonical" href="https://michaelmwu.com/"><link rel="stylesheet" href="/site.css">
<script defer src="/clicks.js"></script></head><body style="--portrait:url('{portrait}')">
<main><header><div class="banner"></div><a class="top" href="#subscribe">Subscribe</a>
<img class="portrait" src="{portrait}" alt=""><h1>{name}</h1><p>{bio}</p>
<nav aria-label="Social links">{''.join(socials)}</nav></header>
<section class="projects" aria-label="Links">{chr(10).join(rows)}</section>
<section id="subscribe" aria-labelledby="subscribe-title"><h2 id="subscribe-title">Subscribe to {name}</h2>
<p>Get occasional updates by email.</p><div id="53048c78-9d09-4f28-b999-31942e0a9c16" data-beacons-email-form></div>
<script defer src="/subscribe.js"></script>{subscribe}</section>
<dialog id="subscribe-dialog" aria-labelledby="subscribe-title"><button type="button" aria-label="Close signup" autofocus>×</button>
<img class="dialog-portrait" src="{portrait}" alt="" width="80" height="80"></dialog>
<section class="shop"><h2>{section}</h2>{chr(10).join(offers)}</section>
</main></body></html>
"""


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("zip", type=Path)
    cli.add_argument("--fetch-images", action="store_true", help="Download new referenced product artwork")
    cli.add_argument("--allow-removals", action="store_true", help="Accept intentional link removals")
    args = cli.parse_args()
    index = PUBLIC.parent / "templates" / "home.html"
    with TemporaryDirectory(dir=PUBLIC.parent) as tmp, ZipFile(args.zip) as archive:
        stage = Path(tmp)
        html = build(archive, stage, args.fetch_images)
        def ids(text):
            return set(re.findall(r'data-link-id="([^"]+)"', text))
        if index.exists() and ids(index.read_text()) - ids(html) and not args.allow_removals:
            cli.error("Links disappeared. Inspect the export or use --allow-removals for intentional edits")
        for asset in stage.iterdir():
            asset.replace(PUBLIC / "assets" / asset.name)
        (stage / "index.html").write_text(html)
        (stage / "index.html").replace(index)
    from render_contacts import render
    render()


if __name__ == "__main__":
    main()
