// Pure helpers for the line comparison (kept apart from the page so tests can import them).

/** Best and worst line for a metric among the selected ones (ignoring missing values). */
export function extremes(values, higherBetter) {
  const known = values.filter(([, v]) => v !== null && v !== undefined);
  if (known.length < 2) return { best: null, worst: null };
  const sorted = [...known].sort((a, b) => (higherBetter ? b[1] - a[1] : a[1] - b[1]));
  if (sorted[0][1] === sorted[sorted.length - 1][1]) return { best: null, worst: null };
  return { best: sorted[0][0], worst: sorted[sorted.length - 1][0] };
}

