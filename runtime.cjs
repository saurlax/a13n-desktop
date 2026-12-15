const { spawn } = require("node:child_process");
const { randomBytes, randomInt } = require("node:crypto");
const { cpSync, existsSync, writeFileSync } = require("node:fs");
const { join } = require("node:path");
const { createInterface } = require("node:readline");

function startRuntime(profile) {
  cpSync(join(__dirname, "plugin"), join(profile, "app-plugins", "a13n-desktop"), {
    recursive: true,
  });
  const config = join(profile, "a13n-harness-ui.yaml");
  // HUI rejects a missing explicit --config, even on first launch.
  if (!existsSync(config)) writeFileSync(config, "{}\n", { flag: "wx", mode: 0o600 });
  const port = randomInt(49152, 65536);
  const key = randomBytes(32).toString("hex");
  const origin = `http://127.0.0.1:${port}`;
  const child = spawn("a13n-harness-ui", [
    "--config", config,
    "--data-root", join(profile, "data"),
    "--no-update-check", "webui", "--host", "127.0.0.1", "--port", String(port),
  ], {
    env: { ...process.env, A13N_HARNESS_UI_API_KEY: key, COLUMNS: "200" },
    stdio: ["ignore", "pipe", "pipe"],
  });

  // HUI prints its URL before binding. Wait for this child's post-bind message.
  const ready = new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("Timed out starting Harness UI")), 60000);
    child.once("error", reject);
    child.once("close", (code, signal) => {
      clearTimeout(timer);
      reject(new Error(`Harness UI stopped during startup (${signal ?? code})`));
    });
    for (const stream of [child.stdout, child.stderr]) {
      createInterface({ input: stream }).on("line", (line) => {
        console.log(line.trimEnd().replaceAll(key, "[redacted]"));
        if (line.includes("WebUI ready.")) {
          clearTimeout(timer);
          resolve();
        }
      });
    }
  });
  return { child, ready, origin, url: `${origin}/#api_key=${key}` };
}

module.exports = { startRuntime };
