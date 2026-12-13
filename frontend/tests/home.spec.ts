import { Browser, expect, test } from "@playwright/test";
import { createVerifiedUser, nameCard, searchByEmail } from "./helpers";

// The home page: logged-out landing page and logged-in dashboard.

test("logged out: headline, highlight, feature cards and buttons", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Video calls with AI summaries");
  await expect(page.getByTestId("highlight")).toHaveText("AI summaries");

  const features = page.getByRole("region", { name: "Features" });
  for (const title of ["Video calls", "Friends", "AI summaries"]) {
    await expect(features.getByRole("heading", { name: title, exact: true })).toBeVisible();
  }

  await page.getByRole("link", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/");
  await page.getByRole("link", { name: "Sign up" }).click();
  await expect(page).toHaveURL(/\/signup$/);
});

test("logged in: welcome banner, empty lists, and quick actions", async ({ page, request }) => {
  await createVerifiedUser(page, request, "E2E Home");
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "Welcome back, E2E Home!" })).toBeVisible();
  await expect(page.getByText("You have 0 friends, 0 video calls and 0 audio calls.")).toBeVisible();
  await expect(page.getByTestId("waiting-requests")).toHaveText("No friend requests waiting");
  await expect(page.getByRole("region", { name: "Recent calls" })).toContainText("No calls yet");

  // Each quick-action card opens its page
  const destinations = [
    { name: "Friends", url: /\/friends$/ },
    { name: "Call history", url: /\/calls$/ },
    { name: "Profile", url: /\/profile$/ },
  ];
  for (const { name, url } of destinations) {
    await page.goto("/");
    await page
      .getByRole("region", { name: "Quick actions" })
      .getByRole("link", { name: new RegExp(`^${name}`) })
      .click();
    await expect(page).toHaveURL(url);
  }
});

// A second user in their own browser (own cookies)
async function otherUser(browser: Browser, request: Parameters<typeof createVerifiedUser>[1], name: string) {
  const page = await (await browser.newContext()).newPage();
  const email = await createVerifiedUser(page, request, name);
  return { page, email };
}

test("waiting friend requests are counted and link to Friends", async ({ browser, page, request }) => {
  const emailA = await createVerifiedUser(page, request, "E2E Home Receiver");
  const sender = await otherUser(browser, request, "E2E Home Sender");

  // The sender sends A a friend request
  await sender.page.goto("/friends");
  await searchByEmail(sender.page, emailA); // waits for the real result, not older same-named users
  const cardA = nameCard(sender.page, "Find people", "E2E Home Receiver");
  await cardA.getByRole("button", { name: "Add friend" }).click();
  await expect(cardA).toContainText("Request sent");

  // A's home page shows it and links to the friends page
  await page.goto("/");
  const waiting = page.getByTestId("waiting-requests");
  await expect(waiting).toHaveText("1 friend request waiting");
  await waiting.click();
  await expect(page).toHaveURL(/\/friends$/);
  await expect(nameCard(page, "Requests received", "E2E Home Sender")).toBeVisible();
});

test("recent calls shows only the newest 3", async ({ page, request }) => {
  await createVerifiedUser(page, request, "E2E Home Calls");

  // 5 FAKE calls, newest first (like the backend), so we don't have to make
  // 5 real calls. Only the browser's request to GET /calls is replaced.
  const fakeCalls = Array.from({ length: 5 }, (_, i) => {
    const time = new Date(Date.UTC(2026, 0, 20 - i, 10, 0, 0)).toISOString();
    return {
      id: 900000 + i,
      other_user: { id: 1, name: `Fake Friend ${i + 1}`, email: `fake${i + 1}@example.com` },
      direction: "outgoing",
      call_type: "video",
      status: "completed",
      started_at: time,
      ended_at: time,
      duration_seconds: 65,
      summary_status: null,
      summary: null,
    };
  });
  await page.route("**/calls", (route) => {
    const req = route.request();
    // Let page loads of /calls and the browser's CORS check (OPTIONS) through
    if (req.resourceType() !== "fetch" || req.method() !== "GET") return route.continue();
    return route.fulfill({
      json: fakeCalls,
      // The API is on another port, so the browser needs these CORS headers
      headers: {
        "Access-Control-Allow-Origin": "http://localhost:3000",
        "Access-Control-Allow-Credentials": "true",
      },
    });
  });

  await page.goto("/");
  const recent = page.getByRole("region", { name: "Recent calls" });
  await expect(recent.getByTestId(/^call-/)).toHaveCount(3);
  await expect(recent).toContainText("Fake Friend 1");
  await expect(recent).toContainText("Fake Friend 3");
  await expect(recent).not.toContainText("Fake Friend 4");
  await expect(recent.getByRole("link", { name: "See all" })).toBeVisible();
});
