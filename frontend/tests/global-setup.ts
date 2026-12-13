// Runs once before the end-to-end tests: makes sure they run against the
// PRODUCTION build of the frontend (npm run e2e:serve), not the dev server.
// The dev server builds every page on demand, which is too slow when several
// tests run at the same time (tests then fail on timeouts, not on real bugs).
import type { FullConfig } from "@playwright/test";

export default async function globalSetup(config: FullConfig) {
  const baseURL = config.projects[0]?.use.baseURL ?? "http://localhost:3000";

  let html: string;
  try {
    html = await (await fetch(`${baseURL}/login`)).text();
  } catch {
    throw new Error(
      `No frontend is running at ${baseURL}.\n` +
        "Start the production server first:  cd frontend && npm run e2e:serve",
    );
  }

  // Only the dev server's pages include the Next.js dev tools
  if (html.includes("next-devtools")) {
    throw new Error(
      `The frontend at ${baseURL} is the DEV server (npm run dev).\n` +
        "End-to-end tests use the production build. Stop npm run dev (Ctrl+C), then run:\n" +
        "  cd frontend && npm run e2e:serve",
    );
  }
}
