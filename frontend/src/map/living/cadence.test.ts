import { expect, test } from "vitest";
import { cadence } from "./cadence";

test.each([60, 75, 90, 120, 144, 165])("keeps the average rate at %i Hz", (hz) => {
  for (const fps of [15, 30, 60]) {
    const ready = cadence();
    let count = 0;
    for (let i = 0; i < hz * 10; i++) {
      if (ready(Math.round((i * 10000) / hz) / 10, fps)) count++;
    }
    expect(count).toBe(fps * 10);
  }
});

test("input, resume and missed deadlines start promptly without catch-up bursts", () => {
  const ready = cadence();
  expect(ready(0, 30)).toBe(true);
  expect(ready(8, 30)).toBe(false);
  expect(ready(16, 60)).toBe(true);
  expect(ready(24, 60)).toBe(false);
  expect(ready(32, 60, true)).toBe(true);
  expect(ready(1000, 60)).toBe(true);
  expect(ready(1008, 60)).toBe(false);
  expect(ready(1016.7, 60)).toBe(true);
});
