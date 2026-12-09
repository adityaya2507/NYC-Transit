# Morning list for Aditya (9 December 2026)

## 1. Deploy (2 minutes)
Main is at `344acca` and CI passed, but it is **not deployed**: Chrome on the Mac went offline at about 07:40 UTC.
Production still runs `06889cf`. Render → nyc-transit-hub → Manual Deploy → Deploy latest commit.

## 2. Then check on the live site
- Plan St George Ferry Terminal → Wall St: expect the Staten Island Ferry, free, about 36 min, marked "published schedule (not live)".
- Plan Throgs Neck → Parkchester: expect Bx40/Bx42 then the 6 (before: a 49-minute walk).
- Plan Fresh Meadows → Queens College: expect the Q88 in about 20 min (before: 88 min).
- Type "55 Clark Street, Brooklyn" → "Fort Tryon Park" on the homepage and the map page (typing only).
- Map page → Live buses toggle → zoom into midtown: blue bus labels; tap one for its next stops.

## 3. Physical tests (only you can do these)
Use `docs/navigation-testing-checklist.md` on the iPhone. New items:
- Ride a bus with navigation on: alert ~2 min before it comes, "two more stops", "next stop: … get ready to get off".
- Let a bus go past: the "looks like it left" prompt and "Missed it?" replan from where you stand.
- Check the bus stop side of the street matches what the step says.

## Known gaps
AirTrain JFK, NYC Ferry and Citi Bike aren't modelled; express buses aren't used in routing (fares are right);
no bus-only vs subway-only comparison card yet; map labels don't stay upright when rotated (MapLibre plan only).
