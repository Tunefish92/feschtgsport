# Feschtgsport

[![Buy me a coffee](https://img.shields.io/badge/Buy_me_a_coffee-PayPal-0070ba?style=for-the-badge&logo=paypal&logoColor=white)](https://paypal.me/tunefish92)

Collects Austrian supermarket and drugstore prices, promotions and leaflets (Flugblätter) from the chains'
**unofficial** APIs, keeps a price history for every article and shows everything on a web page that runs on your own
server. Each API is its own source module, so when one chain changes its shop and a source breaks, everything else
keeps running.

## What you get

The page is in German and opens on port 8080:

- **Start**: what is cheap today. The largest discounts of all chains, today's leaflets, what got cheaper within a week,
  offers that end today or tomorrow, and how much each chain has on offer.
- **Flugblätter**: every current and upcoming leaflet. A click opens it full screen, where it turns page by page like
  paper: two pages side by side on a wide screen, one on a phone. Swipe or use the arrow keys; a button
  enlarges the page to read the small print.
- **Aktionen**: all current offers as cards with picture, old and new price, with search, a filter by chain, and sorting by discount or unit price.
- **Preise**: the articles of all chains as cards; search them at once, and see the price history of each one as a chart.
- **Verwaltung**: the admin area, see below.

Light and dark mode. Fonts and scripts come with the app. Only pictures of leaflet pages and articles are loaded from
the chains' own servers, without telling them which page you came from.

## Quick start with Docker

You need Docker Compose 2.30 or newer.

```bash
git clone https://github.com/Tunefish92/feschtgsport.git && cd feschtgsport
cp .env.example .env                # your postcode
cp admin.env.example admin.env      # a password for the admin area
docker compose up -d --build
```

Open `http://your-server:8080`. A new installation starts collecting at once; the first run takes about half an hour,
leaflets show up as soon as they are read. Data lies in `./data`.

Keep the port inside your home network: everyone who can reach it can read prices and leaflets. Only the admin area
asks for a password.

### Coming from 0.1

The two containers `collector` and `web` are now one called `feschtgsport`. Your database is kept and brought up to
date at the first start.

```bash
git pull
cp admin.env.example admin.env      # set a password
docker compose up -d --build --remove-orphans
```

`--remove-orphans` takes the old containers away, which would otherwise keep the port.

### Unraid

`scripts/unraid-bundle.sh` builds the image, tests it and packs it with an installer into `dist/unraid/`. Copy that
folder to your server and run `install.sh` there; the `README.txt` next to it explains updates, backups and going
back to the previous version. The page is then on port 8097. The template for the Docker tab is
`unraid/feschtgsport.xml`.

## Admin area (Verwaltung)

It opens at `/verwaltung` with the password from `admin.env`. Without a password it stays switched off and the rest
still works.

| Tab | What you do there |
|---|---|
| Übersicht | start or stop a collection, see when the next ones run and how much is stored |
| Zeitplan | three schedules: articles and prices, offers, leaflets. Each can be switched off, limited to weekdays, and run up to six times a day |
| Quellen | switch single sources off, or run just one |
| Einstellungen | postcode, Lidl store, search terms, parallel sources, marktguru keys |
| Protokoll | every run with its result and, if it failed, the reason |
| Werkzeuge | try a source without storing anything, search a shop live, import older prices |

The password itself is not changed there but in `admin.env`, followed by `docker compose up -d`. That also signs
everybody out.

## Settings

Everything in this table is optional. What is saved in the admin area counts more than the variable.

| Variable | Default | Meaning |
|---|---|---|
| `FESCHTGSPORT_ADMIN_PASSWORD` | none | password of the admin area; belongs in `admin.env` |
| `FESCHTGSPORT_PLZ` | `1010` | your postcode: decides regional leaflets, the Lidl store and marktguru's offers |
| `FESCHTGSPORT_AT` | `06:15` | time of day for all three schedules |
| `FESCHTGSPORT_LIDL_STORE` | from the postcode | key of one Lidl store |
| `FESCHTGSPORT_MARKTGURU_APIKEY`, `…_CLIENTKEY` | read from marktguru.at | only needed if reading them fails |
| `FESCHTGSPORT_DB` | `data/feschtgsport.db` | the database file |
| `WEB_PORT` | `8080` | port on the host (Docker Compose) |
| `FESCHTGSPORT_DATA` | `./data` | data folder on the host (Docker Compose) |
| `PUID`, `PGID` | `1000` | owner of the data folder (Docker) |
| `TZ` | `Europe/Vienna` | time zone of the schedules (Docker) |

## Sources

Checked against the real shops in December 2026. "Articles" is what one full run found then. `feschtgsport sources`
prints the list with the addresses behind it.

| Chain | Articles | Offers | Leaflets |
|---|---|---|---|
| BILLA | `billa`, 12,000 | `billa-aktionen` | `billa-flugblatt` |
| BILLA PLUS | same shop as BILLA | | `billa-plus-flugblatt` |
| SPAR, EUROSPAR, INTERSPAR | `spar`, about 43,000 (15 minutes) | `spar-aktionen` | `spar-flugblatt` |
| HOFER | `hofer`, 1,300 | `hofer-aktionen`, also for the coming weeks | `hofer-flugblatt` |
| LIDL | `lidl`, 240 found by searching; there is no full list | `lidl-plus`, for one store | `lidl-flugblatt` |
| PENNY | `penny`, 500 | `penny-aktionen` | |
| MPREIS | `mpreis`, 13,000 | with the articles | `mpreis-flugblatt` |
| T&G | | | `tundg-flugblatt` |
| Gurkerl.at | `gurkerl`, 3,000 found by searching | `gurkerl-aktionen` | |
| dm | `dm`, 6,300 | | prints none |
| BIPA | `bipa`, 12,300 | with the articles | |
| Müller | `mueller`, **blocked** | | `mueller-flugblatt`, **blocked** |
| All chains near you | | `marktguru`, offers from the leaflets, incl. ADEG, Nah&Frisch, Metro | |

**Müller** answers automated requests with a "403 Client Challenge". The sources are there in case that changes, but
they do not try to get around it. PENNY and BIPA have no public leaflet source that we know of. Unimarkt left the
market in 2025.

## Command line

Everything also works without the web page.

```bash
feschtgsport collect --plz 9020             # run all sources and store the results
feschtgsport collect --kind leaflets        # only the leaflets
feschtgsport try lidl-flugblatt --limit 2   # see what a source returns, nothing is stored
feschtgsport search "bergkäse"              # stored articles and current offers
feschtgsport live spar "vollmilch"          # ask a shop directly
feschtgsport history billa 00-746506        # price history of one article
feschtgsport offers kaffee --chain hofer
feschtgsport status                         # last run of every source
feschtgsport serve                          # the web page, with the schedules
```

In the container: `docker exec -u 1000 feschtgsport feschtgsport status`, with your `PUID` instead of 1000. Without
`-u` it runs as root and can leave files in the data folder that the app may not change.

### Price history since 2017

"Werkzeuge" in the admin area, or `feschtgsport import-heisse-preise`, downloads the archive of heisse-preise.io and
adds its prices. BILLA, SPAR and dm articles continue seamlessly. Older HOFER and LIDL numbers differ from today's, so
those stay as separate, historical articles.

## API

Every page uses the API, and so can you: `/api/docs` describes each endpoint and lets you try it. Reading prices,
offers and leaflets needs no login; everything below `/api/admin` does. Changes must carry the header
`X-Feschtgsport: 1`.

```bash
curl "http://your-server:8080/api/products?q=bergk%C3%A4se"
curl "http://your-server:8080/api/dashboard"
curl "http://your-server:8080/api/health"
```

## Development

Python 3.11 or newer, and Node.js 26 for the page (what the Docker image is built with).

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
(cd client && npm ci && npm run build)      # the page, into feschtgsport/web/dist
FESCHTGSPORT_ADMIN_PASSWORD=something feschtgsport serve

pytest && ruff check . && ruff format --check .
(cd client && npm test && npm run lint && npm run format:check)
scripts/smoke-test.sh IMAGE                 # checks a built Docker image
```

For work on the page, run the server with `--port 8097` and `npm run dev` in `client/`.

```
feschtgsport/
  models.py      Product, Offer, Leaflet: what every source returns
  http.py        the one HTTP client: retries, a gap between requests per host
  units.py       prices, package sizes, unit prices, calendar days
  storage.py     SQLite; a price only gets a new row when it changes
  collector.py   runs sources in parallel; one that fails never stops the others
  settings.py    settings and schedules
  runner.py      runs jobs in the background and starts them on schedule
  sources/       one module per chain, plus readers for the leaflet publishers
  web/           FastAPI: public.py, admin.py, login, pictures and PDFs
client/          the page: React, TypeScript, Vite
unraid/          template, icon and installer
```

A new source is a class with `name`, `chain`, `kind` and an async `fetch(ctx)` that yields records; add it to
`sources/__init__.py`. Tests never ask the real shops.

## Caveats

- These APIs are not public and change without notice; heisse-preise.io lost
  eleven stores that way between 2024 and 2025. Expect to fix a source now
  and then; "Protokoll" in the admin area shows which one broke.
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

The page ships [StPageFlip](https://github.com/Nodlik/StPageFlip) (MIT), [PDF.js](https://github.com/mozilla/pdf.js)
(Apache 2.0), [React](https://react.dev) (MIT), [Swagger UI](https://github.com/swagger-api/swagger-ui) (Apache 2.0) and
the fonts Chakra Petch, Inter and JetBrains Mono (SIL Open Font License). Their licences are at `/licenses.txt` in the app.

## License

MIT
