"""Render the public HTML files using private contact values."""
import json
import os
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def render():
    contacts = json.loads((ROOT / ".contacts.json").read_text())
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
    public_dsn = os.environ.get("PUBLIC_SENTRY_DSN", "")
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
    render()
