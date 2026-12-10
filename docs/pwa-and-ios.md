# The installed web app (PWA) and what iPhones don't allow

NYC Transit Hub is a website that can be added to the home screen. This page lists what that gives
you, and, just as important, what a web app on an iPhone **cannot** do, so nothing in the app
pretends otherwise.

## What the app does

| Feature | How | Where |
|---|---|---|
| Home-screen install | Web app manifest (`/manifest.webmanifest`: name, colours, `standalone` display, 192/512 px icons and a maskable icon) and an Apple touch icon | `views.manifest`, `static/myapp/icons/` |
| Works with a weak or no connection | Service worker (`/sw.js`) keeps the app pages, scripts and map data; live endpoints are network-first with an 8 s limit, then the saved copy marked "saved"; a banner says when you're offline | `sw.js`, `net.js` |
| Every script the offline pages need is kept | `sw.test.mjs` follows the imports from each page script and fails if one is missing from the precache list | `sw.test.mjs` |
| Last trip plans offline | The last 5 successful plans (12 h) stay on the device; with no connection the planner shows the one for the same trip, marked "No connection: this is the plan you got at 10:41" | `trip.js` `savePlan`/`savedPlan` |
| Navigation survives a refresh | The active trip and every checked walking route are kept on the device and resumed | `nav-live.js` |
| Update notice | When a new version of the app takes over an open page, a "new version is ready: Reload / Later" bar appears; it never reloads by itself (you might be navigating) | `net.js` `showUpdate` |
| Screen stays on while navigating | Screen Wake Lock API, re-requested when the page comes back to the front | `nav-live.js` `keepAwake` |
| Voice | `speechSynthesis` (on-device voices), muted from the navigation screen | `nav-live.js` |
| Safe areas | `env(safe-area-inset-*)` padding on the tab bar, toasts, the map, the navigation banner and sheet | CSS |

## iPhone (Safari / home-screen app) limitations

These are limits of iOS for web apps, not bugs we can fix in the page:

- **No GPS in the background.** When the screen locks or another app is in front, Safari stops
  `watchPosition`. Navigation only follows you while the page is open and the screen is on. The
  wake lock keeps the screen on while navigating (iOS 16.4+); if the browser refuses it, the screen
  may dim and lock as usual (the app doesn't detect that yet).
- **Screen lock ends voice guidance.** `speechSynthesis` stops when the page is in the background.
  The ringer/silent switch can mute it on some iOS versions.
- **Notifications** need iOS 16.4+ **and** the site added to the home screen; Safari tabs can't
  receive web push. They're delivered by Apple's push service, best effort, not instant.
- **No vibration.** `navigator.vibrate` doesn't exist on iOS, so turn cues are voice/visual only.
- **Compass heading**: the app doesn't use the compass (iOS needs a permission tap for it, and it's
  noisy near steel); the heading comes from GPS while you move, so it's unknown when you stand still.
- **Storage can be cleared by iOS** after weeks without use (Safari's 7-day script-storage rule
  doesn't apply to home-screen apps, but storage pressure can still evict data). Saved places and
  trips should be synced to an account for anything important.
- **No GPS underground.** Subway rides follow the timetable and your taps ("I'm on the train",
  "I got off"), and progress is labelled as estimated.

A native app would be needed for background location, lock-screen turn-by-turn and Live
Activities. Nothing in the web app claims those.

## How to check on a real iPhone

See `docs/navigation-testing-checklist.md` (walk test) and, for the install path: Safari → Share →
Add to Home Screen → open from the icon → it opens full screen with no Safari bars; turn on
alerts in Profile; lock the phone during a walk and check that navigation picks up again (and the
position catches up) when you unlock it.
