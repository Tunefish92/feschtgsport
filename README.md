# Feschtgsport

[![Buy me a coffee](https://img.shields.io/badge/Buy_me_a_coffee-PayPal-0070ba?style=for-the-badge&logo=paypal&logoColor=white)](https://paypal.me/tunefish92)

Collects Austrian supermarket and drugstore prices, promotions and leaflets
(Aktionsblätter) from the chains' **unofficial** APIs, keeps a price history
for every article, and shows every current leaflet in a web view where it
opens in a modal and turns page by page like paper. Each API is its own
source module, so when one chain changes its shop and a source breaks,
everything else keeps running.

## The web view

`feschtgsport serve` (or the `web` service in Docker) opens on port 8080:

- **Flugblätter**: every current and upcoming leaflet as a cover, filterable
  by chain. A click opens it full screen with a page-turn effect
  ([StPageFlip](https://github.com/Nodlik/StPageFlip)): two pages side by side on
  a wide screen, one on a phone, swipe or arrow keys to turn. Leaflets that only
  exist as PDF (Müller) are drawn page by page with PDF.js. Where the leaflet
  lists its products (BILLA, BILLA PLUS, HOFER), "Produkte" shows them with prices.
- **Aktionen**: search all current offers from every source.
- Light and dark mode, fonts and scripts served locally (no Google Fonts, no CDN).

A leaflet can be linked directly: `/#billa-flugblatt/billa_fb_kw51_2026_kaernten`.

## Sources

`python -m feschtgsport sources` prints this list.

### Catalogue: the assortment with today's price (builds the price history)

| Source | Chain | Endpoint | Status |
|---|---|---|---|
| `billa` | BILLA, BILLA PLUS (one online shop) | `shop.billa.at/api/product-discovery` | stable |
| `penny` | PENNY | `www.penny.at/api/product-discovery` (same REWE platform) | experimental |
| `spar` | SPAR, EUROSPAR, INTERSPAR | `search-spar.spar-ics.com/fact-finder` | stable |
| `hofer` | HOFER | `asl.api.hofer.at/commerce/v3/product-search` (HOFER app API) | stable |
| `dm` | dm | `product-search.services.dmtech.com/at/search/crawl` | stable, slow (rate limit) |
| `bipa` | BIPA | Salesforce Shopper Search API with a guest token, like the shop | experimental |
| `mueller` | Müller | category pages of the Next.js shop, embedded product data | experimental |
| `lidl` | LIDL | `www.lidl.at/q/api/search` (sweep over search terms) | experimental |
| `mpreis` | MPREIS | Algolia index of mpreis.at (key read from the shop page) | experimental |
| `gurkerl` | Gurkerl.at | `www.gurkerl.at/services/frontend-service/search-metadata` | experimental |

`bipa` and `mueller` also return their reduced articles as offers.

### Promotions straight from the chains' APIs

| Source | What | Status |
|---|---|---|
| `billa-aktionen` | every BILLA article on promotion, with validity, multi-buy ("ab 2 Stück") and jö prices | stable |
| `penny-aktionen` | the same for PENNY | experimental |
| `spar-aktionen` | every SPAR article on promotion (SPAR app API, `inAngebot:true`) | stable |
| `hofer-aktionen` | HOFER promotions of this and the coming weeks, with prices **before** they start | stable |
| `lidl-plus` | this week's LIDL store offers incl. LIDL Plus prices (app API, no account needed) | stable |
| `gurkerl-aktionen` | every Gurkerl.at article on sale | experimental |

### Leaflets (Flugblätter / Aktionsblätter), with their pages for the web view

| Source | What | Pages from | Status |
|---|---|---|---|
| `billa-flugblatt` | BILLA leaflet for your province, with every product in it | Publitas page images | stable |
| `billa-plus-flugblatt` | BILLA PLUS leaflet for your province, with every product in it | Publitas page images | stable |
| `hofer-flugblatt` | HOFER leaflets of this and next week, with every product in it | Publitas page images | stable |
| `spar-flugblatt` | SPAR, EUROSPAR, INTERSPAR leaflets for your province | whatever the leaflet page links (images or PDF) | stable |
| `lidl-flugblatt` | LIDL leaflets, current and upcoming | `endpoints.leaflets.schwarz/v4/flyer` page images | stable |
| `tundg-flugblatt` | T&G (MPREIS group's beverage and bulk markets) for your region | `brochures.mpreis.at` page images | stable |
| `mpreis-flugblatt` | MPREIS for your region (same server as T&G) | `brochures.mpreis.at` page images | experimental |
| `mueller-flugblatt` | Müller leaflets and catalogues | PDF, drawn in the browser | experimental |
| `marktguru` | leaflet offers of **all** chains near your postcode, incl. ADEG, Nah&Frisch, Metro, Norma, Sutterlüty | – (offers only) | stable |

"Stable" means the endpoint is used by maintained open-source projects or was
read live while this was written (LIDL and T&G leaflets, BILLA's Publitas,
Müller's leaflet page); "experimental" means the request shape follows the
platform's documentation but was not confirmed. None of the APIs could be
called from the environment this was written in, so the parsers are tested
against recorded and reconstructed answers (`tests/`). Run
`feschtgsport try <source>` once on your machine to confirm each one.

Not included: **PENNY and BIPA leaflets** (no public leaflet source found;
their offers come through `penny-aktionen` and `marktguru`), **dm** (prints no
weekly leaflet), **Unimarkt** (left the market in 2025).

Müller answers some clients with a "403 Client Challenge". The Müller
sources send a browser's TLS fingerprint (curl_cffi); if Müller still refuses,
`feschtgsport status` shows it and everything else carries on.

## Quick start

### Docker (on your server)

```bash
cp .env.example .env        # set FESCHTGSPORT_PLZ to your postcode
docker compose up -d --build
```

Two containers share `./data`: `collector` collects once at start and then
every day at `FESCHTGSPORT_AT` (default 06:15), `web` serves the view on
http://your-server:8080.

### Locally

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
feschtgsport sources
feschtgsport try lidl-flugblatt --limit 2   # see what one source returns, nothing is stored
feschtgsport collect --plz 9020             # run everything and store it
feschtgsport collect --kind leaflets        # only the leaflets
feschtgsport serve                          # http://localhost:8080
feschtgsport status                         # last run of every source
```

### Using the data from the command line

```bash
feschtgsport search "bergkäse"              # stored products + current offers
feschtgsport live spar "vollmilch"          # ask a chain's API directly
feschtgsport history billa 00-746506        # price history of one article
feschtgsport offers kaffee --chain hofer
feschtgsport leaflets
```

### Price history since 2017

```bash
feschtgsport import-heisse-preise           # downloads heisse-preise.io's archive and imports it
```

BILLA, SPAR and dm ids match the ones used here, so their histories continue
seamlessly. Older HOFER and LIDL ids differ from today's and stay as separate,
historical articles.

## How it is built

```
feschtgsport/
  models.py       Product, Offer, Leaflet (with its page images): what every source returns
  http.py         one client: retries, Retry-After, a gap per host, curl_cffi for TLS-checking sites
  units.py        prices, package sizes, unit prices (€/kg, €/l, €/stk), Austrian calendar days
  storage.py      SQLite; price history only gets a row when something changes
  collector.py    runs sources in parallel; one failing source never stops the others
  sources/
    rewe.py       shared REWE platform (BILLA, PENNY)
    billa.py  penny.py  spar.py  hofer.py  lidl.py  dm.py  mpreis.py  gurkerl.py  bipa.py  mueller.py
    brochures.py  T&G and MPREIS leaflets
    publitas.py   leaflet reader for BILLA, BILLA PLUS and HOFER
    pages.py      finds a leaflet's page images (or its PDF)
    marktguru.py  leaflet offers of all chains
  web/
    app.py        FastAPI: /api/leaflets, /api/offers, PDF and page relay, PDF covers
    static/       the page, page-flip and PDF.js, fonts
```

A new source is a class with `name`, `chain`, `kind` and an async `fetch(ctx)`
that yields records; add it to `sources/__init__.py`.

```bash
pytest          # 58 tests, no network needed (also run by GitHub Actions on every push)
```

## Caveats

- These APIs are not public and change without notice; heisse-preise.io lost
  eleven stores that way between 2024 and 2025. Expect to fix a source now
  and then; `feschtgsport status` shows which one broke.
- Online-shop prices can differ from shelf prices in some stores.
- Keep the collected data and the web view for personal use (put it behind
  your router or a password). Republishing whole catalogues or leaflets can
  touch the retailers' database rights and copyrights.

## Credits

Endpoints and response shapes were worked out from these MIT-licensed projects:
[badlogic/heissepreise](https://github.com/badlogic/heissepreise),
[Samxel/rabatt-mcp](https://github.com/Samxel/rabatt-mcp),
[udondan/marktguru](https://github.com/udondan/marktguru),
[nils-frank/deal-scraper](https://github.com/nils-frank/deal-scraper),
[FaserF/ha-lidl](https://github.com/FaserF/ha-lidl),
[FaserF/ha-aldi](https://github.com/FaserF/ha-aldi),
[dvejsada/rohlik_api_python](https://github.com/dvejsada/rohlik_api_python),
[tomaspavlin/rohlik-mcp](https://github.com/tomaspavlin/rohlik-mcp).

The web view ships [StPageFlip](https://github.com/Nodlik/StPageFlip) (MIT),
[PDF.js](https://github.com/mozilla/pdf.js) (Apache 2.0) and the fonts Barlow
Condensed and Figtree (SIL Open Font License); see
`feschtgsport/web/static/vendor/LICENSES.txt`.

## License

MIT
