// Keeping a page's choices in its address (?line=A and the like) without needless history changes.
//
// BUG-40: `/stops/` called history.replaceState every time its module first ran, even when the
// address stayed the same. That is a same-document navigation while the page is still loading;
// Firefox under the Browser tests twice never reported the page's `load` event afterwards. Only
// change the address when it really changes, which is also all a rider can notice.

/** Replace the current history entry with `url` (a URL or string) if it differs from the address
 *  shown now. Returns true when it changed the address. `win` is for tests. */
export function replaceUrl(url, win = globalThis.window) {
  if (!win || !win.history || !win.location) return false;
  const next = new URL(String(url), win.location.href);
  if (next.href === win.location.href) return false;
  win.history.replaceState(win.history.state ?? null, "", next.href);
  return true;
}
