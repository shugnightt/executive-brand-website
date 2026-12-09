import { spawn } from "node:child_process";
import { once } from "node:events";
import { createRequire } from "node:module";
import { startPreview } from "./serve-export.mjs";

const playwright = createRequire(import.meta.url).resolve("@playwright/test/cli");
const args = process.argv.slice(2);

try {
  const preview = process.env.BASE_URL || args.includes("--list") ? null : await startPreview();
  try {
    const tests = spawn(process.execPath, [playwright, "test", ...args], { stdio: "inherit" });
    const [exitCode] = await once(tests, "exit");
    process.exitCode = exitCode ?? 1;
  } finally {
    await preview?.[Symbol.asyncDispose]();
  }
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
