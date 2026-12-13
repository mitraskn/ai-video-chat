import { expect, Page, test } from "@playwright/test";
import { createVerifiedUser } from "./helpers";

// Call history: how AI summaries are shown. Uses FAKE calls (the browser's
// GET /calls is answered by the test), so no real call, Whisper or Ollama is needed.

const THEMES = {
  light: { ink: "rgb(0, 0, 0)" },
  dark: { ink: "rgb(232, 233, 240)" }, // #e8e9f0
};
const HIGHLIGHT = "rgb(250, 199, 117)"; // #fac775, the bullet dot in both themes

function fakeCall(id: number, name: string, summary: string) {
  const time = new Date(Date.UTC(2026, 10, 20, 10, 0, 0)).toISOString();
  return {
    id,
    other_user: { id: 1, name, email: `${name.toLowerCase().replace(/ /g, "")}@example.com` },
    direction: "outgoing",
    call_type: "video",
    status: "completed",
    started_at: time,
    ended_at: time,
    duration_seconds: 65,
    summary_status: "done",
    summary,
  };
}

const CALLS = [
  fakeCall(910001, "Bullet Friend", "- Meet on Friday at 3 pm\n- Finish the project report"),
  fakeCall(910002, "Plain Friend", "No speech was detected in this call."),
];

// Answer the browser's GET /calls with CALLS
async function useFakeCalls(page: Page) {
  await page.route("**/calls", (route) => {
    const req = route.request();
    // Let page loads of /calls and the browser's CORS check (OPTIONS) through
    if (req.resourceType() !== "fetch" || req.method() !== "GET") return route.continue();
    return route.fulfill({
      json: CALLS,
      // The API is on another port, so the browser needs these CORS headers
      headers: {
        "Access-Control-Allow-Origin": "http://localhost:3000",
        "Access-Control-Allow-Credentials": "true",
      },
    });
  });
}

for (const [theme, colours] of Object.entries(THEMES)) {
  test(`summary bullets are a styled list (${theme} theme)`, async ({ page, request }) => {
    await createVerifiedUser(page, request, `E2E History ${theme}`);
    await page.evaluate((t) => localStorage.setItem("theme", t), theme);
    await useFakeCalls(page);
    await page.goto("/calls");
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);

    // --- A "- " summary is a real list: one item per point, without the "- " ---
    const bulletSummary = page.getByTestId("call-910001").getByTestId("call-summary");
    const items = bulletSummary.getByRole("listitem");
    await expect(items).toHaveText(["Meet on Friday at 3 pm", "Finish the project report"]);
    // Each point has our yellow dot, and readable text in this theme
    const dots = bulletSummary.getByTestId("summary-bullet");
    await expect(dots).toHaveCount(2);
    await expect(dots.first()).toHaveCSS("background-color", HIGHLIGHT);
    await expect(items.first()).toHaveCSS("color", colours.ink);

    // --- A plain summary stays a paragraph (no list, no dots) ---
    const plainSummary = page.getByTestId("call-910002").getByTestId("call-summary");
    await expect(plainSummary).toHaveText("No speech was detected in this call.");
    await expect(plainSummary.getByRole("listitem")).toHaveCount(0);
    await expect(plainSummary.getByTestId("summary-bullet")).toHaveCount(0);
  });
}
