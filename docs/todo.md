# To do

Open items, newest last. The rework planned here on 2026-12-14 is done; what it changed stands in `CHANGELOG.md`
under 0.2.0.

## 1. Müller: the shop blocks the collector

**Status:** open, waiting on Müller · **Found:** 2026-12-14 · **Changed:** 2026-12-19

`mueller` and `mueller-flugblatt` got a 403 challenge page while they posed as a browser (curl_cffi). On 2026-12-15 a
plain client that names itself got the normal pages, so the sources now send `Feschtgsport/…` as user agent, no
fingerprint, one request every 2.5 s. On 2026-12-19 the shop's CDN answered that client with a JavaScript challenge
too (`_fs-ch` page, HTTP 403), so both sources stop at once. Passing it means imitating a browser: not done.

Müller's leaflet offers come through `marktguru` (fixed 2026-12-19: marktguru's renamed industry "Drogerie &
Gesundheit" had filtered them out).

- [ ] Now and then try `python -m feschtgsport try mueller-flugblatt --limit 1`; if the pages come back, check that
      the dates still stand before each PDF link and which page parameter the search uses.

## 2. Not checked on real devices

**Status:** open · **Reported:** 2026-12-14

- [ ] The installer and the template on a real Unraid server (tested in a Docker container that stands in for one)
- [ ] The page on a real phone, above all iOS Safari: swiping in the reader, full screen, safe areas, adding it to the
      home screen
- [ ] The arm64 image (built for v0.2.0) has never been started on an arm64 machine

## 3. Data the shops no longer give us

**Status:** open · **Found:** 2026-12-14

- Leaflets of BILLA, BILLA PLUS and HOFER list no products any more (Publitas answers with an empty list for the
  pages tested), so "Produkte" in the reader stays hidden.
- `billa-aktionen`, `spar-aktionen`, and the offers of MPREIS and BIPA come without validity dates. They count as
  current until a later run no longer finds them.

## 4. httpx2 for the test client

**Status:** open · **Found:** 2026-12-14

Starlette's `TestClient` warns that it wants `httpx2` instead of `httpx`. Only the tests are affected.

- [ ] Look at it once the app itself can move from `httpx`

## 5. Leaflet pages: confirm the fix on real leaflets

**Status:** open · **Found:** 2026-12-15

The reader showed only the title page. Locally the reader turns pages of pictures and of PDFs correctly, so the
cause was taken to be the stored page lists: a Publitas page HTML that names the cover first made every page the
cover. Fixed in `pages.publitas_pages` (data.json first, then each page's own picture, never one picked twice) and
guarded in `media.page_images`. The publication's data.json could not be read from the development machine.

- [ ] After the next leaflet collection: do BILLA, BILLA PLUS and HOFER leaflets turn to different pages?
- [ ] SPAR: do the `Image.ashx?PageNumber=n` pictures load (only used when the flipbook lacks its settings)?

## 6. Comparison and basket: tune on real data

**Status:** open · **Found:** 2026-12-15

`compare.py` matches articles by words and package size. Tried on sample data only.

- [ ] Look at a few dozen articles: are "vergleichbar" matches sensible, are obvious ones missing? Adjust `STOP`
      (house brands, words of praise), `SIMILAR` and `SAME`.
- [ ] Check every basket line on real data; adjust `BASKET` words and `avoid` lists where the wrong articles win.

## 7. Android app over the Cloudflare Tunnel

**Status:** open · **Found:** 2026-12-15

> "for android, i want a Progressive Web App, like Beichtstuhl, not just a shortcut on the homescreen"

**Cause (confirmed):** Chrome installs a web app only from a secure origin. Headless Chromium reports
`not-from-secure-origin` for `http://10.0.0.x:8097` (no service worker runs there) and no installability error on
`localhost`; the manifest, icons and service worker match Beichtstuhl's. Beichtstuhl installs because it is reached
through its Cloudflare Tunnel over https.

- [x] README "As an app on the phone": tunnel steps and Cloudflare settings
- [x] "App" says so on Android over http
- [x] Login lockout and cookie work behind the tunnel
- [ ] Public hostname in the Cloudflare tunnel (e.g. `feschtgsport.tunefishservers.net` → `http://10.0.0.10:8097`)
- [ ] Install from Chrome on a real Android phone and check it opens without an address bar

**Done when:** the app installed over https starts full screen from the Android home screen.
