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
- **Preise**: the articles of all chains as cards; search them at once, or pick a chain to see its whole assortment,
  also only the normal prices or only the promotions. Every article shows its price history as a chart and, cheapest
  first, the same or a comparable article of the same size at every other chain.
- **Warenkorb**: everyday goods (milk, butter, eggs, flour, coffee, …) at every chain: the cheapest fitting article of
  each, priced for the same amount, and which chain is cheapest for the lines they all sell.
- **Verwaltung**: the admin area, see below.
- **As an app**: on a phone, "App" at the top installs Feschtgsport; it then opens full screen from the home
  screen, without an address bar, on Android and iPhone. There is nothing to download from a store. On Android this
  needs the https address (see [As an app on the phone](#as-an-app-on-the-phone)); over `http://` Chrome only makes
  a shortcut.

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

Everyone who can reach the port can read prices and leaflets; only the admin area asks for a password. The API
description (`/api/docs`) opens only inside the home network: from a private address, to an address of the home network
(an IP, a name without a dot or one like `nas.local`), and without a header of a tunnel or proxy such as Cloudflare
naming another one. Through a public name it answers "not found".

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

### As an app on the phone

Chrome installs a page as a real app on Android only over **https**. Over the address at home
(`http://<server>:8097`) it can only put a shortcut on the home screen that opens a browser tab. The simplest way
to https is a [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/):
no port is opened on your router.

1. In the Cloudflare dashboard (Zero Trust → Networks → Tunnels), add a public hostname to your tunnel, e.g.
   `feschtgsport.example.net` → `http://<server>:8097` (Docker Compose: the port you chose, 8080 by default).
2. Open `https://feschtgsport.example.net` on the phone **in Chrome**, tap "App" at the top, then "Installieren".
   Only Chrome (and Samsung Internet on Samsung phones) makes a real app of it that is listed among the apps; Chrome
   need not be your default browser. Brave, Edge, Firefox and Opera only put a full-screen shortcut on the home
   screen; in them "App" offers to open the page in Chrome.
3. On an iPhone, open the same address in Safari, tap Teilen, then „Zum Home-Bildschirm“.

Recommended Cloudflare settings for the hostname:

- SSL/TLS → Edge Certificates: **Always Use HTTPS** on, **HSTS** on.
- Security → Bots: **Bot Fight Mode** on.
- Security → WAF → Rate limiting rules: e.g. 20 requests per minute per IP for URI path starts with
  `/api/admin/login`.

What changes when the page is public:

- Anyone with the address can read leaflets, offers and prices, as anyone at home can.
- The admin area still needs the password. Ten wrong passwords lock out only the visitor who typed them, not you.
  Through https the login cookie is sent only over https.
- The API description (`/api/docs`) stays at home: through the tunnel it answers "not found".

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
| SPAR, EUROSPAR, INTERSPAR | `spar`, about 43,500 (15 minutes) | `spar-aktionen`, about 1,700 | `spar-flugblatt` |
| HOFER | `hofer`, 1,300 | `hofer-aktionen`, also for the coming weeks | `hofer-flugblatt` |
| LIDL | `lidl`, 240 found by searching; there is no full list | `lidl-plus`, for one store | `lidl-flugblatt` |
| PENNY | `penny`, 500 | `penny-aktionen` | |
| MPREIS | `mpreis`, 13,000 | with the articles | `mpreis-flugblatt` |
| T&G | | | `tundg-flugblatt` |
| Gurkerl.at | `gurkerl`, 3,000 found by searching | `gurkerl-aktionen` | |
| dm | `dm`, 6,300 | | prints none |
| BIPA | `bipa`, 12,300 | with the articles | |
| Müller | `mueller`, experimental, found by searching | with the articles, and through marktguru | `mueller-flugblatt` |
| All chains near you | | `marktguru`, offers from the leaflets, incl. ADEG, Nah&Frisch, Metro | |

**SPAR**'s app API also answers without the app's own headers; if it ever refuses the app version these sources
claim, they go on without them. When it locks out a burst of requests, they wait half a minute and more before asking
again. Leaflets whose flipbook page lacks the page list get their pages from the page count in its preview picture.

**Müller** has answered requests that posed as a browser with a "403 Client Challenge", while it serves the same pages
to a client that says what it is (its robots.txt allows the shop pages). So the Müller sources name themselves in the
user agent, send no browser fingerprint and ask at most every 2.5 seconds. Should a challenge come all the same, they
report it and stop; nothing tries to get around it. Since December 2026 the shop answers even such a client with a
challenge, so `mueller` and `mueller-flugblatt` stop at once; Müller's leaflet offers still come through
`marktguru`. The category pages hold no articles, so the catalogue searches the
shop with a list of drugstore words. PENNY and BIPA have no public leaflet source that we know of. Unimarkt left the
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
`X-Feschtgsport: 1`. The description itself is only reachable inside the home network (see above); the endpoints
work from everywhere the page does.

```bash
curl "http://your-server:8080/api/products?q=bergk%C3%A4se"
curl "http://your-server:8080/api/products?chain=spar&promotion=false&sort=name"   # SPAR's assortment
curl "http://your-server:8080/api/products/billa/00-746506"   # with `compare`: the article at the other chains
curl "http://your-server:8080/api/basket"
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
  compare.py     the same or a comparable article at other chains, and the basket
  collector.py   runs sources in parallel; one that fails never stops the others
  settings.py    settings and schedules
  runner.py      runs jobs in the background and starts them on schedule
  sources/       one module per chain, plus readers for the leaflet publishers
  web/           FastAPI: public.py, admin.py, login, pictures and PDFs
client/          the page: React, TypeScript, Vite; public/ holds the app manifest and the service worker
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
