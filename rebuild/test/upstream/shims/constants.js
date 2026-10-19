// The constants the spec uses, with the values from the v19.2.0 sources
// (recovered from the release's own source maps).
export { localDateKey as getDbDateStr } from "../../../src/durations.js";
export const MONTH_SHORT_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const oneDayInMilliseconds = 24 * 60 * 60 * 1000;
export const DEFAULT_TAG = {}; // the spec overrides id and title, the only fields read
export const INBOX_PROJECT = { id: "INBOX_PROJECT", title: "Inbox" };
export const DEFAULT_GLOBAL_CONFIG = {
  shortSyntax: { isEnableProject: true, isEnableDue: true, isEnableDeadline: false, isEnableTag: true, urlBehavior: "keep" },
};
