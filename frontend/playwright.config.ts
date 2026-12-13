import { defineConfig, devices } from "@playwright/test";

// Playwright end-to-end tests. Before running `npm run test:e2e`, start the
// backend (port 8000), Mailpit, and the frontend's PRODUCTION server on port 3000
// (`npm run e2e:serve`, not `npm run dev`; tests/global-setup.ts checks this).

// Chromium flags for calls (shared with playwright.summary.config.ts)
export const FAKE_MEDIA_ARGS = [
  "--use-fake-device-for-media-stream", // a fake camera (test pattern) and fake mic (beep)
  "--use-fake-ui-for-media-stream", // auto-accept the "use your camera?" prompt
  "--autoplay-policy=no-user-gesture-required", // tests may play/measure audio without a click
];

export default defineConfig({
  testDir: "./tests",
  globalSetup: "./tests/global-setup.ts", // stops early if the dev server is running instead
  // The real-speech summary test is slow and needs Whisper + Ollama: it only
  // runs on request, with `npm run test:summary` (playwright.summary.config.ts)
  testIgnore: ["**/summary.spec.ts"],
  // 60 s per test (default 30 s): most tests sign up users through Mailpit, and
  // call tests run two browsers with live camera/mic at the same time as others.
  timeout: 60_000,
  use: {
    // Use "localhost" (not 127.0.0.1) so the login cookie works between ports 3000 and 8000
    baseURL: "http://localhost:3000",
    trace: "retain-on-failure", // keep a step-by-step recording when a test fails
    // Calls: allow camera + microphone without a permission popup
    permissions: ["camera", "microphone"],
  },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        launchOptions: { args: FAKE_MEDIA_ARGS },
      },
    },
  ],
});
