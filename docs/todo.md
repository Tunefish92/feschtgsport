# To do

Open items, newest last. The rework planned here on 2026-12-14 is done on `feature/rework`; what it changed stands in
`CHANGELOG.md` under 0.2.0.

## 1. Müller blocks automated access

**Status:** open, nothing to do from our side · **Found:** 2026-12-14

`mueller` and `mueller-flugblatt` get a 403 challenge page, also with a browser's TLS fingerprint. They stay
experimental. No attempt to get around the challenge.

## 2. Not checked on real devices

**Status:** open · **Reported:** 2026-12-14

- [ ] The installer and the template on a real Unraid server (tested in a Docker container that stands in for one)
- [ ] The page on a real phone, above all iOS Safari: swiping in the reader, full screen, safe areas
- [ ] GitHub Actions: the new jobs have not run yet; the arm64 image has never been built or started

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
