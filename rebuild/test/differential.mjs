/**
 * Run the rebuild and the original compiled code on the same generated inputs
 * and compare every output.
 *
 * The original is the untouched v19.2.0 bundle, loaded as an ES module (see
 * ../../scripts/setup_oracle.py). Inputs are generated from a seeded grammar
 * of titles, tokens, configurations and clocks, so a run is reproducible:
 *
 *   node test/differential.mjs [--cases 20000] [--seed 1] [--json results.json]
 *
 * Two fields are normalized before comparing, because neither can match by
 * design: attachment ids are random in both, and time spent is filed under
 * the wall-clock date in both (so they match unless a run crosses midnight).
 */

import { parseArgs } from "node:util";
import { writeFileSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const { values: args } = parseArgs({
  options: {
    cases: { type: "string", default: "20000" },
    seed: { type: "string", default: "1" },
    json: { type: "string" },
    oracle: { type: "string", default: resolve(here, "../../work/oracle/bundle/chunk-FBPO4KF2.js") },
    show: { type: "string", default: "3" },
    rebuild: { type: "string", default: resolve(here, "../src/short-syntax.js") },
  },
});

const oracleModule = await import(pathToFileURL(args.oracle).href);
oracleModule.i(); // the bundle's lazy module initialiser
const original = oracleModule.e;
const { parseShortSyntax } = await import(pathToFileURL(args.rebuild).href);

// --- seeded generator -------------------------------------------------------

function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const random = rng(Number(args.seed));
const pick = (list) => list[Math.floor(random() * list.length)];
const chance = (p) => random() < p;
const some = (list, max) => Array.from({ length: Math.floor(random() * (max + 1)) }, () => pick(list));

const WORDS = ["Write", "report", "call", "mom", "fix", "bug", "review", "PR", "C++", "C#", "email", "Bob",
  "meeting", "notes", "and", "for", "with", "the", "on", "plan", "2024", "3", "v2.1", "a-b", "[draft]",
  "budget", "Q4", "x", "déjà", "naïve", "50", "75", "a+b", "#", "@", "!", "(see", "doc)", "|"];
const TIMES = ["1h", "30m", "1.5h", "2h 30m", "t20m", "1h/2h", "30m/", "30m/ 2h", "/2h", "45m", "90m", "1h30m",
  "10m 5m", "0.25h", "1h/", "15m/1h 30m", "5h", "t1h", "3m"];
const TAGS = ["#work", "#Work", "#WORK", "#urgent", "#123", "#a#b", "#déjà", "#home-office", "#(x)", "#", "#work.",
  "#new-tag", "#Urgent", "#q4"];
const PROJECTS = ["+Q4", "+q4 planning", "+Q4 Plan", "+Foo", "+Foo Bar", "+fo", "+ notaproject", "+unknown",
  "+Inbox", "+Old", "+foo bar baz", "+Q4 Planning notes", "+C", "+Foo Bar baz", "+foobar"];
const DUES = ["@today", "@tomorrow", "@fri", "@friday 3pm", "@monday 9:30", "@next week", "@in 2 days", "@15/10",
  "@oct 15", "@16", "@3pm", "@daily", "@every monday 6pm", "@every 2 weeks", "@every 15th", "@weekly",
  "@every weekday 9am", "@every 3 days", "@yearly", "@every 31st", "@25", "@noon", "@every day 7am",
  "@every 2 mondays", "@monthly 9am", "@every 1 week", "@annually", "@dec 31", "@jan 2 75", "@sat 10am",
  "@every 40th", "@tonight", "@later", "@every friday.", "@daily,", "@9", "@24", "@every friday 9am",
  "@weekly 9am", "@every wednesday 2pm", "@monthly 8am", "@every 31st 9am", "@yearly 7am"];
const DEADLINES = ["!tomorrow", "!friday", "!next monday 5pm", "!12", "!asap", "!oct 20", "!in 3 days"];
const URLS = ["https://example.com", "www.example.org", "https://x.com/a/report.pdf", "file:///tmp/a.png",
  "[spec](https://docs.example.com/spec)", "https://a.com/path?q=1.", "https://x.com/dir/",
  "[img](https://x.com/p.jpg)", "http://a.b/c(d)"];
const CLOCKS = [
  new Date(2026, 9, 18, 9, 30), // Sunday morning
  new Date(2026, 9, 16, 23, 50), // Friday near midnight
  new Date(2026, 0, 31, 12, 0), // month end
  new Date(2024, 1, 29, 8, 0), // leap day
  new Date(2026, 11, 31, 18, 0), // year end
  new Date(2026, 6, 15, 15, 0), // a Wednesday afternoon
];
const EXISTING_TAGS = [{ id: "t-work", title: "work" }, { id: "t-urgent", title: "Urgent" }, { id: "t-123", title: "123" }];
const EXISTING_PROJECTS = [
  { id: "p-q4", title: "Q4 Planning" }, { id: "p-foo", title: "Foo" }, { id: "p-foobar", title: "Foo Bar" },
  { id: "p-inbox", title: "Inbox", isHiddenFromMenu: true }, { id: "p-old", title: "Old", isArchived: true },
  { id: "p-c", title: "C" }, { id: "p-fbb", title: "Foo Bar Bazooka" },
];

function generate() {
  const parts = [...some(WORDS, 3)];
  if (chance(0.5)) parts.push(pick(TIMES));
  if (chance(0.5)) parts.push(...some(TAGS, 2));
  if (chance(0.4)) parts.push(pick(PROJECTS));
  if (chance(0.5)) parts.push(pick(DUES));
  if (chance(0.25)) parts.push(pick(DEADLINES));
  if (chance(0.25)) parts.push(pick(URLS));
  for (let i = parts.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [parts[i], parts[j]] = [parts[j], parts[i]];
  }
  const glue = () => (chance(0.1) ? "  " : chance(0.05) ? "" : " ");
  let title = parts.reduce((acc, p, i) => (i ? acc + glue() + p : p), "");
  if (chance(0.05)) title = " " + title + " ";
  const task = {
    title,
    tagIds: chance(0.3) ? some(EXISTING_TAGS.map((t) => t.id), 2) : [],
    ...(chance(0.1) ? { issueId: "ISSUE-1" } : {}),
    ...(chance(0.1) ? { attachments: [{ path: "https://example.com" }] } : {}),
    ...(chance(0.1) ? { timeSpentOnDay: { "2026-01-01": 60000 } } : {}),
  };
  const config = {
    isEnableDue: chance(0.85),
    isEnableDeadline: chance(0.6),
    isEnableProject: chance(0.85),
    isEnableTag: chance(0.85),
    urlBehavior: pick(["extract", "extract", "keep", undefined, "link"]),
  };
  return {
    task, config,
    tags: chance(0.95) ? EXISTING_TAGS : undefined,
    projects: chance(0.95) ? EXISTING_PROJECTS : undefined,
    now: pick(CLOCKS),
    mode: chance(0.2) ? "replace" : "combine",
    allowRepeat: chance(0.6),
  };
}

// --- compare ------------------------------------------------------------------

const normalize = (value) =>
  JSON.parse(JSON.stringify(value ?? null, (key, v) => (key === "id" && typeof v === "string" && v.length === 21 ? "<id>" : v)));

function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.keys(value).sort().map((k) => [k, canonical(value[k])]));
  }
  return value;
}

async function run(fn, input) {
  // Each side gets its own deep copy: the parser must not depend on mutation.
  const copy = structuredClone(input);
  try {
    return { value: normalize(await fn(copy.task, copy.config, copy.tags, copy.projects, copy.now, copy.mode, copy.allowRepeat)) };
  } catch (error) {
    return { error: String(error?.message ?? error) };
  }
}

function differingKeys(a, b) {
  if (a.error || b.error) return ["(exception)"];
  if (a.value === null || b.value === null) return ["(one side found nothing)"];
  const keys = new Set([...Object.keys(a.value), ...Object.keys(b.value)]);
  const out = [];
  for (const k of keys) {
    if (k === "taskChanges") {
      const sub = new Set([...Object.keys(a.value.taskChanges || {}), ...Object.keys(b.value.taskChanges || {})]);
      for (const s of sub) {
        if (JSON.stringify(canonical(a.value.taskChanges?.[s])) !== JSON.stringify(canonical(b.value.taskChanges?.[s]))) out.push(`taskChanges.${s}`);
      }
    } else if (JSON.stringify(canonical(a.value[k])) !== JSON.stringify(canonical(b.value[k]))) out.push(k);
  }
  return out;
}

const total = Number(args.cases);
const show = Number(args.show);
let same = 0;
const byField = new Map();
const examples = new Map();
const tokensSeen = { found: 0, nothing: 0 };

for (let i = 0; i < total; i++) {
  const input = generate();
  const [a, b] = await Promise.all([run(original, input), run(parseShortSyntax, input)]);
  if (a.value === null && !a.error) tokensSeen.nothing++;
  else tokensSeen.found++;
  if (JSON.stringify(canonical(a)) === JSON.stringify(canonical(b))) {
    same++;
    continue;
  }
  for (const field of differingKeys(a, b)) {
    byField.set(field, (byField.get(field) ?? 0) + 1);
    if ((examples.get(field) ?? []).length < show) {
      examples.set(field, [...(examples.get(field) ?? []), { case: i, title: input.task.title, now: input.now, config: input.config, original: a, rebuild: b }]);
    }
  }
}

const summary = {
  seed: Number(args.seed),
  cases: total,
  identical: same,
  identical_share: same / total,
  original_found_something: tokensSeen.found,
  original_found_nothing: tokensSeen.nothing,
  mismatches_by_field: Object.fromEntries([...byField].sort((x, y) => y[1] - x[1])),
};
console.log(JSON.stringify(summary, null, 2));
for (const [field, list] of examples) {
  console.log(`\n--- ${field}`);
  for (const ex of list) console.log(JSON.stringify(ex));
}
if (args.json) writeFileSync(args.json, JSON.stringify({ summary, examples: Object.fromEntries(examples) }, null, 2) + "\n");
process.exitCode = same === total ? 0 : 1;
