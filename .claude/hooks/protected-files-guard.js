// PreToolUse hook: runs BEFORE Claude edits a file.
// Exit 2 = block the edit (stderr tells Claude why).
// Printing a JSON "ask" decision = ask the user to approve.
// Exit 0 with no output = allow normally.
const fs = require("fs");
const path = require("path");

// 1. Read the hook's JSON input from stdin and get the target file path.
let input = {};
try {
  input = JSON.parse(fs.readFileSync(0, "utf8"));
} catch {}

// 1b. Bash commands: block any command that mentions a protected file.
if (input.tool_name === "Bash") {
  // Lowercase and turn "\" into "/" so "Backend\.ENV" and "backend/.env" look the same.
  const command = String((input.tool_input && input.tool_input.command) || "")
    .toLowerCase()
    .replace(/\\/g, "/");
  // A name only counts if it stands alone: start of text, a space, slash,
  // quote or shell symbol before it, and the same (or end) after it.
  // So ".env" and "frontend/.env.local" match, but ".env.example" does not.
  const before = "(^|[\\s/\"'=<>|;&(`])";
  const after = "(?=$|[\\s\"'<>|;&)`])";
  const protectedPattern = new RegExp(
    before + "(\\.env|\\.env\\.local|package-lock\\.json|uv\\.lock)" + after
  );
  if (protectedPattern.test(command)) {
    console.error("Blocked: this command touches a protected file.");
    process.exit(2);
  }
  process.exit(0); // Normal commands like "npm install" or "uv add" are allowed.
}

const filePath = input.tool_input && input.tool_input.file_path;
if (!filePath) process.exit(0);

// 2. Make the path relative to the project, with "/" separators and
//    lowercase (Windows paths ignore case), e.g. "backend/tests/test_auth.py".
const projectDir = process.env.CLAUDE_PROJECT_DIR || process.cwd();
const absPath = path.resolve(filePath);
const rel = path
  .relative(projectDir.toLowerCase(), absPath.toLowerCase())
  .split(path.sep)
  .join("/");
const fileName = path.basename(rel);

// 3. BLOCK secret files and lock files (lock files are managed by npm / uv).
const blocked =
  rel === "backend/.env" ||
  rel === "frontend/.env.local" ||
  fileName === "package-lock.json" ||
  fileName === "uv.lock";
if (blocked) {
  console.error(`Blocked: ${rel} is protected. Do not edit it directly.`);
  process.exit(2);
}

// 4. ASK before changing an EXISTING test file (new test files are fine).
const isTestFile = rel.startsWith("backend/tests/") || rel.startsWith("frontend/tests/");
if (isTestFile && fs.existsSync(absPath)) {
  console.log(
    JSON.stringify({
      hookSpecificOutput: {
        hookEventName: "PreToolUse",
        permissionDecision: "ask",
        permissionDecisionReason: "Changing an existing test file - please approve.",
      },
    })
  );
  process.exit(0);
}

// 5. Everything else: allow.
process.exit(0);
