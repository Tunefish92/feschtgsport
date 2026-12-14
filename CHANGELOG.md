# Changelog

## 0.2.0 – unreleased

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

### Fixed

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

* Müller refuses automated access, so its articles and leaflets are missing.

## 0.1.0

First version: collects prices, offers and leaflets from the command line or in Docker, and shows the leaflets in a
web page where they turn like paper.
