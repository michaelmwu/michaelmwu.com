# michaelmwu.com

A static copy of Michael Wu’s Beacons profile and a lost-item contact page at `/lost`. Purchases, booking and subscriber signup take place on Beacons.

Use `https://michaelmwu.com/links` on QR codes. The links page and the current homepage use the same Beacons snapshot, so one import updates both.

## Local setup

Copy `contacts.example.json` to `.contacts.json`, fill in the private contact labels and destinations, and run `python3 scripts/render_contacts.py`. The contact file and rendered HTML files stay outside Git. Only the rendered `public/` directory is deployed. Back up the real contact file privately.

## Refresh the homepage

1. Open the published Beacons profile in Chrome. Scroll through the product cards and save the page as **Webpage, Complete**. ZIP the HTML file together with its companion assets directory.
2. From this repository run `python3 scripts/import_snapshot.py /path/to/Archive.zip`. Python 3.9+ is required. For new product artwork referenced remotely in the saved page, add `--fetch-images`. Previously imported artwork is available offline.
3. Review the changed links, artwork and prices with `git diff` and in a preview. Changing a destination or deliberately removing a link requires `--allow-removals`. An invalid snapshot fails before replacing the homepage. Keep the original ZIP outside Git.
4. Commit the refreshed homepage template and assets. The importer targets the social, link, subscription and store blocks in this profile. Check the layout after Beacons format or theme changes.

## Cloudflare Pages

The Pages project is `michaelmwu-com`. Publish the `public` directory with Wrangler and credentials scoped for Pages. For a preview run `wrangler pages deploy public --project-name michaelmwu-com --branch preview`. After checking the preview, publish the same commit with `--branch main`.

### GitHub deployment for the apex Worker

Connect the existing `michaelmwu-site` Worker to this repository in **Settings → Builds**. Select `main` as the production branch, use the repository root, and disable branch builds and previews.

- Build command `python3 scripts/render_contacts.py --cloudflare-build`
- Deploy command `npx --yes wrangler@4.90.0 deploy --config wrangler.site.jsonc`
- Production build secrets `SITE_CONTACTS_JSON` containing the private contact configuration and `PUBLIC_SENTRY_DSN` for `michaelmwu-com-web` (project 19)

The build stops if production configuration is missing or the Sentry key targets a different project. Keep both values in **Build variables and secrets**. The separate `michaelmwu-com` Pages project uses Direct Upload for previews and needs its existing upload path.

### Automatic publish

`scripts/publish_pages.py` renders `public/` from `.contacts.json` plus `PUBLIC_SENTRY_DSN` and publishes the same tree to the `michaelmwu-com` Pages project and the `michaelmwu-site` Worker, then verifies the live origin serves the fresh render. It needs `CLOUDFLARE_API_TOKEN` (Pages + Workers deploy scope) and `PUBLIC_SENTRY_DSN` in the environment; `CLOUDFLARE_ACCOUNT_ID` is optional when the token covers one account. The token must never be written into the repository, the rendered files or logs — request it from the operator per run through the Paseo secrets integration instead of persisting it anywhere.

The render always regenerates the gitignored `public/diagnostics-config.js`, so deploys can only run from a checkout holding `.contacts.json` — the same machine as the Beacons refresher. Git-integrated Pages builds cannot publish this repo: `public/index.html` is gitignored and every HTML page is rendered with private contact values before publishing.

The outbound click listener calls Cloudflare Zaraz on domains where Zaraz is enabled. Configure a Zaraz trigger for the event name `outbound_click` and an analytics tool action that forwards `link_id`, `link_label`, and `page_path`. Group events by link ID in the destination. Link IDs stay stable across label and order changes. A regular anchor handles navigation, including when JavaScript is disabled.

The homepage loads the Beacons audience embed for inline signup. The hosted signup link remains available if the embed fails to render. Update contacts in `.contacts.json` and rerun the render command.

## Protecting the contact page

The contact links are public on the deployed page. The site requests that search engines omit `/lost`. A Cloudflare zone rule can reduce repeated scraping. Scope a rate limit to the paths `/lost` and `/lost/`, with an initial threshold of 10 requests from one IP in 10 seconds and a 10-second block. Review Security Events to tune it. This rule requires zone WAF access. The separate Pages preview hostname has its own exposure, so restrict preview deployments with Cloudflare Access when the production domain is active.

For apex production, assign the same static build to the `michaelmwu-site` Worker on the existing `michaelmwu.com/*` zone route. Publish it with `wrangler deploy --config wrangler.site.jsonc` after checking the Pages preview. At cutover, limit the Beacons redirect to the www and bio hosts.

To verify a saved export before importing it, run `python3 scripts/refresher/refresh_beacons.py --source /path/to/Archive.zip --dry-run`. This packages the HTML and its referenced artwork in scratch storage and rebuilds it using only archive contents. Omit `--dry-run` to retain the verified ZIP in `snapshots/`. For a saved HTML document with absolute image URLs, pass `--fetch-images` to download missing artwork. Without `--source`, the refresher tries a standard HTTPS request and reports an access denial if Beacons blocks it.

## Optional browser diagnostics

Set `PUBLIC_SENTRY_DSN` through project deployment configuration before running `python3 scripts/render_contacts.py`. The public client key belongs to the `michaelmwu-com-web` project on `https://sentry.travelwithmoo.com`. The renderer regenerates the ignored browser configuration on each build. With no key, the rendered pages load no diagnostics code. Configure the key only for the apex Worker build. The client also checks the exact origin before offering diagnostics. This static site has no server runtime and does not use `SENTRY_DSN`.

Visitors can opt in or withdraw using **Error diagnostics** at the bottom of each page. Global Privacy Control disables capture. The reporter sends one event of each type per page load, using only a fixed error category, a timestamp, and a random event ID. Stored Sentry events exclude client IP, location, and request headers and are retained for 30 days. The consent control discloses that restricted operational logs may contain IP address, path, time, status, and browser user agent. The browser uses the [Sentry Envelope protocol](https://develop.sentry.dev/sdk/foundations/envelopes/).
