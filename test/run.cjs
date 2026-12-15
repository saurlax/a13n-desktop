const { spawnSync } = require("node:child_process");
const { existsSync, mkdtempSync, rmSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { join } = require("node:path");

const profile = mkdtempSync(join(tmpdir(), "a13n-desktop-test-"));
try {
  const result = spawnSync(require("electron"), [join(__dirname, "smoke.cjs"), profile], {
    stdio: "inherit",
  });
  if (result.error) throw result.error;
  if (result.status !== 0 || !existsSync(join(profile, "passed"))) process.exitCode = 1;
} finally {
  // Chromium can still write to its profile during Electron's quit event.
  rmSync(profile, { recursive: true, force: true });
}
