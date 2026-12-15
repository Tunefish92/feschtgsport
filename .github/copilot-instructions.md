# Feschtgsport repository instructions

Python 3.11+ async collector for Austrian supermarket prices, promotions and
leaflets, with SQLite storage, a FastAPI web API with an admin area, and a React
client that the same app serves.

## Commands

```bash
python -m pip install -e ".[dev]"
pytest && ruff check . && ruff format --check .
python -m feschtgsport sources
python -m feschtgsport try lidl-flugblatt --limit 2    # asks the real service
python -m feschtgsport serve --port 8097 --no-schedule

cd client
npm ci
npm run dev              # :5173, passes /api on to 127.0.0.1:8097 (FESCHTGSPORT_BACKEND)
npm test && npm run lint && npm run format:check && npm run build

docker build -t feschtgsport:dev . && scripts/smoke-test.sh feschtgsport:dev
scripts/unraid-bundle.sh # image + installer into dist/unraid/
```

## Structure

- `feschtgsport/`: CLI, models, HTTP handling, units, SQLite storage.
  `collector.py` runs sources, `runner.py` runs jobs in the background and on
  schedule, `settings.py` holds settings and the three schedules.
- `feschtgsport/sources/`: one unofficial API per module, plus readers for the
  leaflet publishers (`publitas.py`, `ipaper.py`, `brochures.py`).
- `feschtgsport/web/`: FastAPI. `public.py` needs no login, `admin.py` does.
  `dist/` is the built client (not committed).
- `client/`: React 19, TypeScript, Vite, plain CSS. One folder per page.
- `tests/`: offline pytest suite. Client tests lie next to the code.
- `unraid/`: template, icon and installer (port 8097).

## Engineering rules

- Read `pyproject.toml` before dependency or test changes.
- Preserve source isolation: one source failure must not stop other collectors.
- Keep third-party API requests conservative, use the existing HTTP retry
  behavior and respect rate limits. Do not try to get around a shop that blocks
  automated access: Müller is asked with an honest user agent and no browser
  fingerprint, and a challenge page ends its source.
- Default tests never ask live services; use synthetic or recorded payloads and
  the fixtures in `tests/conftest.py`.
- `client/src/api/types.ts` mirrors `feschtgsport/web/schemas.py` and
  `settings.py`; change both together.
- A new setting needs: the field in `settings.py` with a default and validation,
  a place in the admin area, a row in the README, and, if it has an environment
  variable, `.env.example`, `docker-compose.yml` and `unraid/feschtgsport.xml`.
  The admin password is no setting; it stays an environment variable.
- Endpoints below `/api/admin` go into the router in `web/admin.py`, which
  checks the login. Changes need the `X-Feschtgsport` header.
- The page's look follows the LanCraft website: colours, fonts and radii come from
  `client/src/styles/tokens.css`, never a literal in a component. A chain's own
  colours lie in `client/src/lib/chains.ts` (contrast at least 4.5:1).
- The start page reads everything but the leaflets and the status from
  `/api/dashboard`. Old prices of marktguru and clearance items are often wrong,
  so it leaves them out; keep it that way.
- `/api/docs`, `/api/openapi.json` and `/swagger/` answer only inside the home
  network (`from_home_network` in `web/app.py`: private client address, no
  forwarding header with another one, a local host name); the client shows links
  to them only there (`lib/network.ts`).
- The page is an installable app: `client/public/manifest.webmanifest`, `sw.js`
  (never caches `/api`), `offline.html` and the "App" button (`InstallButton`), as in Beichtstuhl.
  It is installed from the browser; there is no APK and no Android project (the
  user's decision). Android installs it as a real app only over https, so the
  public way in is a Cloudflare Tunnel (README "As an app on the phone"); over
  `http://` at home it is only a shortcut. `sw.js` and the manifest are served
  with `no-cache`. "App" works as in Beichtstuhl: only Chrome (and Samsung
  Internet on Samsung phones) makes a real app listed among the apps, so in
  Brave, Edge, Firefox, Opera and DuckDuckGo it says they only make a shortcut
  and offers "In Chrome öffnen" (`shortcutOnlyBrowser` in `lib/install.ts`).
- Behind a tunnel every request comes from the tunnel's address: login lockouts
  go by `auth.visitor` (Cloudflare's `CF-Connecting-IP` when the peer is
  private, capped per peer), the cookie's `Secure` by `auth.came_by_https`.
- Comparing across chains lives in `compare.py` (words and package size, no
  barcode needed); the basket lines are `compare.BASKET`.
- Dropdowns are `components/Select`, check boxes `.check`, on/off settings
  `.switch` (styles in `base.css`); no plain browser controls.
- The page runs no code or fonts from other sites (the CSP in `web/app.py`
  enforces it). Only pictures may come straight from the chains; covers, PDFs and
  pictures of hosts that refuse other sites go through `web/media.py`.
- Interface text is German, code and documents are English.
- Every function, method and type has a docstring (doc comment in TypeScript).
  Run `ruff format`, `ruff check` and Prettier on what you touched.
- Check new or upgraded dependencies for known vulnerabilities first.
- Never commit `.env`, `admin.env`, credentials, tokens, passwords or collected
  personal data.
- Update `README.md` when a source, endpoint or the architecture changes, and
  `CHANGELOG.md` when users notice a change.
- Run `pytest` and, after client changes, `npm test`, `npm run lint` and
  `npm run build`.

## Versions held back on purpose

TypeScript stays on 6.0 until typescript-eslint supports 7 (it allows `<6.1`).
The version lies in `feschtgsport/__init__.py` and `client/package.json`.

## Git

The repository uses `main`; keep changes small and use `feature/<topic>` or
`fix/<topic>` branches for risky work. Commit subjects use
`Area: what changed`. Do not push or publish unless the user explicitly asks.
A pushed `v*` tag publishes the image to ghcr.io.

A release always includes the Unraid bundle (user, 2026-12-15): when the user
asks for a release, also run `scripts/unraid-bundle.sh` on the release commit,
run the smoke test, copy `dist/unraid/` to `/mnt/filesharing/unraid-share/feschtgsport/`
and check it there with `sha256sum -c` and `cmp` (the share keeps old file
times, so `ls` does not show a new copy).

Work on `main` in small commits unless the user asks for a feature branch. Do not
add Claude or Copilot attribution trailers.

Keep `CLAUDE.md` in step with this file.
