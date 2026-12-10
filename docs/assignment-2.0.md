# NYC Transit Hub 2.0: assignment (from Aditya, 10 Dec 2026)


I want you to undertake a substantial development cycle for NYC Transit Hub. The objective is to transform the existing application into a comprehensive, reliable, professional NYC navigation platform that can eventually compete with Google Maps, Apple Maps, Transit and Citymapper within New York City.

The current application is already deployed and has working functionality. Review the entire repository, latest commits, architecture, documentation, previous development sessions, automated tests and production deployment before making changes.

Do not rebuild working functionality unnecessarily. Preserve the current design system, security improvements and existing features.

## Phase 1: Comprehensive technical audit

- Audit the entire frontend and backend.
- Identify incomplete features, technical debt, duplicated logic and performance bottlenecks.
- Identify race conditions, memory leaks, unnecessary network requests and expensive database queries.
- Review all external API dependencies and rate limits.
- Identify inconsistencies between desktop and mobile functionality.
- Review error handling throughout the application.
- Identify features that appear functional but are not fully implemented.
- Create a prioritized implementation plan and maintain a development checklist.

## Phase 2: Advanced destination search

Substantially improve the search engine.

Support:

- Businesses and restaurants.
- Shopping centres and individual stores.
- Universities and specific campus buildings.
- Tourist attractions.
- Hospitals and pharmacies.
- Hotels.
- Airports and terminals.
- Parks and entrances.
- Subway stations and bus stops.
- Complete street addresses.
- Intersections.
- Postal codes.
- Coordinates.
- Alternative business names.
- Common abbreviations.
- Misspellings.
- Partial names.
- Business names combined with neighbourhoods or street addresses.

Implement intelligent query parsing, relevance scoring, proximity ranking, duplicate removal, provider fallbacks, request cancellation, caching and autocomplete.

Preserve Queens address hyphens and correct proper-name capitalization.

Display business categories, addresses, neighbourhoods, distances and relevant transit access.

Improve ambiguous searches such as Coney Island, Shake Shack Madison Square Park and MTA headquarters 2 Broadway without hardcoding individual exceptions.

Add map-based destination selection and recent-search suggestions.

Create a regression suite containing at least 150 diverse NYC search queries. Measure first-result accuracy, top-five accuracy, median latency, 95th-percentile latency and provider failure behaviour.

Evaluate additional free or affordable search providers, but do not activate paid services without approval.

## Phase 3: Advanced routing engine

Audit and improve the multimodal routing engine.

Support meaningful alternatives based on:

- Fastest arrival.
- Lowest fare.
- Least walking.
- Fewest transfers.
- Step-free access.
- Preferred transport modes.
- Avoiding particular subway lines.
- Avoiding buses.
- Avoiding commuter rail.
- Maximum walking distance.

Improve transfer-time calculations using realistic walking distances, station layouts, entrances, exits and platform access where reliable data exists.

Account for waiting time, missed connections, service changes, express and local services, overnight schedules, weekends and holidays.

Avoid recommending connections that passengers cannot realistically make.

Clearly distinguish live information from scheduled information.

Compare route alternatives using time saved, additional cost, walking distance and transfer count.

Investigate Pareto-optimal route selection so that useful alternatives are not discarded simply because another route is marginally faster.

Add persistent user routing preferences.

Expand automated routing tests to cover all five boroughs, airport journeys, long-distance journeys, short journeys and unusual service conditions.

## Phase 4: Professional walking navigation

Improve the existing walking navigation rather than replacing it.

The blue route line must remain visually dominant and follow actual pedestrian-accessible paths.

Improve:

- Route-line visibility in light and dark modes.
- Direction arrows.
- Route progress.
- Live GPS marker.
- Heading indicator.
- GPS accuracy handling.
- Automatic map following.
- Heading-up and north-up modes.
- Smooth map movement.
- Turn-by-turn instructions.
- Upcoming-turn announcements.
- Remaining distance.
- Remaining time.
- Arrival estimates.
- Off-route detection.
- Automatic rerouting.
- Recenter controls.
- Arrival detection.

Add an upcoming-maneuver preview and a complete walking instruction list.

Improve instructions at complicated intersections, pedestrian crossings, park paths and station entrances.

Support imperial and metric distance units.

Make navigation usable with one hand on an iPhone.

Retain the last valid route during network failures. Never display unverified straight-line geometry as a verified pedestrian route.

Investigate map matching to reduce GPS drift, but do not snap users to incorrect streets or hide uncertainty.

Respect browser limitations and avoid excessive routing requests.

## Phase 5: Subway navigation intelligence

Make subway journeys considerably more detailed.

Provide:

- Recommended station entrance.
- Street intersection of the entrance.
- Entrance accessibility information.
- Correct subway line.
- Direction and terminal station.
- Express or local service.
- Live departure countdown.
- Upcoming stops.
- Transfer station.
- Transfer instructions.
- Recommended exit.
- Final walking directions.
- Service disruption information.

Where reliable data exists, provide guidance on which part of the train is best for a transfer or exit.

Do not invent platform numbers, train-car recommendations or station layouts.

Investigate available MTA datasets for station entrances, exits, accessibility and elevator locations.

Improve underground navigation using itinerary progress, live transit information and manual confirmation rather than unreliable GPS assumptions.

Add missed-train recovery and alternative-route suggestions.

## Phase 6: Bus navigation

Make buses first-class transport options.

Improve:

- Live bus locations.
- Bus stop identification.
- Correct side-of-street guidance.
- Bus route direction.
- Boarding instructions.
- Upcoming stops.
- Estimated arrival at each stop.
- Approaching-destination alerts.
- Missed-bus recovery.
- Bus-to-subway transfers.
- Subway-to-bus transfers.
- Express-bus routing and fare handling.

Investigate whether reliable vehicle occupancy information is available.

Clearly label scheduled estimates when live data is unavailable.

Test bus journeys in areas with limited subway coverage, including eastern Queens, Staten Island and the Bronx.

## Phase 7: Additional transportation modes

Audit current support and expand genuine multimodal routing where feasible.

Investigate and implement:

- LIRR.
- Metro-North.
- Staten Island Railway.
- NYC Ferry.
- Staten Island Ferry.
- AirTrain JFK.
- Roosevelt Island Tram.
- PATH where relevant to NYC journeys.
- Express buses.
- Citi Bike.
- Walking-only journeys.
- Cycling routes where reliable routing data is available.

Support combinations of these modes when they genuinely improve a journey.

Implement accurate fare rules, transfer eligibility and applicable ticket restrictions.

Do not assume every transport mode accepts the same fare or payment method.

Only mark a mode as supported when actual routing and data integration work.

## Phase 8: Advanced map improvements

Improve the existing Leaflet implementation first.

Implement or refine:

- Zoom-dependent station rendering.
- Zoom-dependent live vehicle rendering.
- Marker clustering where appropriate.
- Smooth line rendering.
- Map performance on older phones.
- Clear station and route labels.
- Selectable map layers.
- Live subway layer.
- Live bus layer.
- Commuter rail layer.
- Ferry layer.
- Accessibility layer.
- Station entrance and exit layer.
- Selected-route highlighting.
- Alternative-route dimming.
- Map legend.
- Automatic journey bounds.
- Improved recenter controls.

Evaluate MapLibre as a separate technical experiment for vector maps, upright labels, smooth rotation and improved rendering.

Compare its performance, hosting requirements, licensing and costs with Leaflet.

Do not migrate the production application unless the benefits are demonstrated and existing functionality is preserved.

## Phase 9: Accessibility navigation

Build a comprehensive accessibility experience.

Support step-free journeys using reliable accessibility data.

Integrate elevator and escalator outage information where available.

Avoid inaccessible entrances and transfers when step-free routing is selected.

Clearly explain when accessibility information is incomplete.

Improve screen-reader support, keyboard navigation, focus management, contrast, text resizing and reduced-motion settings.

Provide accessible walking instructions and sufficiently large mobile touch targets.

Run automated accessibility scans and manual accessibility checks.

## Phase 10: Offline and network resilience

Improve functionality when mobile data is weak or unavailable.

Cache:

- Active journey details.
- Walking route geometry.
- Turn-by-turn instructions.
- Transit itinerary.
- Station entrances and exits.
- Saved destinations.
- Recent journeys.
- Essential application resources.

Restore active navigation after accidental refreshes or browser interruptions.

Show the last successful live-data update.

Clearly distinguish stale information from live information.

Investigate permitted offline map caching under the map provider's terms.

Do not violate map tile usage policies.

Provide useful recovery options when routing or search providers become unavailable.

## Phase 11: Native-style mobile experience

Improve the progressive web application.

Add or refine:

- Home-screen installation.
- Application icons.
- Launch experience.
- Mobile safe-area support.
- Bottom navigation.
- Gesture-friendly bottom sheets.
- Full-screen navigation.
- One-handed controls.
- Native-style transitions.
- Offline application shell.
- Update notifications.
- Session restoration.

Investigate wake-lock support during active navigation.

Evaluate supported web notifications and voice guidance.

Clearly document iOS limitations involving background GPS, screen locking, notifications and voice.

Do not pretend the web application has capabilities that require a native iOS application.

## Phase 12: Personalized commuter experience

Improve Home, Work, College and custom saved destinations.

Add:

- Favourite stations.
- Favourite bus stops.
- Favourite routes.
- Frequently visited destinations.
- Recent journeys.
- Saved commute schedules.
- Morning and evening commute views.
- Preferred transport modes.
- Maximum walking preferences.
- Accessibility preferences.
- Preferred departure times.
- Relevant service alerts.
- Account synchronization where appropriate.

Create a personalized dashboard that remains useful without overwhelming the user.

Allow users to manage and delete their saved information.

## Phase 13: Intelligent transit assistant

Evaluate a natural-language transit assistant.

Example requests:

- Get me to Times Square before 6 PM.
- Find the cheapest way to JFK.
- Take me home without using buses.
- Find a step-free route to Central Park.
- Show me a route with less walking.
- My train was cancelled. Find another route.
- Which subway entrance should I use?
- Find a vegetarian restaurant near my destination.

The assistant must use the actual routing engine, search engine and verified transit data.

It must never invent routes, departure times, fares or service information.

Investigate whether common requests can be handled through deterministic intent parsing without requiring a paid LLM API.

Do not introduce recurring AI costs without approval.

## Phase 14: Service alerts and disruption recovery

Improve the service status system.

Distinguish between:

- Delays.
- Suspended service.
- Planned maintenance.
- Reroutes.
- Reduced service.
- Elevator outages.
- Station closures.
- Bus detours.

Determine whether an advisory actually affects the selected journey.

Provide alternative routes when relevant disruptions occur.

Allow users to subscribe to alerts for saved routes and stations, subject to notification permissions.

Avoid excessive or duplicate notifications.

## Phase 15: Performance and scalability

Prepare the application for more users.

Audit:

- Server response times.
- Database performance.
- External API usage.
- Cache efficiency.
- Frontend bundle sizes.
- Map rendering performance.
- Memory consumption.
- Concurrent requests.
- Cold-start behaviour.
- Deployment reliability.

Investigate the previous Render health-check timeout.

Implement appropriate caching, request deduplication, background refreshes, timeouts, circuit breakers and rate limiting.

Perform controlled load testing against the application using safe limits. Do not load-test public third-party services without permission.

Estimate infrastructure requirements for 100, 1,000 and 10,000 daily active users.

Provide estimated monthly operating costs at each scale.

Do not upgrade hosting or purchase services without approval.

## Phase 16: Security and privacy

Preserve all existing security improvements.

Perform a comprehensive review of:

- Authentication.
- Authorization.
- Administrative endpoints.
- API keys.
- Environment variables.
- Session security.
- CSRF protection.
- Content Security Policy.
- Cross-origin configuration.
- Rate limiting.
- Input validation.
- Dependency vulnerabilities.
- Location-data handling.
- Application logs.
- Error reporting.
- Data retention.
- Account deletion.

Ensure exact user locations are not unnecessarily recorded in logs, analytics or monitoring systems.

Review Firebase authentication and API-key restrictions.

Create a clear privacy policy draft and terms-of-use draft for review before public launch.

Document any remaining manual security configuration.

## Phase 17: Feedback and product analytics

Implement a simple feedback system allowing users to report:

- Incorrect routes.
- Missing businesses.
- Incorrect station entrances.
- Incorrect exits.
- Wrong bus stops.
- Inaccurate arrival estimates.
- Navigation problems.
- Accessibility issues.
- General bugs.

Allow users to attach relevant journey information only with clear consent.

Create privacy-conscious analytics for feature usage, search failures, routing failures and performance.

Avoid collecting unnecessary personal information or precise location histories.

Provide an administrative overview of aggregated reliability metrics with appropriate access controls.

## Phase 18: Visual refinement

Keep the current typography and neutral design system.

Improve consistency across:

- Homepage.
- Trip planner.
- Search results.
- Route cards.
- Expanded itineraries.
- Walking navigation.
- Transit navigation.
- Station pages.
- Line pages.
- Explore page.
- Service status.
- Saved places.
- Settings.
- Authentication.
- Error pages.

Use consistent spacing, typography, icons, buttons and loading states.

Improve mobile responsiveness and accessibility.

Add useful skeleton loading states.

Eliminate clipped text, awkward spacing, redundant information and inconsistent capitalization.

Do not introduce unnecessary decoration or another complete redesign.

## Phase 19: Commercial and public-beta readiness

Review commercial-use permissions for every external service, dataset, library, map provider and asset.

Document attribution requirements and usage restrictions.

Identify services that may require paid plans at higher traffic levels.

Prepare:

- Public beta landing page.
- Product introduction.
- Feature documentation.
- Frequently asked questions.
- Feedback system.
- Privacy policy draft.
- Terms-of-use draft.
- Infrastructure cost estimates.
- Commercial licensing inventory.
- Deployment and rollback documentation.

Do not activate payments, advertising or subscriptions.

## Phase 20: Comprehensive testing and delivery

Expand automated testing substantially.

Include:

- At least 150 search cases.
- Diverse routing cases across all five boroughs.
- Multimodal journeys.
- Airport journeys.
- Accessibility journeys.
- Fare calculations.
- Missed connections.
- GPS drift.
- GPS loss.
- Network interruptions.
- Provider outages.
- Session restoration.
- Mobile browser compatibility.
- Desktop browser compatibility.
- Authentication.
- Administrative authorization.
- Security regression tests.
- Accessibility tests.
- Performance tests.

Use mocked third-party responses for deterministic failure tests and a limited number of production checks for actual integration verification.

Work in manageable phases with separate commits. Run relevant tests after each phase and full regression tests before deployment.

Preserve a stable production version and maintain rollback capability.

Do not deploy incomplete or untested features simply to finish the assignment.

If a feature requires credentials, paid services, unavailable data, physical testing or a major architectural migration, document the blocker and continue with other independent tasks.

Do not stop after creating a plan. Implement as much of this assignment as is technically feasible, test the changes, and deploy stable improvements.

Maintain a progress report that distinguishes:

- Completed and verified.
- Implemented but requiring physical testing.
- Partially implemented.
- Blocked by external requirements.
- Not started.

At the end, provide the production version, commit history, detailed test results, remaining limitations, estimated operating costs and instructions for any actions I need to perform manually.

The final objective is to make NYC Transit Hub the most useful, reliable and polished NYC-specific navigation platform possible, while preserving affordability, privacy, accessibility and technical reliability.
---

# Addendum: trip-planner and route-preview redesign

Add a comprehensive trip-planner and route-preview redesign to the NYC Transit Hub 2.0 development assignment.

The current interface after searching for a destination looks cluttered, visually unbalanced and unprofessional. The homepage is much better than the actual journey-planning screen. Keep the current typography and general design system, but substantially redesign the route-preview experience.

**Map display modes**

Implement three distinct map states: Explore, Route Preview and Active Navigation. In Explore mode, display the transit network, nearby stations and optional live vehicles. Once a destination is selected, automatically switch to Route Preview mode and hide or heavily dim all unrelated subway lines, stations, bus routes and live vehicle markers. The selected journey should become the dominant visual element. In Active Navigation mode, prioritize the current journey segment, live GPS location and upcoming maneuver.

**Map styling**

Reduce background map clutter, road-label density, saturation and visual noise. Improve the dark map so that it looks intentionally designed rather than like a heavily darkened street map. Use cleaner map styles where licensing and cost permit.

Draw selected transit routes with smooth joins, rounded endpoints, appropriate line widths and contrasting outlines. Use actual route geometry wherever available. Do not smooth geometry in ways that misrepresent the streets or tracks.

Use official MTA subway colours, a distinct bus colour, prominent blue walking segments and muted grey for completed segments and unselected alternatives. Add directional arrows, transport-mode labels and clearly identifiable transfer markers. Do not use unexplained red lines for bus journeys.

Automatically adjust the map bounds to fit the complete selected journey, accounting for the desktop sidebar and mobile bottom sheet.

**Route preview sidebar**

Redesign the sidebar after searching. Currently, a small route card occupies the upper portion while the remainder of the sidebar is almost completely empty.

Use this space effectively. Display the total journey duration, arrival time, fare, walking distance, transfer count, live-data status and service advisories with clear visual hierarchy.

Add a prominent Start Navigation button. Do not bury the main action inside expandable details.

Below the summary, display a complete vertical journey timeline showing walking segments, station entrances, train lines, departure times, directions, transfer stations, bus stops, bus routes, station exits and final walking directions.

Allow individual journey segments to expand for additional information. Selecting a segment should highlight and zoom to that segment on the map.

Show meaningful route alternatives in compact cards when available. Explain the trade-offs between fastest, cheapest, least walking and fewest transfers.

**Map interaction**

When hovering over or selecting a route segment, highlight the corresponding map geometry. Make transfer points clickable. Show relevant station and bus-stop information. Add controls for viewing the complete journey, returning to the user's location and showing or hiding unrelated transit layers.

Do not display hundreds of unrelated live vehicle markers during route preview unless the user explicitly enables them.

**Mobile experience**

Create a polished mobile route-preview bottom sheet with collapsed, intermediate and expanded states. Keep the map visible while allowing the user to inspect the itinerary. Keep the Start Navigation button easily accessible with one hand.

Test different iPhone screen sizes, landscape orientation, desktop widths and accessibility text sizes.

**Visual quality**

Use Google Maps, Apple Maps and Citymapper as functional design references, without copying their proprietary assets. The objective is a clean, map-first experience where users immediately understand their route, transfers, destination and next action.

Do not merely change CSS colours. Improve information architecture, map rendering states, route interaction and the complete journey-planning workflow.

Preserve all existing routing, navigation, search, accessibility and security functionality. Test the changes and provide before-and-after screenshots of the desktop planner, mobile planner, selected journey and active walking navigation. Do not introduce paid map services without my approval.