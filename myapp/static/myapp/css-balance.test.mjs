// A lost "}" (a bad merge, say) puts everything after it inside the last block, and the page doesn't visibly break:
// #306 nearly showed the new route cards only to riders with reduced motion on.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const DIR = import.meta.dirname;

/** The line where a block closes that was never opened, or the last one never closed; null when they all match. */
function unbalancedLine(css) {
  const code = css.replace(/\/\*[\s\S]*?\*\/|"[^"\n]*"|'[^'\n]*'/g, (text) => text.replace(/[^\n]/g, " "));
  const open = [];
  let line = 1;
  for (const char of code) {
    if (char === "\n") line += 1;
    else if (char === "{") open.push(line);
    else if (char === "}" && open.pop() === undefined) return line;
  }
  return open.length ? open.at(-1) : null;
}

test("the check finds a missing and an extra brace, and ignores comments and strings", () => {
  assert.equal(unbalancedLine('/* { */\n.a::before { content: "}"; }\n'), null);
  assert.equal(unbalancedLine("@media print {\n.a { color: red; }\n.b { color: red; }"), 1);
  assert.equal(unbalancedLine(".a { color: red; }\n}"), 2);
});
for (const file of fs.readdirSync(DIR).filter((name) => name.endsWith(".css"))) {
  test(`${file}: every block is closed`, () => {
    assert.equal(unbalancedLine(fs.readFileSync(path.join(DIR, file), "utf8")), null);
  });
}
