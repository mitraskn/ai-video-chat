// Stop hook: runs the backend tests when Claude finishes a task.
// Exit 0 = let Claude stop. Exit 2 = block stopping; stderr is sent to Claude to fix.
const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");

// 1. Read the hook's JSON input from stdin (file descriptor 0).
let input = {};
try {
  input = JSON.parse(fs.readFileSync(0, "utf8"));
} catch {
  // No/invalid input: treat as empty.
}

// 2. If Claude is already continuing because of this hook, don't block again
//    (otherwise a test Claude can't fix would loop forever).
if (input.stop_hook_active) process.exit(0);

// 3. Find backend/ and skip if it isn't set up yet.
const projectDir = process.env.CLAUDE_PROJECT_DIR || process.cwd();
const backendDir = path.join(projectDir, "backend");
if (
  !fs.existsSync(path.join(backendDir, "pyproject.toml")) ||
  !fs.existsSync(path.join(backendDir, "tests"))
) {
  process.exit(0);
}

// 4. Run the tests. shell: true lets Windows find "uv".
//    --cov-fail-under=0 makes sure low coverage never counts as a failure.
const result = spawnSync("uv run pytest --cov --cov-fail-under=0", {
  cwd: backendDir,
  shell: true,
  encoding: "utf8",
});
const output = (result.stdout || "") + (result.stderr || "");

// 5. pytest exit codes: 0 = all passed, 5 = no tests found (both fine).
if (result.status === 0 || result.status === 5) {
  // Print only the coverage table (starts with "coverage:" / "---------- coverage").
  const start = output.search(/-+ coverage/);
  console.log(start >= 0 ? output.slice(start) : "Backend tests passed.");
  process.exit(0);
}

// 6. Anything else = failures or errors. Send the end of the output to Claude
//    (the end holds the failure summary; we trim so it isn't huge).
console.error("Backend tests failed. Fix them before finishing:\n" + output.slice(-6000));
process.exit(2);
