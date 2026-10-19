/**
 * Run Super Productivity's own short-syntax test suite, unmodified, against
 * the rebuild.
 *
 * The spec and its DST helper are downloaded from the v19.2.0 tag and checked
 * against pinned sha256 digests, so the suite run is exactly the one the
 * project ships. Its imports are routed to the rebuild and to small shims
 * (hooks.mjs). Node strips the TypeScript types.
 *
 *   node test/upstream/run.mjs
 */
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { register } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const TAG = "v19.2.0";
const BASE = `https://raw.githubusercontent.com/super-productivity/super-productivity/${TAG}/src/app/features/tasks/`;
const FILES = {
  "short-syntax.spec.ts": "d3d9259b6d0bd10417cef6491dec48509124b1f9c146f2db8aada6cc6aeef462",
  "dst.test-helper.ts": "a09b7fcc7793a568bca12170f5a71dbf9434eb20ce62a9b592f8425755d8f251",
};

const cache = join(here, ".upstream");
mkdirSync(cache, { recursive: true });
for (const [name, sha] of Object.entries(FILES)) {
  const path = join(cache, name);
  if (!existsSync(path)) {
    const response = await fetch(BASE + name);
    if (!response.ok) throw new Error(`${BASE + name} returned HTTP ${response.status}`);
    writeFileSync(path, Buffer.from(await response.arrayBuffer()));
  }
  const actual = createHash("sha256").update(readFileSync(path)).digest("hex");
  if (actual !== sha) throw new Error(`${name} does not match the pinned ${TAG} digest`);
}

register("./hooks.mjs", import.meta.url);
const { default: Jasmine } = await import("jasmine");
const runner = new Jasmine({ projectBaseDir: cache });
runner.loadConfig({ spec_dir: ".", spec_files: ["short-syntax.spec.ts"], random: false });
runner.exitOnCompletion = true;
await runner.execute();
