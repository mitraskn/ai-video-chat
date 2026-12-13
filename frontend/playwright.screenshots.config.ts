// Config for taking the screenshots in user-guide/images/ (not a test suite).
// Run on request with:  npm run docs:screenshots
// Needs the backend, Mailpit and the frontend's PRODUCTION server (npm run e2e:serve).
// It makes fresh fake users (e2e-...@example.com); remove them afterwards with
// the cleanup script (backend/scripts/cleanup_test_users.py).
import { defineConfig } from "@playwright/test";
import baseConfig from "./playwright.config";

export default defineConfig({
  ...baseConfig, // same baseURL, fake camera/mic, production-server check
  testDir: "./scripts",
  testIgnore: [],
  testMatch: "user-guide-screenshots.spec.ts",
  timeout: 180_000, // one long walk through the whole app
  workers: 1,
});
