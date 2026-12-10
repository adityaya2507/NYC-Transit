// The trip assistant: plain-language requests ("get me to Times Square before 6 PM", "take me home
// without buses") turned into the planner's own options, by fixed rules (no AI service, no cost).
// It never answers by itself: the destination goes through the normal search, the trip through the
// normal planner, so every route, time and fare shown is the planner's.

const NEARBY_WORDS = [
  ["restaurant", /\b(restaurant|food|eat|dinner|lunch|vegetarian|vegan|pizza)\b/],
  ["cafe", /\b(cafe|café|coffee)\b/],
  ["grocery", /\b(grocery|supermarket|groceries)\b/],
  ["pharmacy", /\b(pharmacy|drugstore|chemist)\b/],
  ["park", /\bpark\b/],
  ["atm", /\b(atm|cash machine)\b/],
  ["restroom", /\b(restroom|toilet|bathroom)\b/],
];

const SAVED = { home: /^(my )?home$/, work: /^(my )?(work|office|job)$/, college: /^(my )?(college|school|university|campus)$/ };

// Words that end the destination: everything after them is an option, not part of the place name.
const OPTION_START = /\s+(?:before|by|at|around|without|with no|with less|with fewer|avoiding|avoid|no|not|using|step[- ]free|wheelchair|accessible|cheapest|cheaply|fastest|tomorrow|tonight|leaving|departing|and)\b.*$/;

/** "6 pm", "6:30pm", "18:00", "noon" -> {h, m} or null. */
function timeOf(text) {
  if (/\bnoon\b/.test(text)) return { h: 12, m: 0 };
  if (/\bmidnight\b/.test(text)) return { h: 0, m: 0 };
  const m = text.match(/\b(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?(?=\W|$)/);
  if (!m) return null;
  let h = Number(m[1]);
  const min = Number(m[2] || 0);
  const ampm = (m[3] || "").replace(/\./g, "");
  if (!m[2] && !ampm) return null; // a bare number ("2 Broadway") isn't a time
  if (h > 23 || min > 59) return null;
  if (ampm === "pm" && h < 12) h += 12;
  if (ampm === "am" && h === 12) h = 0;
  return { h, m: min };
}

/** The next moment at h:m (today, or tomorrow if that's passed). */
function nextAt({ h, m }, now) {
  const d = new Date(now);
  d.setHours(h, m, 0, 0);
  if (d < now) d.setDate(d.getDate() + 1);
  return d;
}

/**
 * text -> what the rider asked for, or null when it isn't a request (plain place names stay searches).
 * { kind: "trip"|"replan"|"entrance"|"nearby", to, saved, arriveBy, departAt, avoid, stepFree, pick, nearby, note }
 */
export function parseRequest(text, now = new Date()) {
  const q = ` ${String(text || "").toLowerCase().replace(/[’']/g, "'").replace(/[?!.]+$/g, "").replace(/\s+/g, " ").trim()} `;
  if (!q.trim()) return null;
  if (/\b(cancel+ed|missed|delayed|broke down|not coming|isn't coming)\b/.test(q) && /\b(train|bus|ferry|subway)\b/.test(q)
      || /\b(another|a different|other) (route|way)\b/.test(q)) {
    return { kind: "replan" };
  }
  if (/\bwhich (subway |station )?(entrance|exit|stairs|elevator)\b/.test(q)) return { kind: "entrance" };
  const near = q.match(/\b(?:find|show|any|where's|where is)?\s*(?:me )?(?:a |an |some )?(.+?) near (my destination|the destination|there|me|here)\b/);
  if (near) {
    const kind = NEARBY_WORDS.find(([, re]) => re.test(near[1]));
    if (kind) {
      const filtered = /\b(vegetarian|vegan|halal|kosher|cheap)\b/.exec(near[1]);
      return { kind: "nearby", nearby: kind[0], at: /me|here/.test(near[2]) ? "here" : "destination", note: filtered ? "unfiltered" : null };
    }
  }
  const out = { kind: "trip", to: null, saved: null, arriveBy: null, departAt: null, avoid: [], stepFree: false, pick: null };
  let flagged = false;
  const before = q.match(/\b(?:before|by|no later than)\s+([^,]+)/);
  if (before && timeOf(before[1])) { out.arriveBy = nextAt(timeOf(before[1]), now); flagged = true; }
  const leave = q.match(/\b(?:at|leaving at|leave at|depart(?:ing)? at|around)\s+([^,]+)/);
  if (!out.arriveBy && leave && timeOf(leave[1])) { out.departAt = nextAt(timeOf(leave[1]), now); flagged = true; }
  if (/\b(without|no|avoid(?:ing)?|not by|don't take|not on)\b[^,]*\bbus(es)?\b/.test(q)) { out.avoid.push("bus"); flagged = true; }
  if (/\b(without|no|avoid(?:ing)?)\b[^,]*\b(lirr|commuter rail|long island rail)/.test(q)) { out.avoid.push("rail"); flagged = true; }
  if (/\b(without|no|avoid(?:ing)?)\b[^,]*\bferr(y|ies)\b/.test(q)) { out.avoid.push("ferry"); flagged = true; }
  if (/\b(step[- ]free|wheelchair|accessible|no stairs|elevators?)\b/.test(q)) { out.stepFree = true; flagged = true; }
  if (/\b(cheapest|cheaply|lowest fare|cheaper)\b/.test(q)) { out.pick = "cheapest"; flagged = true; }
  else if (/\b(less|least|minimal|minimum|little) walking\b|\bwalk less\b/.test(q)) { out.pick = "least_walking"; flagged = true; }
  else if (/\b(fewest|fewer|no|least) (transfers|changes)\b/.test(q)) { out.pick = "fewest_transfers"; flagged = true; }
  // Where to: "... to <place>", "take me home", "get me to work".
  const dest = q.match(/\b(?:get me to|take me to|take me|get me|go to|way to|route to|directions to|trip to|get to|to)\s+(.+?)\s*$/);
  let place = dest ? dest[1].replace(OPTION_START, "").trim() : "";
  place = place.replace(/^the (?=(cheapest|fastest))/, "").replace(/^(the )?(cheapest|fastest|quickest|best) (way|route) to /, "").trim();
  const asksRoute = /\b(get me|take me|route|way|directions|how do i get|go to|trip)\b/.test(q);
  if (/\btake me home\b|\bget me home\b|\bgo home\b/.test(q)) place = "home";
  for (const [kind, re] of Object.entries(SAVED)) if (re.test(place)) { out.saved = kind; place = ""; }
  out.to = place || null;
  if (!out.to && !out.saved && !flagged) return null;
  if (!out.to && !out.saved && !asksRoute && !flagged) return null;
  if (!flagged && !asksRoute) return null; // just a place name: leave it to the search box
  return out;
}

/** The /plan/ link for a request: the text rides along as ?ask= and the planner applies it. */
export function askUrl(text) {
  return `/plan/?ask=${encodeURIComponent(String(text || "").trim())}`;
}
