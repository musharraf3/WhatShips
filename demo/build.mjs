/**
 * Build the same small shop front end two ways.
 *
 *   before/  source maps shipped with the source inside, a payments key and a
 *            staging API inlined from the environment, the .env file copied
 *            into the output
 *   after/   no source maps in the output, no key in the client, nothing but
 *            the bundle and the page
 *
 * The payments key is generated fresh for every build and is fake. It has the
 * shape of a live secret key so the scanner treats it like one, and it never
 * leaves this machine: dist/ is not committed.
 */
import { build } from "esbuild";
import { randomBytes } from "node:crypto";
import { copyFileSync, mkdirSync, rmSync, writeFileSync } from "node:fs";

const fakeKey = ["sk", "live", randomBytes(18).toString("base64url").replace(/[-_]/g, "x")].join("_");
const page = `<!doctype html><title>Shop</title><button id="pay">Pay</button><script src="app.js"></script>\n`;

for (const variant of ["before", "after"]) {
  const out = `dist/${variant}`;
  rmSync(out, { recursive: true, force: true });
  mkdirSync(out, { recursive: true });
  const leaky = variant === "before";
  await build({
    entryPoints: [`${variant}/src/main.js`],
    bundle: true,
    minify: true,
    outfile: `${out}/app.js`,
    format: "iife",
    sourcemap: leaky ? "linked" : false,
    sourcesContent: leaky,
    define: leaky
      ? { "process.env.API_BASE": JSON.stringify("https://api-staging.example-shop.com"),
          "process.env.PAYMENTS_KEY": JSON.stringify(fakeKey) }
      : {},
    logLevel: "warning",
  });
  writeFileSync(`${out}/index.html`, page);
  if (leaky) {
    writeFileSync(".env.production", `PAYMENTS_KEY=${fakeKey}\nAPI_BASE=https://api-staging.example-shop.com\n`);
    copyFileSync(".env.production", `${out}/.env.production`); // the copy step that should not exist
    rmSync(".env.production");
  }
  console.log(`built ${out}`);
}
