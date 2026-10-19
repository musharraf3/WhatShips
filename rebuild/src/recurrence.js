/**
 * "@daily", "@every 2 weeks", "@every monday 6pm", "@every 15th".
 *
 * A due token whose text starts with a repeat phrase becomes a repeat rule
 * plus a first due date. Whatever follows the phrase ("6pm") is handed to the
 * date parser for the time of day. Recovered from the compiled build.
 */

import { localTime } from "./time.js";

const WEEKDAY_NUMBER = {
  sun: 0, sunday: 0,
  mon: 1, monday: 1,
  tue: 2, tues: 2, tuesday: 2,
  wed: 3, wednesday: 3,
  thu: 4, thur: 4, thurs: 4, thursday: 4,
  fri: 5, friday: 5,
  sat: 6, saturday: 6,
};

/** 0-6 for a weekday name, singular or plural ("mondays"); undefined otherwise. */
export const weekdayNumber = (word) =>
  WEEKDAY_NUMBER[word] ?? WEEKDAY_NUMBER[word.replace(/s$/, "")];

const WEEKDAY = "mondays?|tuesdays?|wednesdays?|thursdays?|fridays?|saturdays?|sundays?|mon|tues?|wed|thu(?:rs?)?|fri|sat|sun";
const UNIT = "days?|weeks?|months?|years?";

/**
 * The repeat phrase grammar. The phrase must end at whitespace, punctuation or
 * the end of the token. Three shapes:
 *   1. a preset word:            daily | weekly | monthly | yearly | annually
 *   2. "every" + one thing:      every day | every weekday | every monday | every 15th
 *   3. "every" + count + unit:   every 2 weeks | every 3 mondays
 */
export const REPEAT_PHRASE =
  `(?:(daily|weekly|monthly|yearly|annually)` +
  `|every\\s+(${UNIT}|weekdays?|workdays?|${WEEKDAY}|\\d{1,2}(?:st|nd|rd|th))` +
  `|every\\s+([1-9]\\d{0,2})\\s+(${UNIT}|${WEEKDAY}))(?=[\\s.,;:!?]|$)`;

const AT_START = new RegExp("^" + REPEAT_PHRASE, "i");

const cycleOfUnit = (unit) =>
  unit.startsWith("day") ? "DAILY"
    : unit.startsWith("week") ? "WEEKLY"
      : unit.startsWith("month") ? "MONTHLY"
        : "YEARLY";

const PRESET_FOR_CYCLE = {
  DAILY: "DAILY",
  WEEKLY: "WEEKLY_CURRENT_WEEKDAY",
  MONTHLY: "MONTHLY_CURRENT_DATE",
  YEARLY: "YEARLY_CURRENT_DATE",
};

/**
 * Parse a repeat phrase at the start of `text` (the due token without "@").
 * Returns null when the text does not start with one.
 */
export function parseRepeatPhrase(text) {
  const match = text.match(AT_START);
  if (!match) return null;
  const preset = match[1]?.toLowerCase();
  const single = match[2]?.toLowerCase();
  const count = match[3];
  const countedUnit = match[4]?.toLowerCase();
  const rest = text.slice(match[0].length);

  const rule = (repeat, extra) => ({ repeat, chronoText: rest, consumedLength: match[0].length, ...extra });
  const presetRule = (quickSetting, extra) => rule({ type: "PRESET", quickSetting }, extra);

  if (countedUnit) {
    const every = +count;
    const weekday = weekdayNumber(countedUnit);
    if (weekday !== undefined) {
      return every === 1
        ? presetRule("WEEKLY_CURRENT_WEEKDAY", { weekday })
        : rule({ type: "INTERVAL", repeatCycle: "WEEKLY", repeatEvery: every }, { weekday });
    }
    const cycle = cycleOfUnit(countedUnit);
    return every === 1
      ? presetRule(PRESET_FOR_CYCLE[cycle])
      : rule({ type: "INTERVAL", repeatCycle: cycle, repeatEvery: every });
  }

  if (preset) {
    if (preset === "daily") return presetRule("DAILY");
    if (preset === "weekly") return presetRule("WEEKLY_CURRENT_WEEKDAY");
    if (preset === "monthly") return presetRule("MONTHLY_CURRENT_DATE");
    return presetRule("YEARLY_CURRENT_DATE"); // yearly, annually
  }

  const weekday = weekdayNumber(single);
  if (weekday !== undefined) return presetRule("WEEKLY_CURRENT_WEEKDAY", { weekday });

  const ordinal = single.match(/^(\d{1,2})(?:st|nd|rd|th)$/);
  if (ordinal) {
    const day = +ordinal[1];
    return day < 1 || day > 31 ? null : presetRule("MONTHLY_CURRENT_DATE", { dayOfMonth: day });
  }

  if (single.startsWith("weekday") || single.startsWith("workday")) return presetRule("MONDAY_TO_FRIDAY");
  return presetRule(PRESET_FOR_CYCLE[cycleOfUnit(single)]);
}

/** The cycle a repeat rule moves a missed first date by; null for daily or weekdays. */
function cycleOf(repeat) {
  if (repeat.type === "INTERVAL") return repeat.repeatCycle === "DAILY" ? null : repeat.repeatCycle;
  switch (repeat.quickSetting) {
    case "WEEKLY_CURRENT_WEEKDAY": return "WEEKLY";
    case "MONTHLY_CURRENT_DATE": return "MONTHLY";
    case "YEARLY_CURRENT_DATE": return "YEARLY";
    default: return null;
  }
}

/** Noon on the next given weekday, today included. */
function nextWeekdayNoon(from, weekday) {
  const ahead = (weekday - from.getDay() + 7) % 7;
  return new Date(from.getFullYear(), from.getMonth(), from.getDate() + ahead, 12, 0);
}

/** Noon on the next date with this day of month, today included, within 24 months. */
export function nextDayOfMonthNoon(from, day) {
  const today = new Date(from.getFullYear(), from.getMonth(), from.getDate());
  for (let months = 0; months < 24; months++) {
    const candidate = new Date(from.getFullYear(), from.getMonth() + months, day, 12, 0);
    if (candidate.getDate() === day && candidate >= today) return candidate;
  }
  return null;
}

/** Move a Saturday or Sunday forward to Monday, keeping the time of day. In place. */
export function skipWeekend(date) {
  const hours = date.getHours();
  const minutes = date.getMinutes();
  while (date.getDay() === 0 || date.getDay() === 6) date.setDate(date.getDate() + 1);
  date.setHours(hours, minutes);
}

/**
 * Cut a matched repeat token out of the buffer and work out the first due date.
 *
 * @param {import("./text-buffer.js").TextBuffer} buffer
 * @param {Date} now
 * @param {string} token   the whole due token, "@" included
 * @param {ReturnType<typeof parseRepeatPhrase>} rule
 * @param {{parse: Function}} chrono
 */
export function applyRepeat(buffer, now, token, rule, chrono) {
  const { repeat, chronoText, consumedLength, weekday, dayOfMonth } = rule;
  const cycle = cycleOf(repeat);

  // Only a date that starts right after the phrase belongs to it.
  const found = chronoText ? chrono.parse(chronoText, now, { forwardDate: true }) : [];
  const date = found.length && /^\s*$/.test(chronoText.slice(0, found[0].index)) ? found[0] : null;

  const used = token.substring(0, 1 + consumedLength + (date ? date.index + date.text.length : 0));
  const start = buffer.text.indexOf(used);
  const end = start + used.length;
  const ranges = buffer.rawRanges(start, end);
  const before = buffer.text.slice(0, start);
  const after = buffer.text.slice(end);
  if (/^[.,;:!?]/.test(after)) {
    // "Gym @daily." -> "Gym." : take the spaces before the token with it
    let from = start;
    while (from > 0 && /\s/.test(buffer.text[from - 1])) from--;
    buffer.remove(from, end);
  } else if (/\s$/.test(before) && /^\s/.test(after)) {
    buffer.remove(start, end + after.match(/^\s+/)[0].length);
  } else {
    buffer.remove(start, end);
  }
  buffer.trim();

  const hasTime = !!date && date.start.isCertain("hour");
  const timeOnly = hasTime && !date.start.isCertain("day") && !date.start.isCertain("weekday");
  const anchorWeekday = weekday ?? (timeOnly && cycle === "WEEKLY" ? now.getDay() : undefined);
  const anchorDay = dayOfMonth ?? (timeOnly && cycle === "MONTHLY" ? now.getDate() : undefined);

  let due =
    anchorWeekday !== undefined ? nextWeekdayNoon(now, anchorWeekday)
      : anchorDay !== undefined ? nextDayOfMonthNoon(now, anchorDay)
        : timeOnly && cycle === "YEARLY" ? new Date(now.getFullYear(), now.getMonth(), now.getDate(), 12, 0)
          : null;

  const timeFields = (time) => (hasTime ? { dueTimeStr: time } : { hasPlannedTime: false });

  if (due) {
    let time;
    if (hasTime) {
      const at = date.start.date();
      time = localTime(at);
      due.setHours(at.getHours(), at.getMinutes(), 0, 0);
      if (due.getTime() <= now.getTime()) {
        // The first occurrence has already passed today: take the next one.
        if (cycle === "WEEKLY") due.setDate(due.getDate() + 7);
        else if (cycle === "YEARLY") due.setFullYear(due.getFullYear() + 1);
        else if (anchorDay !== undefined) {
          const next = nextDayOfMonthNoon(new Date(due.getFullYear(), due.getMonth(), due.getDate() + 1), anchorDay);
          if (next) {
            next.setHours(at.getHours(), at.getMinutes(), 0, 0);
            due = next;
          }
        }
      }
    }
    return { changes: { dueWithTime: due.getTime(), dueDay: null, ...timeFields(time) }, repeat, ranges };
  }

  if (date) {
    const at = date.start.date();
    const time = hasTime ? localTime(at) : undefined;
    if (repeat.type === "PRESET" && repeat.quickSetting === "MONDAY_TO_FRIDAY") skipWeekend(at);
    return { changes: { dueWithTime: at.getTime(), dueDay: null, ...timeFields(time) }, repeat, ranges };
  }

  return { changes: {}, repeat, ranges };
}
