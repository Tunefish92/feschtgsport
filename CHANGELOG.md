# Changelog

## 0.2.3 – 2026-12-19

### Fixed

* In Brave, Edge, Firefox, Opera and DuckDuckGo, "App" made a shortcut that the phone's app list doesn't show. These
  browsers can't do more: only Chrome installs Feschtgsport as a real app. "App" says so again and opens the page in
  Chrome with one tap; the shortcut is still one tap away.
* Offers of Müller, dm and BIPA from marktguru are back: marktguru renamed the drugstores' industry ("Drogerie &
  Gesundheit"), and Feschtgsport had taken them for shops outside groceries and left them out.
* SPAR multi-buy offers name their condition again ("2 + 1 GRATIS - ab 3 Stk. je", "Mengenvorteil ab 2 Stk. je");
  without it, the price per piece looked like a discount on a single article.

### Known problems

* Müller's shop answers every automated request with a challenge page since December 2026, so its own sources
  (articles and leaflets) stop at once. Feschtgsport doesn't try to get around it; Müller's offers come through
  marktguru.

## 0.2.2 – 2026-12-15

### Changed

* The README explains how Feschtgsport becomes a real app on Android: Chrome installs it only over https, so the page
  is reached through a Cloudflare Tunnel; over the address at home it can only make a shortcut.
* On Android over `http://`, "App" says that only the https address installs the app, instead of showing steps
  that can't work there.
* "App" installs Feschtgsport in every Android browser that can, Brave, Edge, Opera and Firefox included, instead of
  warning that they only make a shortcut and sending you to Chrome.

### Fixed

* Behind a tunnel or proxy, ten wrong admin passwords from a stranger no longer lock out everyone: the lockout goes by
  the visitor's own address. Through https the login cookie is sent only over https.

## 0.2.1 – 2026-12-15

### Changed

* There is no Android app to build any more. Feschtgsport becomes an app on the phone from the browser, with "App"
  at the top of the page, on Android and iPhone alike. The setting `FESCHTGSPORT_ANDROID_FINGERPRINTS` is gone; if
  you set it, you can remove it.

## 0.2.0 – 2026-12-15

### New

* **A start page** that shows what is cheap today: the largest discounts, today's leaflets, articles that got cheaper
  within a week, offers that end today or tomorrow, and how much each chain has on offer.
* **Preise**: search the articles of all chains in one list and see how the price of each one has changed.
* **Verwaltung**: an admin area behind a password. Change the postcode and every other setting, switch sources on
  and off, start or stop a collection, read what each source did and why one failed, try a source, search a shop
  live and import the price history of heisse-preise.io.
* Articles and prices, offers, and leaflets each have their own schedule: on or off, weekdays, and up to six times
  a day.
* Offers can be filtered by chain and sorted, also by discount and unit price, and more are loaded on demand.
* Everything the page does is available as an API, described at `/api/docs`.
* A template and an installer for Unraid.
* **Bei allen Ketten**: every article lists the same article and comparable ones of the same size at the other
  chains, the cheapest first. It works without barcodes: brand, name and package size are compared, and the chains'
  own brands ("Clever", "S-BUDGET", "Milsani") count as comparable.
* **Warenkorb**: everyday goods at every chain, priced for the same amount, and which chain is cheapest for the
  articles they all sell.
* "Preise" shows a chain's whole assortment, and can list only the normal prices or only the promotions.
* **As an app**: "App" at the top of the page puts Feschtgsport on the phone's home screen; it opens full screen,
  and shows a page of its own when there is no connection. An Android app can be built from `android/`.

### Changed

* A new look in light and dark, with the navigation at the bottom on phones.
* Offers and articles are cards with picture, price, old price and discount. The card of an offer leads to the price
  history of the article where there is one.
* The leaflets moved from the start page to "Flugblätter". Links to single leaflets still work.
* Going back from an article shows the list at once, at the place where you left it.
* One container instead of two: it collects and shows the page. See "Coming from 0.1" in the README.
* The container runs as the user you choose (`PUID`, `PGID`), no longer as root, and reports whether it is healthy.
* Collecting no longer depends on a fixed time in `.env`. `FESCHTGSPORT_AT` is only the first value; what you save
  in the admin area counts more.
* The page is made for phones first: nothing jumps while loading, buttons are large enough to tap, and the reader
  shows when a page is still loading.
* Dropdowns, check boxes and switches have the page's own look; where the browser allows it (Chrome, Edge), the open
  list of a dropdown does too.
* The API description (`/api/docs`) opens only inside the home network, no longer through a public address.
* Müller is asked as what it is, not as a browser, and its articles are found through the shop's search, since its
  category pages hold none.

### Fixed

* Leaflets that showed only their title page on every page: some leaflet pages named the cover first, and that
  picture was taken for every page. Each page now gets its own picture, also from the publication's page list; a
  stored leaflet whose pages repeat one picture opens as PDF instead until the next collection replaces it.
* SPAR leaflets whose flipbook lacks its settings get their pages from the page count of its preview picture.
* SPAR goes on without the app's headers if its API refuses them, and waits longer when it locks out a burst.
* SPAR delivers its full assortment again; the search it used was switched off.
* MPREIS delivers its assortment again; the shop changed its search.
* dm no longer stops after a few hundred articles when the shop asks for a pause.
* SPAR offers show the old price again, and SPAR leaflets have pages.
* MPREIS leaflets no longer claim to be valid for half a year.
* HOFER leaflets have a readable title.
* BIPA articles have a size and a unit price, dm articles a picture.
* A source that fails while saving no longer ends the whole collection.
* A mistyped source name is reported instead of ignored.

### Known problems

* Müller may still answer with a challenge page; its sources then report it and stop.

## 0.1.0

First version: collects prices, offers and leaflets from the command line or in Docker, and shows the leaflets in a
web page where they turn like paper.
