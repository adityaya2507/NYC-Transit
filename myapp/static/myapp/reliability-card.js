// "How reliable each line has been": the Status page's history card (/api/reliability/).
// The numbers are our own record of the MTA's status feed, so the card says what they
// measure and how much data they rest on, and stays quiet until there's enough of it.

import { LINE_ORDER, bullet, el, longName } from "./components.js";
import { locale, t } from "./i18n.js";
import { getJSON } from "./shell.js";

const box = document.getElementById("reliability");
const DAYS = 30;
let data = null;

const pct = (share) => new Intl.NumberFormat(locale(), { style: "percent", maximumFractionDigits: share < 0.1 ? 1 : 0 }).format(share);

function render() {
  const body = document.getElementById("reliability-body");
  if (!data) return;
  const since = data.collecting_since ? new Date(data.collecting_since).toLocaleDateString(locale(), { month: "short", day: "numeric" }) : null;
  if (!data.enough) {
    body.replaceChildren(el("p", "meta", since ? t("rel.collecting", { since, n: data.snapshots }) : t("rel.none")));
    return;
  }
  const rows = Object.entries(data.lines)
    .filter(([route]) => LINE_ORDER.includes(route))
    .sort((a, b) => b[1].problem_share - a[1].problem_share || LINE_ORDER.indexOf(a[0]) - LINE_ORDER.indexOf(b[0]));
  const list = el("ol", "rel-list");
  rows.forEach(([route, r]) => {
    const li = el("li", "rel-row");
    const bar = el("span", "rel-bar");
    bar.setAttribute("aria-hidden", "true");
    for (const [cls, share] of [["good", r.good_share], ["planned", r.planned_share], ["bad", r.problem_share]]) {
      if (share <= 0) continue;
      const seg = el("span", `rel-${cls}`);
      seg.style.flexGrow = String(share);
      bar.append(seg);
    }
    const label = el("span", "rel-label", t("rel.problems", { share: pct(r.problem_share) }));
    li.setAttribute("aria-label", t("rel.rowLabel", { line: longName(route), problems: pct(r.problem_share), planned: pct(r.planned_share) }));
    li.append(bullet(route, "small"), bar, label);
    list.append(li);
  });
  body.replaceChildren(list, el("p", "meta", t("rel.method", { days: data.days, since, n: data.snapshots })));
}

async function load() {
  try {
    data = await getJSON(`/api/reliability/?days=${DAYS}`, { retries: 0 });
    box.hidden = false;
    render();
  } catch (_) {
    box.hidden = true; // history is extra: no card beats a broken one
  }
}

if (box) {
  load();
  document.getElementById("lang")?.addEventListener("change", () => setTimeout(render, 0));
}
