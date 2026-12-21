import { readdir, readFile } from "node:fs/promises";
import { join, resolve } from "node:path";

const targetDir = resolve(process.argv[2] ?? ".open-next/assets");

async function walk(dir) {
  const entries = await readdir(dir, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const full = join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...(await walk(full)));
    } else if (entry.name.endsWith(".js")) {
      files.push(full);
    }
  }
  return files;
}

const files = await walk(targetDir);
if (files.length === 0) {
  throw new Error(`No JS files found in ${targetDir}`);
}

let hasFirebaseAuthDomain = false;
let hasFirebaseApiKey = false;
let hasApiBase = false;
let hasLegacyApi = false;

for (const file of files) {
  const content = await readFile(file, "utf8");
  if (content.includes("firebaseapp.com")) hasFirebaseAuthDomain = true;
  if (content.includes("AIzaSy")) hasFirebaseApiKey = true;
  if (content.includes("alua-api.flora-flowers.kz/api/v1")) hasApiBase = true;
  if (content.includes("api.alua.study")) hasLegacyApi = true;
}

if (!hasFirebaseAuthDomain || !hasFirebaseApiKey) {
  throw new Error(
    `Missing build-time NEXT_PUBLIC_FIREBASE_* values in ${targetDir} (authDomain=${hasFirebaseAuthDomain}, apiKey=${hasFirebaseApiKey})`
  );
}
if (!hasApiBase) {
  throw new Error(`Missing NEXT_PUBLIC_API_BASE_URL in ${targetDir}`);
}
if (hasLegacyApi) {
  throw new Error(`Unexpected legacy api.alua.study reference in ${targetDir}`);
}

console.log(
  `verify-workers-bundle OK: checked ${files.length} JS assets in ${targetDir}`
);
