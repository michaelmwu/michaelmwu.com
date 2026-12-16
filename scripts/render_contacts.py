"""Render the public HTML files using private contact values."""
import argparse
import json
import os
import re
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def render(*, cloudflare_build=False):
    public_dsn = os.environ.get("PUBLIC_SENTRY_DSN", "")
    if cloudflare_build and os.environ.get("CF_PAGES_BRANCH", "main") != "main":
        contacts_json = (ROOT / "contacts.example.json").read_text()
        public_dsn = ""
    elif cloudflare_build:
        contacts_json = os.environ.get("SITE_CONTACTS_JSON")
        if not contacts_json:
            raise SystemExit("Missing SITE_CONTACTS_JSON build secret")
        if not re.fullmatch(r"https://[a-fA-F0-9]{32}@sentry\.travelwithmoo\.com/19", public_dsn):
            raise SystemExit("PUBLIC_SENTRY_DSN must be the browser key for Moo Sentry project 19")
    else:
        contacts_json = (ROOT / ".contacts.json").read_text()
    contacts = json.loads(contacts_json)
    fields = {}
    for key, scheme in (("whatsapp", "https"), ("taiwan", "tel"), ("us", "tel"),
                        ("japan", "tel"), ("email", "mailto")):
        url = contacts[key]["url"]
        if urlsplit(url).scheme != scheme:
            raise ValueError(f"Invalid {key} URL")
        if key == "whatsapp" and urlsplit(url).hostname != "wa.me":
            raise ValueError("Expected a WhatsApp click-to-chat link")
        fields[key + "_url"] = escape(url)
        fields[key + "_label"] = escape(contacts[key]["label"])
    fields["clicks"] = (ROOT / "public/clicks.js").read_text()
    lost = Template((ROOT / "templates/lost.html").read_text()).substitute(fields)
    home = (ROOT / "templates/home.html").read_text().replace("mailto:CONTACT_EMAIL", fields["email_url"])
    links = home.replace(
        'rel="canonical" href="https://michaelmwu.com/"',
        'rel="canonical" href="https://michaelmwu.com/links/"',
    )
    diagnostics = '<script type="module" src="/diagnostics.js"></script>' if public_dsn else ""
    for path, content in (
        ("public/lost/index.html", lost.replace("</body>", diagnostics + "</body>")),
        ("public/index.html", home.replace("</body>", diagnostics + "</body>")),
        ("public/links/index.html", links.replace("</body>", diagnostics + "</body>")),
        ("public/diagnostics-config.js", f"export default {json.dumps(public_dsn)};\n"),
    ):
        target = ROOT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        pending = target.with_suffix(".tmp")
        pending.write_text(content)
        pending.replace(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cloudflare-build", action="store_true",
                        help="Render Pages previews with sample data and require secrets on main")
    args = parser.parse_args()
    try:
        render(cloudflare_build=args.cloudflare_build)
    except (ValueError, TypeError, KeyError):
        if not args.cloudflare_build:
            raise
        raise SystemExit("Invalid SITE_CONTACTS_JSON build secret") from None
