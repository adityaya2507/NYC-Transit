# Real-world navigation testing checklist (iPhone, Brooklyn + Manhattan)

Use this on foot with the live site (https://nyc-transit-hub-bwtw.onrender.com) in **Safari on iPhone**.
For each test, note the time, where you were, what the app said, and what actually happened. A
screenshot plus one line ("said turn left onto Henry St, the turn was right") is perfect.

## Before you go
- [ ] Phone charged (>60%); Low Power Mode **off** (it slows GPS updates).
- [ ] Settings › Privacy & Security › Location Services › **Safari Websites: While Using**, Precise **on**.
- [ ] Open the site, tap **Plan**, then **Navigation settings**: check units, voice on, "Reroute automatically" on.
- [ ] Ringer/volume up (voice uses the phone's speaker; silent mode can mute it on some iOS versions).
- [ ] Optional: Share › **Add to Home Screen** and test once from the home-screen icon as well.
- [ ] The first trip after the site has been idle can take ~1 minute (free server waking up).

## 1. Search and planning (standing still)
- [ ] From = **My location** (allow when asked). Does the From box say "My location" within ~10 s?
- [ ] To = type `55 Clark Street` without picking: press Go/Enter. Does it plan to 55 Clark St, Brooklyn?
- [ ] To = `Fort Tyron` (typo). Suggestion says "Showing results for Fort Tryon"?
- [ ] To = a restaurant name near you (e.g. `Joe's Pizza`). Is it in the suggestions?
- [ ] Swap button, recent searches (tap an empty box), Home/Work if saved.
- [ ] Tap a spot on the map (zoomed in) or long-press: "Directions to here" names the address?
- [ ] **Nearby › Cafés**: pins appear on the map with walking minutes; tapping one opens walking directions.

## 2. Walking only (Brooklyn Heights / DUMBO is ideal: short blocks, tall buildings nearby)
Route suggestion: Clark St station → Brooklyn Bridge Park Pier 1 → Jay St-MetroTech.
- [ ] **Walking** mode: the route on the map follows real streets (not a straight line).
- [ ] Start navigation: green banner shows the next turn, distance and street name.
- [ ] The blue dot moves as you walk; accuracy ring shrinks outdoors; arrow points the way you walk.
- [ ] Spoken "In 200 feet, turn left onto …" about a block before, and again at the turn.
- [ ] Distance in the banner counts down sensibly (within ~30 ft of reality).
- [ ] Time left / arrival time at the bottom are believable for your pace (adjust "Walking speed" if not).
- [ ] **Wrong turn on purpose**: walk one block off the route. Within ~30–60 s: "Off route, finding a new way…" and a new route from where you are. Note how long it took.
- [ ] Stand still under scaffolding or next to a tall building for 1 min: does the dot jump around? Does it reroute when you didn't move (it shouldn't)?
- [ ] Arrival: "You've arrived" within ~60 ft of the destination.
- [ ] **Turns with me** (compass button): the map rotates with you. Street names on the map turn too (known limitation of the current map).
- [ ] Recenter after dragging the map; Overview shows the whole route; Mute stops speech.

## 3. Subway + walking (Manhattan)
Route suggestion: Union Square → Grand Central (one change optional) or 55 Clark St → Times Square.
- [ ] The walk goes to the **named entrance** ("Enter at NW corner, …"). Was that the closest usable entrance?
- [ ] At the entrance it says which side ("The subway entrance is on your left").
- [ ] Board screen: right train, right direction, "Train in N min" roughly matches the platform countdown.
- [ ] **I'm on the train** → stop countdown (marked estimated). Is the stop count right?
- [ ] Transfers: correct station, same/other platform text right?
- [ ] **I got off** → "Leave by …" exit; the last walk starts from that exit, not from where you entered.
- [ ] GPS takes a while to come back above ground: does the app recover without rerouting wildly?

## 4. Buses (Queens / far from the subway)
Route suggestion: Clark St → 84-42 250 St, Bellerose (subway to Jamaica, then Q43).
- [ ] The bus stop named exists, and you wait on the side the app says ("eastbound side").
- [ ] Bus number and direction ("toward …") match the bus that comes.
- [ ] Scheduled time is within a few minutes (there are no live bus times yet).
- [ ] On the bus, the GPS works: does "Off the train?/near your stop" appear close to your stop?

## 5. Phone behaviour
- [ ] Screen stays on while navigating (wake lock). Note if it dims/locks anyway.
- [ ] Lock the phone for 1 min mid-walk, unlock: does the dot jump to where you are and continue? (Safari pauses GPS while locked; this is expected.)
- [ ] Switch to another app and back: same as above.
- [ ] Incoming call / music playing: does voice still speak afterwards?
- [ ] Battery: note % at start and end of a 20-minute walk.
- [ ] Reload the page mid-navigation: does it resume at the same stage?

## How to report
For each problem: **where** (cross streets), **when** (time), **what the app said**, **what was true**,
and a screenshot. Group them as: wrong directions · GPS problems · late instructions · wrong turns ·
map issues · rerouting failures · anything else.
