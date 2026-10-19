// Readable examples of the rebuilt short syntax. These need no download; the
// differential and upstream suites (see README) are the real evidence.
import { test } from "node:test";
import assert from "node:assert/strict";
import { parseShortSyntax } from "../src/short-syntax.js";

const NOW = new Date(2026, 9, 18, 9, 30); // Sunday 18 Oct 2026, 09:30
const CONFIG = { isEnableDue: true, isEnableDeadline: true, isEnableProject: true, isEnableTag: true, urlBehavior: "extract" };
const TAGS = [{ id: "t-work", title: "work" }];
const PROJECTS = [{ id: "p-q4", title: "Q4 Planning" }];
const parse = (title, extra = {}) =>
  parseShortSyntax({ title, tagIds: [], ...extra }, CONFIG, TAGS, PROJECTS, NOW, "combine", true);

test("estimate, tag, project and due date in one title", async () => {
  const r = await parse("Write report 1h #work +Q4 @friday 3pm");
  assert.equal(r.taskChanges.title, "Write report");
  assert.equal(r.taskChanges.timeEstimate, 60 * 60 * 1000);
  assert.deepEqual(r.taskChanges.tagIds, ["t-work"]);
  assert.equal(r.projectId, "p-q4");
  assert.equal(new Date(r.taskChanges.dueWithTime).toString(), new Date(2026, 9, 23, 15, 0).toString());
  assert.deepEqual(r.parsedRanges.map((x) => x.type), ["estimate", "tag", "project", "due"]);
});

test("time spent and estimate", async () => {
  const r = await parse("Fix bug 30m/2h");
  assert.equal(r.taskChanges.timeEstimate, 2 * 60 * 60 * 1000);
  assert.deepEqual(Object.values(r.taskChanges.timeSpentOnDay), [30 * 60 * 1000]);
});

test("unknown tags are queued for creation", async () => {
  const r = await parse("Plan trip #travel");
  assert.deepEqual(r.newTagTitles, ["travel"]);
  assert.equal(r.taskChanges.title, "Plan trip");
});

test("a repeat phrase sets the rule and the first date", async () => {
  const r = await parse("Call mom @every monday 6pm");
  assert.deepEqual(r.repeat, { type: "PRESET", quickSetting: "WEEKLY_CURRENT_WEEKDAY" });
  assert.equal(r.taskChanges.dueTimeStr, "18:00");
  assert.equal(new Date(r.taskChanges.dueWithTime).getDay(), 1);
});

test("links become attachments", async () => {
  const r = await parse("Read https://example.com/docs/spec.pdf today");
  assert.equal(r.taskChanges.title, "Read today");
  assert.equal(r.attachments[0].title, "spec");
  assert.equal(r.attachments[0].type, "LINK");
});

test("glued symbols are not tokens: C++ and C# stay in the title", async () => {
  assert.equal(await parse("Learn C++ and C#"), undefined);
});
