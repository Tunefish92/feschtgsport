# To do

Open items, newest last. Found on 2026-12-14 from one full collection run (postcode 1010, all 25 sources), a
phone audit of the web view and a read of the code. Nothing below is fixed yet.

## 1. Sources that return nothing

**Status:** open · **Reported:** 2026-12-14

**Cause (confirmed in the run log)**
- `spar`: FactFinder answers HTTP 400, "Channel 'products_lmos_at' does not exist". interspar.at answers plain
  clients with a 403 challenge page, so the new channel name can't be read from there.
- `mpreis`: Algolia answers 403, "Invalid Application-ID or API key". The key lookup on the shop page finds nothing
  and the 2024 fallback key has been revoked.
- `mueller`, `mueller-flugblatt`: 403 challenge, also with the curl_cffi fingerprint.
- `dm`: stops with HTTP 429 after 240 articles.

**Plan**
- [ ] `spar`: read the catalogue through the app API (`productsearch`), which answers; check how far paging goes
- [ ] `mpreis`: find where the shop keeps its search settings now; without a key, fail with a clear message
- [ ] `dm`: longer gap after a 429, continue with the next category instead of ending the run
- [ ] `mueller`: leave it experimental and say so in the README; no attempt to get around the challenge

**Done when** each source returns records in a live run, or reports in one clear line why it can't.

## 2. Sources that succeed but store wrong or incomplete data

**Status:** open · **Reported:** 2026-12-14

**Cause**
- `mpreis-flugblatt` (confirmed): `weeks_from_file` in `feschtgsport/sources/brochures.py` reads `KW50_2026` as
  weeks 50 to 20, so leaflets are titled "KW 50–20", run until 2027-05-26 and never expire.
- `spar-aktionen` (confirmed): all 1676 offers lack the old price. The API now sends it as `stattPrice`, and
  `savings` is 0.
- `spar-flugblatt` (confirmed): all 13 leaflets have no pages. They are iPaper flipbooks; `pages.resolve` only knows
  Publitas, PDF links and numbered images. The page HTML holds the page list and the image address.
- `hofer-flugblatt` (confirmed): the title is the raw `flipbook_kw51_26_0`, because `publicationTitle` wins over ours.
- Products printed in a leaflet: 0 for BILLA, BILLA PLUS and HOFER. BILLA's `hotspots_data.json` answered `[]` for
  the spread tested, so "Produkte" never shows in the reader. HOFER's answer was not looked at.
- `billa-aktionen`: no validity on any of 1028 offers; the one answer looked at has no `validityStart`/`validityEnd`.
- `bipa`: 12004 of 12321 articles have no unit price and none has a size. `dm`: no article has an image.

**Plan**
- [ ] A failing test with a synthetic answer for each, then the fix
- [ ] README: correct the claim that BILLA and HOFER leaflets list their products if no other source for it exists

## 3. Collector and command line

**Status:** open · **Reported:** 2026-12-14

**Cause (from reading the code, not reproduced yet)**
- `run_source` calls `flush()` again in its `except` block. If saving itself failed (locked database), the second
  error escapes and ends the whole run, against the rule that one source never stops the others.
- An exception in `cmd_schedule` ends the process; Docker restarts it and `--now` collects everything again.
- A mistyped source name next to a valid one is silently ignored; `try <unknown>` ends in a traceback.
- The request count per source includes the requests of sources running at the same time.

**Plan**
- [ ] Regression tests and fixes for the four points

## 4. Web view

**Status:** open · **Reported:** 2026-12-14

**Cause (phone audit at 360, 390 and 1280 px)**
- Layout shift 0.23 on phones (budget 0.1); images have no size; chips, tabs and the theme button are under 44 px.
- The reader shows an empty dark screen while the first page loads, and the first page sits on the right half of a
  wide screen.
- Offers start with 200 rows of one chain, with no sorting, no chain filter on first open and no way to load more.
- The 29,910 collected articles and their price history can't be seen in the web view at all, only on the command line.

**Plan**
- [ ] Fix layout shift, touch targets, loading state, cover position
- [ ] Offers: chain filter, sorting (discount, unit price), load more
- [ ] If wanted: a "Preise" view with article search across chains and a price history chart

## 5. Code quality, dependencies, Docker, docs

**Status:** open · **Reported:** 2026-12-14

- [ ] `ruff format` (30 of 43 files differ) as its own commit; docstrings on every function, class and method
- [ ] PDF.js 4.10.38 → 6.x (check the API and the worker), `actions/setup-python` v6 → v7; full `pip-audit`
- [ ] Docker: runs as root, no HEALTHCHECK, no PUID/PGID, no `.dockerignore`, CI builds the image but never starts it
- [ ] Missing: `CHANGELOG.md`, `.editorconfig`, `.gitattributes`
- [ ] README: source table and status from the real run, number of tests
