import { expect, test } from "bun:test";
import { layoutFor } from "../src/design/viewport";

test("the layout follows the md and xl breakpoints", () => {
  expect(layoutFor(375)).toBe("narrow");
  expect(layoutFor(767)).toBe("narrow");
  expect(layoutFor(768)).toBe("medium");
  expect(layoutFor(1279)).toBe("medium");
  expect(layoutFor(1280)).toBe("wide");
  expect(layoutFor(1440)).toBe("wide");
});
