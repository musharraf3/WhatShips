/**
 * The duration helper on its own, against the original compiled helper.
 * Short syntax only ever hands it values with an "m" or "h" unit, so the
 * other rules (bare numbers, "1:30", "1h 30") are checked here directly.
 */
import { parseArgs } from "node:util";
import { resolve, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { durationToMs } from "../src/durations.js";

const here = dirname(fileURLToPath(import.meta.url));
const { values: args } = parseArgs({ options: {
  cases: { type: "string", default: "50000" },
  oracle: { type: "string", default: resolve(here, "../../work/oracle/bundle/chunk-VEASA2QX.js") },
} });
const original = await import(pathToFileURL(args.oracle).href);
original.c();
const reference = original.a;

let seed = 7;
const random = () => ((seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff);
const pick = (s) => s[Math.floor(random() * s.length)];
const ALPHABET = "0123456789..,:hmsHMS dx";
const FIXED = ["", "3", "8", "9", "90", "2.5", "1,5h", "1:30", "12:05", "1h 30", "1h30", "30m 15", "45s", "1h 2m 3s",
  "1h 30m 20s", "h", "m30", "0.5", ".5h", "1.2.3h", " 2h ", "1H", "100", "1:3", "1h 1h"];
let same = 0;
const cases = [...FIXED, ...Array.from({ length: Number(args.cases) }, () =>
  Array.from({ length: 1 + Math.floor(random() * 8) }, () => pick(ALPHABET)).join(""))];
const misses = [];
for (const c of cases) {
  const a = reference(c), b = durationToMs(c);
  if (Object.is(a, b)) same++;
  else if (misses.length < 10) misses.push({ input: c, original: a, rebuild: b });
}
console.log(JSON.stringify({ cases: cases.length, identical: same, misses }, null, 2));
process.exitCode = same === cases.length ? 0 : 1;
