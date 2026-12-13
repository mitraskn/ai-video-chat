import { expect, Page, test } from "@playwright/test";
import { createVerifiedUser } from "./helpers";

// Visited pages stay in memory, hidden (cacheComponents in next.config.ts). If two
// pages used the same input id, a label could point to the HIDDEN page's box:
// clicking it (or a screen reader) would go to the wrong place.

// The ids of all form boxes on the page that is showing now
async function visibleInputIds(page: Page): Promise<string[]> {
  return page.locator("main input[id]:visible, main textarea[id]:visible").evaluateAll((els) => els.map((el) => el.id));
}

test("form box ids are different on every page", async ({ page, request }) => {
  const idsByPage: Record<string, string[]> = {};

  // Logged out pages (full page loads, so only that page is in the document)
  for (const url of ["/login", "/signup", "/forgot-password", "/reset-password?token=x"]) {
    await page.goto(url);
    await expect(page.locator("main input").first()).toBeVisible();
    idsByPage[url] = await visibleInputIds(page);
  }

  // Profile page with the edit form open (name, bio, city, change password)
  await createVerifiedUser(page, request, "E2E Form Ids");
  await page.getByRole("button", { name: "Edit profile" }).click();
  await expect(page.getByLabel("Bio")).toBeVisible();
  idsByPage["/profile"] = await visibleInputIds(page);

  // Every id may appear on ONE page only
  const seen = new Map<string, string>();
  for (const [url, ids] of Object.entries(idsByPage)) {
    expect(ids.length, `form boxes found on ${url}`).toBeGreaterThan(0);
    for (const id of ids) {
      expect(seen.get(id), `id "${id}" is used on ${url} and ${seen.get(id)}`).toBeUndefined();
      seen.set(id, url);
    }
  }
});

test("Email and Password labels find the visible box after moving between Log in and Sign up", async ({ page }) => {
  // By role: getByRole skips hidden elements, and a box is only named "Email" when its
  // label points to it. So exactly one visible "Email" box = the label works.
  const email = page.getByRole("textbox", { name: "Email", exact: true });
  // Password boxes have no textbox role, so: boxes the "Password" labels point to, visible only
  const password = page.getByLabel("Password", { exact: true }).filter({ visible: true });

  await page.goto("/login");
  await page.getByRole("link", { name: "Sign up" }).click(); // in-app: the login page stays in memory
  await expect(page.getByRole("heading", { name: "Sign up" })).toBeVisible();
  await expect(email).toHaveCount(1);
  await expect(page.getByRole("textbox", { name: "Name", exact: true })).toHaveCount(1);
  await expect(password).toHaveCount(1);
  await email.fill("someone@example.com");
  await expect(email).toHaveValue("someone@example.com");

  await page.getByRole("link", { name: "Log in" }).click(); // now the sign-up page is in memory too
  await expect(page.getByRole("heading", { name: "Log in" })).toBeVisible();
  await expect(email).toHaveCount(1);
  await expect(email).toHaveValue(""); // the login box, not the sign-up one
  await expect(password).toHaveCount(1);
});
