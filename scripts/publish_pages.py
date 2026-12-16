#!/usr/bin/env python3
"""Publish the current commit of public/ to Cloudflare Pages and the zone Worker.

Runs from the repository root on a machine holding .contacts.json. Renders
public/ (including the gitignored diagnostics-config.js from
PUBLIC_SENTRY_DSN), deploys public/ to the michaelmwu-com Pages project on the
production branch, then deploys the same tree to the michaelmwu-site Worker
from wrangler.site.jsonc, and verifies the live origin serves the deployed
commit. CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID and PUBLIC_SENTRY_DSN are
required in the environment; without the DSN the render would silently strip
the consent-gated diagnostics wiring from every page.
"""
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_ENV = ("CLOUDFLARE_API_TOKEN", "PUBLIC_SENTRY_DSN")
OPTIONAL_ENV = ("CLOUDFLARE_ACCOUNT_ID",)
PAGES_PROJECT = "michaelmwu-com"
ORIGIN = "https://michaelmwu.com/"


def main():
    missing = [name for name in REQUIRED_ENV if not os.environ.get(name)]
    if missing:
        print(f"Missing required environment: {', '.join(missing)}", file=sys.stderr)
        return 2
    if not (ROOT / ".contacts.json").is_file():
        print("Missing private .contacts.json in the repository root", file=sys.stderr)
        return 2
    git = lambda *args: subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                                        text=True, check=True).stdout.strip()
    commit = git("rev-parse", "--short", "HEAD")
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    full = git("rev-parse", "HEAD")

    print(f"Rendering public/ at {commit} ({branch})")
    subprocess.run([sys.executable, ROOT / "scripts" / "render_contacts.py"], check=True)

    env = {**os.environ}
    account = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    pages_args = ["npx", "-y", "wrangler@4.90.0", "pages", "deploy", "public",
                  f"--project-name={PAGES_PROJECT}", f"--branch={branch}",
                  f"--commit-hash={full}"]
    if account:
        pages_args.append(f"--account-id={account}")
    print(f"Deploying public/ to Pages project {PAGES_PROJECT} (branch {branch})")
    subprocess.run(pages_args, cwd=ROOT, env=env, check=True)

    print("Deploying michaelmwu-site Worker from wrangler.site.jsonc")
    subprocess.run(["npx", "-y", "wrangler@4.90.0", "deploy",
                    "--config", "wrangler.site.jsonc"], cwd=ROOT, env=env, check=True)

    marker = f"deployed={commit}"
    print(f"Verifying live origin serves this commit ({marker})")
    for attempt in range(6):
        time.sleep(10)
        request = urllib.request.Request(
            ORIGIN + "?" + marker, headers={"Cache-Control": "no-cache"})
        try:
            body = urllib.request.urlopen(request, timeout=30).read()
        except OSError as error:
            print(f"  attempt {attempt + 1}: {error}")
            continue
        rendered = (ROOT / "public" / "index.html").read_bytes()
        if body == rendered:
            print("Live origin verified: serving the deployed render.")
            return 0
        print(f"  attempt {attempt + 1}: origin differs from the deployed render")
    print("Live origin did not converge to the deployed render.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())