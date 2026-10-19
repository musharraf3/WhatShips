/**
 * Super Productivity's short syntax, rebuilt from its compiled release.
 *
 *   "Write report 1h #work +Q4 @friday 3pm"
 *     -> title "Write report", estimate 1h, tag work, project Q4, due Friday 15:00
 *
 * Written from the minified JavaScript in the v19.2.0 Linux release
 * (chunk-FBPO4KF2.js), found with REA, without reading the original
 * TypeScript. The aim is the same output for the same input, quirks included;
 * test/differential.mjs checks that against the compiled original.
 *
 * Tokens are cut from the title in a fixed order: time, due date, deadline,
 * project, tags, links. Each cut is reported as a range in the text the user
 * typed, so an editor can highlight it.
 */

import { casual } from "chrono-node";
import { TextBuffer } from "./text-buffer.js";
import { durationToMs, localDateKey } from "./durations.js";
import { applyRepeat, parseRepeatPhrase } from "./recurrence.js";

const PROJECT = "+";
const TAG = "#";
const DUE = "@";
const DEADLINE = "!";

// The characters that start a token. Tag, due and deadline text runs until one
// of them. (The compiled build writes this class as "(\+|\#|\@|\!)", so "(",
// ")" and "|" also end a token. Kept for fidelity.)
const TOKEN_STARTERS = "(\\+|\\#|\\@|\\!)";

/** "1h", "30m 15m", "1h/2h" (spent/estimate), optionally after "t". */
export const TIME_PATTERN = new RegExp(
  String.raw`(?:\s|^)t?((?:\d+(?:\.\d+)?[mh]\s*)+)(?:\s*\/((?:\s*\d+(?:\.\d+)?[mh])+)?)?(?=\s|$)`,
);
// "+Q4 Planning", up to the next tag, due token or time.
const PROJECT_PATTERN = new RegExp(`\\+(?!\\s)((?:(?!\\s+(?:\\#|\\@|t?\\d+[mh]\\b)).)+)`);
const TAG_PATTERN = new RegExp(`\\#[^${TOKEN_STARTERS}|\\s]+`, "gi");
const DUE_PATTERN = new RegExp(`\\@[^${TOKEN_STARTERS}]+`, "gi");
const DEADLINE_PATTERN = new RegExp(`\\![^${TOKEN_STARTERS}]+`, "gi");
const URL_PATTERN = new RegExp(String.raw`(?:(?:https?|file)://\S+|www\.\S+?)(?=\s|$)`, "gi");
const MARKDOWN_LINK = /\[([^\]]+)\]\(([^()]*(?:\([^()]*\)[^()]*)*)\)/g;

/**
 * chrono's casual parser with one adjustment found in the build. A date that
 * ends in " 50" to " 99" ("@oct 15 75") has that number dropped from the
 * match, and the year is set to this year, or next year when the date has
 * already passed. The year comes from the wall clock, not from `now`.
 */
const chrono = (() => {
  const parser = casual.clone();
  parser.refiners.push({
    refine: (_context, results) => {
      for (const result of results) {
        const cut = result.text.search(/ [5-9][0-9]$/);
        if (cut === -1) continue;
        result.text = result.text.slice(0, cut);
        const ref = result.refDate;
        const day = result.start.get("day");
        const month = result.start.get("month");
        let year = new Date().getFullYear();
        const passed = (month && month < ref.getMonth() + 1) || (month === ref.getMonth() + 1 && day && day < ref.getDate());
        if (passed) year += 1;
        result.start.assign("year", year);
      }
      return results;
    },
  });
  return parser;
})();

/** Remove `text` (first match) from the buffer; returns its original ranges. */
function cut(buffer, text, from = 0) {
  const at = buffer.text.indexOf(text, from);
  if (at === -1) return [];
  const ranges = buffer.rawRanges(at, at + text.length);
  buffer.remove(at, at + text.length);
  buffer.trim();
  return ranges;
}

// ---------------------------------------------------------------------------
// Time: "1h" sets the estimate; "30m/2h" logs 30m spent today, estimate 2h.

function parseTime(task, buffer) {
  if (!buffer.text) return null;
  const match = TIME_PATTERN.exec(buffer.text);
  if (!match) return null;
  const [whole, first, second] = match;
  const ranges = buffer.rawRanges(match.index, match.index + whole.length);
  buffer.remove(match.index, match.index + whole.length);
  buffer.trim();

  const spent = whole.includes("/") ? first : null;
  const estimate = spent === null ? first : second;
  const total = (s) => s.split(/\s+/g).reduce((sum, part) => sum + durationToMs(part), 0);
  const changes = {};
  // Time spent is filed under today's date by the wall clock, not under `now`.
  if (typeof spent === "string") changes.timeSpentOnDay = { ...task.timeSpentOnDay, [localDateKey()]: total(spent) };
  if (typeof estimate === "string") changes.timeEstimate = total(estimate);
  return { changes, ranges };
}

// ---------------------------------------------------------------------------
// Due "@..." and deadline "!..." tokens.

function parseDateToken(buffer, now, pattern, isDeadline, allowRepeat = false) {
  if (!buffer.text) return null;
  const text = buffer.text;
  // A deadline "!" only counts at the start or after a space; "@" anywhere.
  const token = [...text.matchAll(pattern)].find((m) => {
    const prev = m.index > 0 ? text.charAt(m.index - 1) : "";
    return !isDeadline || !prev || prev === " ";
  });
  if (!token || !token[0]) return null;
  const tokenText = token[0];
  const tokenAt = token.index ?? 0;

  if (!isDeadline && allowRepeat) {
    const rule = parseRepeatPhrase(tokenText.substring(1));
    if (rule) return applyRepeat(buffer, now, tokenText, rule, chrono);
  }

  const dates = chrono.parse(tokenText, now, { forwardDate: true });
  if (dates.length) {
    const date = dates[0];
    const when = date.start.date().getTime();
    const hasTime = date.start.isCertain("hour");
    // Cut only as far as the date reaches: "@friday and more" keeps "and more".
    const ranges = cut(buffer, tokenText.substring(0, date.index + date.text.length), tokenAt);
    return isDeadline
      ? { changes: { deadlineWithTime: when, deadlineDay: null, hasDeadlineTime: hasTime }, ranges }
      : { changes: { dueWithTime: when, dueDay: null, ...(hasTime ? {} : { hasPlannedTime: false }) }, ranges };
  }

  // No date found: a bare hour up to 24 ("@16") means the next time it is that hour.
  const number = tokenText.match(/\d+/);
  if (number && +number[0] <= 24) {
    const at = new Date(now.getFullYear(), now.getMonth(), now.getDate(), +number[0], 0, 0, 0);
    if (at.getTime() <= now.getTime()) at.setDate(at.getDate() + 1);
    const ranges = cut(buffer, tokenText.substring(0, number.index + number[0].length), tokenAt);
    return isDeadline
      ? { changes: { deadlineWithTime: at.getTime(), deadlineDay: null }, ranges }
      : { changes: { dueWithTime: at.getTime(), dueDay: null }, ranges };
  }
  return null;
}

// ---------------------------------------------------------------------------
// Projects: "+q4" or "+Q4 Plan" picks a project by exact words, else by prefix.

const words = (s) => s.trim().toLowerCase().split(/\s+/);

function indexProject(project) {
  return {
    id: project.id,
    words: words(project.title),
    squashed: project.title.replaceAll(" ", "").toLowerCase(),
    length: project.title.length,
  };
}

const sameWords = (project, typed) =>
  project.words.length === typed.length && project.words.every((w, i) => w === typed[i]);

// One typed word matches the start of the title with spaces removed. Several
// words must match whole words, except the last, which may be a prefix.
const startsLike = (project, typed) =>
  typed.length === 1
    ? project.squashed.startsWith(typed[0])
    : typed.length <= project.words.length &&
      typed.every((w, i) => (i === typed.length - 1 ? project.words[i].startsWith(w) : project.words[i] === w));

function parseProject(task, buffer, projects) {
  if (task.issueId || !buffer.text || !Array.isArray(projects) || projects.length === 0) return null;
  const match = buffer.text.match(PROJECT_PATTERN);
  if (!match || !match[0]) return null;

  const typed = match[0].trim().replace(PROJECT, "");
  // A "+" glued to a word ("C++") is not a project. The build checks this with
  // the spaces stripped out of the typed text, which can only find a
  // single-word token, so multi-word tokens always pass the check.
  const glued = buffer.text.charAt(buffer.text.toLowerCase().lastIndexOf(PROJECT + typed.replaceAll(" ", "").toLowerCase()) - 1);
  if (glued && glued !== " ") return null;

  // Shortest titles first, so "+Fo" prefers "Foo" over "Foo Bar".
  const index = projects.map(indexProject).sort((a, b) => a.length - b.length);
  const longest = index.reduce((max, p) => Math.max(max, p.words.length), 0);
  const wordEnds = [...typed.matchAll(/\S+/g)].map((m) => (m.index ?? 0) + m[0].length);

  // Try the most typed words first, then fewer, so "+Q4 Planning notes"
  // matches "Q4 Planning" and leaves "notes" in the title.
  const find = (matches) => {
    for (let n = Math.min(wordEnds.length, longest); n > 0; n--) {
      const candidate = typed.slice(0, wordEnds[n - 1]);
      const typedWords = words(candidate);
      const hit = index.find((p) => matches(p, typedWords));
      if (hit) return { projectId: hit.id, typedTitle: candidate };
    }
    return null;
  };
  const hit = find(sameWords) || find(startsLike);
  if (!hit) return null;

  const token = PROJECT + hit.typedTitle;
  const at = buffer.text.indexOf(token);
  if (at === -1) return { projectId: hit.projectId, ranges: [] };
  const ranges = buffer.rawRanges(at, at + token.length);
  buffer.remove(at, at + token.length);
  buffer.trim();
  const doubleSpace = buffer.text.indexOf("  ");
  if (doubleSpace !== -1) buffer.remove(doubleSpace, doubleSpace + 1);
  return { projectId: hit.projectId, ranges };
}

// ---------------------------------------------------------------------------
// Tags: "#work" adds an existing tag (any case); unknown tags are created.

function parseTags(task, buffer, tags, mode = "combine") {
  const result = { taskChanges: {}, newTagTitlesToCreate: [], ranges: [], isTitleChanged: false };
  if (!Array.isArray(task.tagIds) || !Array.isArray(tags)) return result;

  const text = buffer.text;
  const found = text.match(TAG_PATTERN);
  if (!found || !found.length) return result;

  const titles = found
    .map((t) => t.trim().replace(TAG, ""))
    .filter((title) => {
      // Like "+", a "#" glued to a word ("C#") is not a tag (judged at its last occurrence).
      const prev = text.charAt(text.lastIndexOf(TAG + title) - 1);
      if (prev && prev !== " ") return false;
      const at = text.trim().lastIndexOf(TAG + title);
      const numeric = /^[0-9]+$/.test(title);
      // "#123" at the very start is an issue reference, never a tag.
      return title.length >= 1 && at !== -1 && (!numeric || (at > 0 && !task.issueId));
    });

  const ids = [];
  for (const title of titles) {
    const tag = tags.find((t) => title.toLowerCase() === t.title.toLowerCase());
    if (tag) ids.push(tag.id);
    else result.newTagTitlesToCreate.push(title);
  }

  if (mode === "replace") {
    const unchanged = task.tagIds.length === ids.length && task.tagIds.every((id, i) => id === ids[i]);
    if (!unchanged) result.taskChanges.tagIds = ids;
  } else {
    const added = ids.filter((id) => !task.tagIds?.includes(id));
    if (added.length) result.taskChanges.tagIds = [...task.tagIds, ...added];
  }

  if (titles.length) {
    for (const title of titles) {
      const token = TAG + title;
      const at = buffer.text.indexOf(token);
      if (at !== -1) {
        result.ranges.push(...buffer.rawRanges(at, at + token.length));
        buffer.remove(at, at + token.length);
      }
    }
    buffer.trim();
    result.isTitleChanged = true;
  }
  return result;
}

// ---------------------------------------------------------------------------
// Links: plain URLs and markdown links become attachments.

/** Last path segment without its extension: "https://x.com/a/report.pdf" -> "report". */
function baseName(url) {
  const trimmed = url.trim();
  const path = trimmed.endsWith("/") ? trimmed.slice(0, -1) : trimmed;
  let name = path.substring(path.lastIndexOf("/") + 1);
  if (name.lastIndexOf(".") !== -1) name = name.substring(0, name.lastIndexOf("."));
  return name;
}

const ID_ALPHABET = "useandom-26T198340PX75pxJACKVERYMINDBUSHWOLF_GQZbfghjklqvwyzrict";
/** A 21-character random id, the same shape as the build's nanoid. */
function newId() {
  let id = "";
  for (let i = 0; i < 21; i++) id += ID_ALPHABET[Math.floor(Math.random() * 64)];
  return id;
}

function toAttachment(url) {
  let path = url.trim().replace(/[.,;!?]+$/, "");
  const isFile = path.startsWith("file://");
  if (!/^(?:https?|file):\/\//.test(path)) path = "//" + path;
  const isImage = /\.(jpeg|jpg|gif|png)$/i.test(path);
  const [type, icon] = isImage ? ["IMG", "image"] : isFile ? ["FILE", "insert_drive_file"] : ["LINK", "bookmark"];
  return { id: newId(), type, path, title: baseName(path), icon };
}

/** Turn "[label](url)" into "label"; returns the urls and the cut ranges. */
function unwrapMarkdownLinks(buffer) {
  if (!buffer.text.includes("](")) return { urls: [], ranges: [] };
  const urls = [];
  const ranges = [];
  for (const link of [...buffer.text.matchAll(MARKDOWN_LINK)].reverse()) {
    const [whole, label, url] = link;
    if (!url) continue;
    urls.unshift(url);
    const tailStart = link.index + 1 + label.length; // "](url)"
    const tailEnd = link.index + whole.length;
    ranges.unshift(...buffer.rawRanges(tailStart, tailEnd));
    buffer.remove(tailStart, tailEnd);
    ranges.unshift(...buffer.rawRanges(link.index, link.index + 1)); // "["
    buffer.remove(link.index, link.index + 1);
  }
  return { urls, ranges };
}

function parseLinks(task, buffer, config) {
  if (!buffer.text || task.issueId) return undefined;
  const before = buffer.text;

  const probe = new TextBuffer(before);
  const { urls: markdownUrls } = unwrapMarkdownLinks(probe);
  const plainUrls = probe.text.match(URL_PATTERN) || [];
  const urls = [...markdownUrls, ...plainUrls];
  if (urls.length === 0 || !config.urlBehavior || config.urlBehavior === "keep") return undefined;

  const known = new Set((task.attachments || []).map((a) => a.path).filter(Boolean));
  const attachments = urls.map(toAttachment).filter((a) => a.path && !known.has(a.path));

  const ranges = [];
  let title = before;
  if (config.urlBehavior === "extract") {
    ranges.push(...unwrapMarkdownLinks(buffer).ranges);
    for (const url of plainUrls) {
      let clean = url.trim().replace(/[.,;!?]+$/, "");
      if (!/^(?:https?|file):\/\//.test(clean)) clean = "//" + clean;
      const literal = (clean.startsWith("//") ? clean.substring(2) : clean).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const hits = [...buffer.text.matchAll(new RegExp(literal, "g"))].map((m) => ({ start: m.index, end: m.index + m[0].length }));
      for (const hit of hits.reverse()) {
        ranges.push(...buffer.rawRanges(hit.start, hit.end));
        buffer.remove(hit.start, hit.end);
      }
    }
    buffer.collapseWhitespace();
    title = buffer.text;
    // A title that was nothing but a link is named after the link.
    if (!title && urls.length > 0) title = baseName(urls[0]) || title;
  }

  const titleChanged = title !== before;
  if (!titleChanged && attachments.length === 0) return undefined;
  return { attachments, title, ranges: titleChanged ? ranges : [] };
}

// ---------------------------------------------------------------------------

/**
 * Parse a task title.
 *
 * @param {{title: string, tagIds?: string[], issueId?: string, timeSpentOnDay?: object, attachments?: object[]}} task
 * @param {{isEnableDue?: boolean, isEnableDeadline?: boolean, isEnableProject?: boolean, isEnableTag?: boolean, urlBehavior?: "keep"|"extract"|string}} config
 * @param {{id: string, title: string}[]} tags            existing tags
 * @param {{id: string, title: string, isArchived?: boolean, isHiddenFromMenu?: boolean}[]} projects
 * @param {Date} now
 * @param {"combine"|"replace"} mode   whether found tags add to or replace task.tagIds
 * @param {boolean} allowRepeat        whether "@daily"-style phrases set a repeat rule
 * @returns {Promise<undefined | {taskChanges: object, newTagTitles: string[], remindAt: null,
 *   projectId?: string, attachments: object[], repeat: object|null, parsedRanges: object[]}>}
 *   undefined when nothing was found
 */
export async function parseShortSyntax(task, config, tags, projects, now = new Date(), mode = "combine", allowRepeat = false) {
  if (!task.title) return undefined;
  if (typeof task.title !== "string") throw new Error("No str");

  const buffer = new TextBuffer(task.title);
  let changes = {};
  let projectId;
  let newTagTitles = [];
  let attachments = [];
  let repeat = null;
  let titleChanged = false;
  const parsedRanges = [];
  const mark = (type, ranges) => ranges.forEach((r) => parsedRanges.push({ type, ...r }));

  if (config.isEnableDue) {
    const time = parseTime(task, buffer);
    if (time) {
      changes = { ...time.changes };
      mark("estimate", time.ranges);
      titleChanged = true;
    }
    const due = parseDateToken(buffer, now, DUE_PATTERN, false, allowRepeat);
    if (due) {
      repeat = due.repeat || null;
      changes = { ...changes, ...due.changes };
      mark("due", due.ranges);
      titleChanged = true;
    }
  }

  if (config.isEnableDeadline && !task.issueId) {
    const deadline = parseDateToken(buffer, now, DEADLINE_PATTERN, true);
    if (deadline) {
      changes = { ...changes, ...deadline.changes };
      mark("deadline", deadline.ranges);
      titleChanged = true;
    }
  }

  if (config.isEnableProject) {
    const visible = projects?.filter((p) => !p.isArchived && !p.isHiddenFromMenu);
    const project = parseProject(task, buffer, visible);
    if (project) {
      projectId = project.projectId;
      mark("project", project.ranges);
      titleChanged = true;
    }
  }

  if (config.isEnableTag) {
    const tagged = parseTags(task, buffer, tags, mode);
    changes = { ...changes, ...tagged.taskChanges };
    newTagTitles = tagged.newTagTitlesToCreate;
    mark("tag", tagged.ranges);
    titleChanged = titleChanged || tagged.isTitleChanged;
  }

  if (titleChanged) changes.title = buffer.text;

  const links = parseLinks(task, buffer, config);
  if (links) {
    if (links.attachments.length > 0) attachments = links.attachments;
    changes = { ...changes, title: links.title };
    mark("url", links.ranges);
  }

  if (Object.keys(changes).length === 0 && attachments.length === 0) return undefined;
  parsedRanges.sort((a, b) => a.start - b.start);
  return { taskChanges: changes, newTagTitles, remindAt: null, projectId, attachments, repeat, parsedRanges };
}

/** Only the time part: "Fix bug 30m" -> { timeEstimate, title: "Fix bug" }. */
export function parseTimeOnly(task) {
  if (!task.title) return {};
  const buffer = new TextBuffer(task.title);
  const time = parseTime(task, buffer);
  return time ? { ...time.changes, title: buffer.text } : {};
}

/** Only the project part. */
export function parseProjectOnly(task, projects) {
  if (!task.title) return {};
  const buffer = new TextBuffer(task.title);
  const project = parseProject(task, buffer, projects);
  return project ? { title: buffer.text, projectId: project.projectId } : {};
}
