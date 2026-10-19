/**
 * Can the differential test tell a wrong rebuild from a right one?
 *
 * Each mutant changes one small thing in a copy of src/ and reruns the
 * differential test. A mutant the test fails to notice means the generated
 * inputs never exercise that behavior.
 *
 *   node test/mutants.mjs [--cases 5000]
 */
import { cpSync, mkdtempSync, readFileSync, writeFileSync, rmSync, symlinkSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";
import { parseArgs } from "node:util";

const here = dirname(fileURLToPath(import.meta.url));
const { values: args } = parseArgs({ options: { cases: { type: "string", default: "5000" } } });

const MUTANTS = [
  ["short-syntax.js", "(!numeric || (at > 0 && !task.issueId))", "true", "a #123 at the start is not a tag"],
  ["short-syntax.js", "a.length - b.length", "b.length - a.length", "shortest project title wins"],
  ["short-syntax.js", "find(sameWords) || find(startsLike)", "find(startsLike)", "exact project words beat prefixes"],
  ["short-syntax.js", "!isDeadline || !prev || prev === \" \"", "true", "a glued ! is not a deadline"],
  ["short-syntax.js", "+number[0] <= 24", "+number[0] <= 23", "a bare @24 is an hour"],
  ["short-syntax.js", "if (at.getTime() <= now.getTime()) at.setDate", "if (at.getTime() < now.getTime()) at.setDate", "a past bare hour moves to tomorrow"],
  ["short-syntax.js", "if (typeof spent === \"string\")", "if (false)", "30m/ logs time spent"],
  ["short-syntax.js", "if (doubleSpace !== -1) buffer.remove", "if (false) buffer.remove", "a project cut collapses a double space"],
  ["short-syntax.js", "ranges.unshift(...buffer.rawRanges(link.index, link.index + 1)); // \"[\"", "", "the [ of a markdown link is reported"],
  ["short-syntax.js", "jpeg|jpg|gif|png", "jpeg|gif|png", "jpg links are images"],
  ["short-syntax.js", "if (passed) year += 1;", "", "a passed two-digit-year date moves to next year"],
  ["recurrence.js", "every === 1", "every === 2", "every 1 week is a preset"],
  ["recurrence.js", "day < 1 || day > 31", "day < 1 || day > 30", "every 31st is valid"],
  ["recurrence.js", "due.setDate(due.getDate() + 7)", "due.setDate(due.getDate() + 1)", "a missed weekly time moves a week"],
  ["recurrence.js", "skipWeekend(at);", "", "every weekday skips weekends"],
  ["recurrence.js", "/^[.,;:!?]/.test(after)", "false", "a repeat token before punctuation takes its spaces"],
  ["text-buffer.js", "while (e > s && WHITESPACE.test(this.original[e - 1])) e--;", "", "ranges drop trailing spaces"],
  ["text-buffer.js", "if (chars.length && pendingSpaceAt === -1)", "if (pendingSpaceAt === -1)", "collapse drops leading spaces"],
];

const results = [];
for (const [file, from, to, behavior] of MUTANTS) {
  const dir = mkdtempSync(join(tmpdir(), "mutant-"));
  cpSync(resolve(here, "../src"), join(dir, "src"), { recursive: true });
  symlinkSync(resolve(here, "../node_modules"), join(dir, "node_modules"), "junction");
  const target = join(dir, "src", file);
  const text = readFileSync(target, "utf8");
  if (!text.includes(from)) throw new Error(`mutant anchor not found in ${file}: ${from}`);
  writeFileSync(target, text.replace(from, to));
  const run = spawnSync(process.execPath, [resolve(here, "differential.mjs"), "--cases", args.cases, "--show", "0",
    "--rebuild", join(dir, "src", "short-syntax.js")], { encoding: "utf8" });
  const summary = JSON.parse(run.stdout.slice(0, run.stdout.indexOf("\n}") + 2));
  results.push({ behavior, caught: summary.identical < summary.cases, mismatches: summary.cases - summary.identical });
  rmSync(dir, { recursive: true, force: true });
}
for (const r of results) console.log(`${r.caught ? "caught " : "MISSED "} ${String(r.mismatches).padStart(6)}  ${r.behavior}`);
const caught = results.filter((r) => r.caught).length;
console.log(`\n${caught} of ${results.length} planted bugs caught`);
process.exitCode = caught === results.length ? 0 : 1;
