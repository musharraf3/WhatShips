/**
 * Duration strings to milliseconds, and the local date key used for time spent.
 *
 * Recovered from the compiled build's "stringToMs" helper. The rules, in order:
 *
 *   "1.5h", "30m", "45s"   a number with one unit
 *   "3", "2.5"             no unit: hours if it has a decimal point or is at
 *                          most 8, otherwise minutes ("90" is 90 minutes)
 *   "1:30"                 hours and minutes
 *   "1h 30m", "1h30"       a sequence of parts; a bare number after "h" counts
 *                          as minutes and after "m" as seconds
 *
 * Anything else is 0. A comma is accepted as the decimal point, but only the
 * first one.
 *
 * The multiplications are written out in the order the build performs them.
 * Floating point is not associative: 4.6 * 3600000 is 16559999.999999998,
 * while 4.6 * 1000 * 60 * 60 is 16560000, and the differential test noticed.
 */

const seconds = (v) => v * 1e3;
const minutes = (v) => v * 1e3 * 60;
const hours = (v) => v * 1e3 * 60 * 60;

/** @param {string} input */
export function durationToMs(input) {
  if (!input) return 0;
  let text = input.replace(",", ".");

  const single = text.trim().match(/^(\d*\.?\d+)([smh]?)$/);
  if (single) {
    const value = parseFloat(single[1]);
    const unit = single[2].toLowerCase();
    if (unit === "s") return seconds(value);
    if (unit === "m") return minutes(value);
    if (unit === "h") return hours(value);
    return single[1].includes(".") || value <= 8 ? hours(value) : minutes(value);
  }

  const clock = text.trim().match(/^(\d{1,2}):(\d{2})$/);
  if (clock) return parseFloat(clock[1]) * 60 * 60 * 1e3 + parseFloat(clock[2]) * 60 * 1e3;

  // Put a space after every run of letters so "1h30" splits as "1h", "30".
  text = text.replace(/([a-zA-Z]+)\s*/g, "$1 ");
  let h, m, s, previousUnit;
  for (const part of text.trim().split(" ")) {
    if (!part.length) continue;
    const unit = part.slice(-1).toLowerCase();
    const value = parseFloat(part);
    if (unit === "s") s = value;
    else if (unit === "m") m = value;
    else if (unit === "h") h = value;
    else if (previousUnit === "s") {
      // a bare number after seconds means nothing
    } else if (previousUnit === "m") s = value;
    else if (previousUnit === "h") m = value;
    previousUnit = unit;
  }
  const isNum = (v) => typeof v === "number";
  if (!isNum(s) && !isNum(m) && !isNum(h)) return 0;
  const clean = (v) => (isNum(v) && !Number.isNaN(v) ? v : 0);
  return seconds(clean(s)) + minutes(clean(m)) + hours(clean(h));
}

/** "YYYY-MM-DD" in local time. */
export function localDateKey(date = new Date()) {
  const d = new Date(date);
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
}
