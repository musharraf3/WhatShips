/**
 * A string that remembers where each of its characters came from.
 *
 * Short syntax works by cutting tokens out of a title one at a time ("1h",
 * then "#work", then "+Q4"). The editor highlights each token in the text the
 * user actually typed, so every cut has to be reported in the original
 * offsets, not in the shrinking string. This class keeps a parallel array of
 * original offsets and maps any span of the current text back to them.
 *
 * Recovered from the compiled build, where it is an anonymous class with
 * methods rawRanges, remove, trim and collapseWhitespace.
 */

const WHITESPACE = /\s/;

export class TextBuffer {
  /** @param {string} original */
  constructor(original) {
    this.original = original;
    this.current = original;
    /** origin[i] = offset in `original` of current[i] */
    this.origin = Array.from(original, (_, i) => i);
  }

  get text() {
    return this.current;
  }

  /**
   * The original-text ranges covered by current[start, end).
   *
   * Consecutive original offsets merge into one range, so a span that crosses
   * an earlier cut comes back as two ranges. Whitespace at either end of a
   * range is dropped, and so are ranges left empty.
   */
  rawRanges(start, end) {
    const ranges = [];
    for (let i = start; i < end; i++) {
      const at = this.origin[i];
      const last = ranges[ranges.length - 1];
      if (last && at === last.end) last.end = at + 1;
      else ranges.push({ start: at, end: at + 1 });
    }
    return ranges
      .map(({ start: s, end: e }) => {
        while (s < e && WHITESPACE.test(this.original[s])) s++;
        while (e > s && WHITESPACE.test(this.original[e - 1])) e--;
        return { start: s, end: e };
      })
      .filter((r) => r.end > r.start);
  }

  /** Cut current[start, end). */
  remove(start, end) {
    this.current = this.current.slice(0, start) + this.current.slice(end);
    this.origin.splice(start, end - start);
  }

  trim() {
    let start = 0;
    let end = this.current.length;
    while (start < end && WHITESPACE.test(this.current[start])) start++;
    while (end > start && WHITESPACE.test(this.current[end - 1])) end--;
    if (end < this.current.length) this.remove(end, this.current.length);
    if (start > 0) this.remove(0, start);
  }

  /**
   * Squash every whitespace run to one space and drop leading whitespace. A
   * trailing run is dropped too, because a space is only written when the next
   * non-space character arrives. The kept space maps to the first whitespace
   * character of its run.
   */
  collapseWhitespace() {
    const chars = [];
    const origin = [];
    let pendingSpaceAt = -1;
    for (let i = 0; i < this.current.length; i++) {
      const ch = this.current[i];
      if (WHITESPACE.test(ch)) {
        if (chars.length && pendingSpaceAt === -1) pendingSpaceAt = this.origin[i];
        continue;
      }
      if (pendingSpaceAt !== -1) {
        chars.push(" ");
        origin.push(pendingSpaceAt);
        pendingSpaceAt = -1;
      }
      chars.push(ch);
      origin.push(this.origin[i]);
    }
    this.current = chars.join("");
    this.origin = origin;
  }
}
