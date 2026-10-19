// Route the spec's relative imports to the shims; leave everything else alone.
const ROUTES = {
  "./short-syntax": "./shims/short-syntax.js",
  "./task.model": "./shims/types.js",
  "../tag/tag.model": "./shims/types.js",
  "../project/project.model": "./shims/types.js",
  "../task-repeat-cfg/task-repeat-cfg.model": "./shims/types.js",
  "../../util/get-db-date-str": "./shims/constants.js",
  "../../util/month-time-conversion": "./shims/constants.js",
  "../tag/tag.const": "./shims/constants.js",
  "../config/default-global-config.const": "./shims/constants.js",
  "../project/project.const": "./shims/constants.js",
};
export async function resolve(specifier, context, next) {
  if (context.parentURL?.endsWith("short-syntax.spec.ts") && specifier in ROUTES) {
    return { url: new URL(ROUTES[specifier], import.meta.url).href, shortCircuit: true };
  }
  if (specifier === "./dst.test-helper") return next("./dst.test-helper.ts", context);
  return next(specifier, context);
}
