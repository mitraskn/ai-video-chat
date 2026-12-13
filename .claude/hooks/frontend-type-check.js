// PostToolUse hook: type-checks the frontend after Claude edits a .ts/.tsx file.
// Exit 0 = fine. Exit 2 = errors found; stderr is shown to Claude to fix.
const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");

// 1. Read the hook's JSON input from stdin and get the edited file's path.
let input = {};
try {
  input = JSON.parse(fs.readFileSync(0, "utf8"));
} catch {}
const filePath = input.tool_input && input.tool_input.file_path;
if (!filePath) process.exit(0);

// 2. Work out the path relative to frontend/. If it starts with "..",
//    the file is outside frontend/. Lowercase because Windows paths ignore case.
const projectDir = process.env.CLAUDE_PROJECT_DIR || process.cwd();
const frontendDir = path.join(projectDir, "frontend");
const rel = path.relative(frontendDir.toLowerCase(), path.resolve(filePath).toLowerCase());
const insideFrontend = rel && !rel.startsWith("..") && !path.isAbsolute(rel);
if (!insideFrontend || !/\.tsx?$/.test(rel)) process.exit(0);

// 3. Skip if the frontend isn't set up yet.
if (
  !fs.existsSync(path.join(frontendDir, "node_modules")) ||
  !fs.existsSync(path.join(frontendDir, "tsconfig.json"))
) {
  process.exit(0);
}

// 4. Run the TypeScript compiler in check-only mode.
//    --no-install stops npx from downloading a random "tsc" package if
//    TypeScript is missing. shell: true lets Windows find "npx".
const result = spawnSync("npx --no-install tsc --noEmit", {
  cwd: frontendDir,
  shell: true,
  encoding: "utf8",
});

// 5. Non-zero exit = type errors (tsc prints them to stdout).
if (result.status !== 0) {
  const output = (result.stdout || "") + (result.stderr || "");
  console.error("TypeScript errors in frontend/:\n" + output.slice(-6000));
  process.exit(2);
}
process.exit(0);
