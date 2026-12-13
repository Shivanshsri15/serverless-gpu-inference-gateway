import { spawnSync } from "node:child_process";

const raw = process.argv.slice(2);
let cwd = process.cwd();
const rest = [];

for (let i = 0; i < raw.length; i += 1) {
  if (raw[i] === "--cwd") {
    cwd = raw[i + 1] ?? cwd;
    i += 1;
    continue;
  }
  rest.push(raw[i]);
}

const candidates = [
  ["py", ["-3", ...rest]],
  ["python3", rest],
  ["python", rest],
];

for (const [bin, args] of candidates) {
  const result = spawnSync(bin, args, { stdio: "inherit", cwd });
  if (result.error?.code === "ENOENT") {
    continue;
  }
  process.exit(result.status ?? 1);
}

console.error(
  "Python 3 not found. Install Python 3.11+ and ensure `py`, `python3`, or `python` is on PATH.",
);
process.exit(1);
