# Privacy policy: DRAFT for review (not legal advice; not yet published)

*NYC Transit Hub, public beta. Last updated: [date]. Contact: [email address to add].*

NYC Transit Hub helps you get around New York City by subway, bus, train, ferry and on foot. We
collect as little as we can. This page says what we use, why, and how to delete it.

## Without an account

- **Your location.** Only when you tap "My location" or start navigation. While navigating, GPS
  stays in your browser. When you plan a trip from your location, that point is sent to our server
  to work out the trip and walking routes; we don't store it, and our logs don't record it.
- **Places you search for and trips you plan** are sent to our server to answer you. Search text may
  be passed to the map search services listed below. We don't keep a history of them on our server.
- **On your device only** (browser storage): saved places (Home, Work, College, others), recent trips,
  the last few planned trips for offline use (12 hours), the lines you ride most, your settings and an
  active navigation. "Clear everything on this device" in Profile removes them; so does clearing your
  browser's site data.

## With an account (optional, Google sign-in through Firebase)

We store your Firebase user id and email address, the lines and stations you save, and, if you turn
on alerts, your device's push address and the lines you want alerts for. In Profile you can
**download** all of it (`/api/me/`) or **delete your account**, which deletes everything attached to it
straight away.

## Feedback (if you send it)

What you write and, only if you tick the box, the trip you were on (start, end, the route). We use
it to fix problems. [Retention to decide, e.g. 12 months.]

## Usage statistics

Counts only (how many searches or trips failed, how long the server took), never your location
history or what you searched for. [Confirm once the feedback/metrics feature is final.]

## Services we rely on

| Service | What it receives | Why |
|---|---|---|
| Render (hosting, USA) | your requests, your IP address (in Render's own logs) | runs the site |
| Neon (database, USA) | account data above | stores accounts |
| Google Firebase | your Google sign-in | sign-in |
| MTA open data | nothing about you | timetables, live trains, alerts |
| NYC GeoSearch, Photon (Komoot), Nominatim (OpenStreetMap) | the text you search for (Photon from our server; directly from your browser only if our server's Photon lookup is degraded) | finding places |
| OpenStreetMap tile server | your IP address and the map area you view (from your browser) | the street map |
| FOSSGIS OSRM | the start and end of a walk (from our server, rounded to ~10 m) | walking routes |
| Overpass API (`overpass-api.de`; if slow, also its `overpass.private.coffee` and `maps.mail.ru` mirrors) | a point rounded to ~100 m, directly from your browser | nearby places |
| Web push services (Apple, Google, Mozilla) | an encrypted alert | alerts you turned on |

We don't sell data, show ads or use advertising trackers.

## Children

The service isn't directed at children under 13, and accounts are for people 13 and over.

## Changes

We'll update this page and its date when anything changes.
