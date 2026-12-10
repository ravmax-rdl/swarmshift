import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { COLOR_TOKENS, tokenColor } from "../src/design/tokens";

const css = readFileSync(new URL("../src/app.css", import.meta.url), "utf8");

// The --ss-* properties of one rule block, by name.
function block(selector: string): Map<string, string> {
  const start = css.indexOf(`${selector} {`);
  const body = css.slice(start, css.indexOf("}", start));
  return new Map([...body.matchAll(/--ss-([\w-]+):\s*(#[0-9a-f]{6});/g)].map((m) => [m[1]!, m[2]!]));
}

test("app.css and tokens.ts carry the same colours, light and dark", () => {
  const light = block(":root");
  const dark = block(".dark");
  expect([...light.keys()].sort()).toEqual(Object.keys(COLOR_TOKENS).sort());
  expect([...dark.keys()].sort()).toEqual(Object.keys(COLOR_TOKENS).sort());
  for (const [name, [l, d]] of Object.entries(COLOR_TOKENS)) {
    expect({ name, value: light.get(name) }).toEqual({ name, value: l });
    expect({ name, value: dark.get(name) }).toEqual({ name, value: d });
  }
});

test("a token is a PixiJS number in either theme", () => {
  expect(tokenColor("accent-default", "light")).toBe(0xff6b00);
  expect(tokenColor("bg-default", "dark")).toBe(0x0a0a0a);
});
