// Config for the slow tests that need real speech: tests/summary.spec.ts.
// Run them on request with:  npm run test:summary
// Needs the backend, the frontend's production server (npm run e2e:serve),
// Mailpit, Ollama and the Whisper model.
import path from "node:path";
import { defineConfig, devices, type Project } from "@playwright/test";
import baseConfig, { FAKE_MEDIA_ARGS } from "./playwright.config";

// The spoken examples (made by tests/fixtures/make-speech.ps1). The fake mic file
// is a browser START-UP setting, so each example gets its own project = its own
// browser. tests/summary.spec.ts reads metadata.example to know what to expect.
const EXAMPLES = [
  { name: "meeting", file: "speech.wav" },
  { name: "notes", file: "speech-notes.wav" },
  { name: "trip", file: "speech-trip.wav" },
];

function exampleProject({ name, file }: (typeof EXAMPLES)[number]): Project {
  const speechFile = path.join(__dirname, "tests", "fixtures", file);
  return {
    name: `summary-${name}`,
    metadata: { example: name },
    use: {
      ...devices["Desktop Chrome"],
      // Chrome plays this file as the microphone, instead of the usual beep. It loops,
      // but each file is 45 s long (silence, the sentence once, silence), so within a
      // test's call the sentence is said only once.
      launchOptions: { args: [...FAKE_MEDIA_ARGS, `--use-file-for-fake-audio-capture=${speechFile}`] },
    },
  };
}

export default defineConfig({
  ...baseConfig, // same baseURL, permissions, production-server check, etc.
  testIgnore: [], // the normal config skips summary.spec.ts; here it's the only test
  testMatch: "summary.spec.ts",
  timeout: 300_000, // Whisper + Ollama on a CPU can take minutes
  // One example at a time: several Whisper + Ollama jobs at once would fight over the CPU
  workers: 1,
  projects: EXAMPLES.map(exampleProject),
});
