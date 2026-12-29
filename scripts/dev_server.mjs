import { spawn } from "node:child_process";
import process from "node:process";

const args = process.argv.slice(2);
let port = process.env.PORT || "3000";

for (let i = 0; i < args.length; i += 1) {
  if (args[i] === "--port" && args[i + 1]) {
    port = args[i + 1];
    i += 1;
  } else if (args[i].startsWith("--port=")) {
    port = args[i].split("=")[1];
  }
}

const child = spawn(
  ".venv/bin/python",
  ["-u", "manage.py", "runserver", `0.0.0.0:${port}`, "--noreload"],
  {
    stdio: "inherit",
    env: {
      ...process.env,
      PYTHONUNBUFFERED: "1",
    },
  }
);

function shutdown(signal) {
  if (!child.killed) {
    child.kill(signal);
  }
}

process.on("SIGINT", () => shutdown("SIGINT"));
process.on("SIGTERM", () => shutdown("SIGTERM"));

child.on("exit", (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal);
  } else {
    process.exit(code ?? 0);
  }
});
