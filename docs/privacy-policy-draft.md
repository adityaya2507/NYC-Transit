# Privacy policy: DRAFT for review (not legal advice; not yet published)

*NYC Transit Hub, public beta. Last updated: [date]. Contact: [email address to add].*

NYC Transit Hub helps you get around New York City by subway, bus, train, ferry and on foot. We
collect as little as we can. This page says what we use, why, and how to delete it.

## Without an account

- **Your location.** Only when you tap "My location" or start navigation. While navigating, GPS
  stays in your browser. When you plan a trip from your location, that point is sent to our server
  to work out the trip and walking routes and is not stored in our database. [Owner check before
  publishing: request URLs can contain coordinates, so hosting/access logs may record them until
  log scrubbing is verified — do not promise "our logs don't record it" yet.] A rounded point is
  also sent to the walking/nearby/address services in the table below, and an approximate area
  may be sent with a search to rank nearby branches first.
- **Places you search for and trips you plan** are sent to our server to answer you. Search text may
  be passed to the map search services listed below. We don't keep a history of them on our server.
- **On your device only** (browser storage): saved places (Home, Work, College, others), recent trips
  and recent searches, the last few planned trips for offline use (12 hours), the lines you ride most,
  your settings (language, accessibility, map and navigation preferences), an active navigation, and
  cached copies of the app itself (service worker) so it works offline. We set no advertising or
  tracking cookies; the only cookies are Django session/CSRF cookies for staff/admin sign-in, and
  Firebase keeps your sign-in session in browser storage if you sign in. "Clear everything on this
  device" in Profile removes saved places, recent trips, offline plans, frequent lines and your
  commute and resets the step-free preference; it does not remove every setting above — clearing
  your browser's site data does.

## With an account (optional, Google sign-in through Firebase)

We store your Firebase user id and email address, the lines and stations you save, and, if you turn
on alerts, your device's push address (endpoint and encryption keys), its language, and the last
status we sent it. In Profile you can **download** what our server holds (`/api/me/`; push
addresses are shortened in the download) or **delete your account**, which deletes our record of
you, your saved lines/stations and your alert devices straight away. It does not delete your
Google/Firebase account itself — that stays with Google, and signing in again would create a
fresh record here.

## Feedback (if you send it)

What you write, its category, the page path (without its query string) and your language, and,
only if you tick the box, the trip you were on (start and end rounded to about 100 m, and the
rides). No account, IP address or user agent is stored with it. We use it to fix problems.
[Retention to decide, e.g. 12 months.]

## Usage statistics

Counts only: one counter per day per event name (for example trips planned, searches with no
result, navigation started, walking route estimated). Nothing per person, never your location or
what you searched for. [Owner check: retention period for these daily counters.]

## Services we rely on

| Service | What it receives | Why |
|---|---|---|
| Render (hosting, USA) | your requests, your IP address (in Render's own logs) | runs the site |
| Neon (database, USA) | account data above | stores accounts |
| Google Firebase | your Google sign-in | sign-in |
| MTA open data | nothing about you | timetables, live trains, alerts |
| NYC GeoSearch, Photon (Komoot), Nominatim (OpenStreetMap) | the text you search for, and an approximate area to rank nearby results (Photon directly from your browser, so also your IP address; the others from our server) | finding places |
| Photon / NYC GeoSearch (reverse lookup) | a point rounded to about 10 m, from our server | the address at a point |
| Google Fonts | your IP address and browser details, from your browser, on every page | the Inter typeface [remove this row if the font is self-hosted] |
| Google (Firebase sign-in scripts) | your IP address and browser details when sign-in loads | sign-in |
| OpenStreetMap tile server | your IP address and the map area you view (from your browser) | the street map |
| FOSSGIS OSRM | the start and end of a walk (from our server, rounded to ~10 m) | walking routes |
| Overpass API (overpass-api.de, overpass.private.coffee and maps.mail.ru) | a point rounded to ~100 m and, because your browser asks directly, your IP address; if the first server is slow your browser may ask the others too | nearby places [owner/MU-03: remove the maps.mail.ru mirror, then delete it here] |
| Web push services (Apple, Google, Mozilla) | an encrypted alert | alerts you turned on |

Security reports your browser sends us automatically if a page element is blocked
(`/api/csp-report/`) may include the page address; they are logged, rate-limited and not stored
in our database. [Owner check: scrub query strings from these reports and from access logs.]

We don't sell data, show ads or use advertising trackers.

## Children

The service isn't directed at children under 13, and accounts are for people 13 and over.

## Changes

We'll update this page and its date when anything changes.
