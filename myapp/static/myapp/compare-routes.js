// Promote a comparable bus connection only when it replaces a long access walk.
// Keep all routes, real fastest labels and explicit rider preferences intact.
export function compareOrder(options, allowBus) {
  const [lead] = options;
  if (!allowBus || !lead || lead.walk_only || !Number.isFinite(lead.arrive_at)) return options;
  const access = (option) => option.legs?.[0]?.kind === "walk" ? option.legs[0].minutes : 0;
  if (access(lead) < 30) return options;
  const feeders = options.filter((o) => !o.walk_only && !o.over_max_walk &&
    o.legs?.find((l) => l.kind === "ride")?.mode === "bus" &&
    Number.isFinite(o.arrive_at) && o.arrive_at <= lead.arrive_at + 15 * 60 &&
    access(o) <= access(lead) / 2 && o.walk_m < lead.walk_m);
  feeders.sort((a, b) => a.arrive_at - b.arrive_at || a.walk_m - b.walk_m);
  const best = feeders[0];
  return best ? [best, ...options.filter((o) => o !== best)] : options;
}
