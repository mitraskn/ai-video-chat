import { expect, test } from "@playwright/test";
import { createVerifiedUser, PASSWORD } from "./helpers";

// Profile page (details, edit, change password) and the navbar.
// Every test signs up a brand-new fake user through Mailpit.

test("profile shows details, and bio and city can be edited", async ({ page, request }) => {
  const email = await createVerifiedUser(page, request, "E2E Profile");

  // --- Details of a brand-new user ---
  await expect(page.getByTestId("profile-name")).toHaveText("E2E Profile");
  await expect(page.getByTestId("profile-email")).toHaveText(email);
  await expect(page.getByText("Verified", { exact: true })).toBeVisible();
  await expect(page.getByText(/^Joined /)).toBeVisible();
  await expect(page.getByTestId("profile-bio")).toHaveText("No bio yet");
  await expect(page.getByTestId("profile-city")).toHaveText("No city");
  await expect(page.getByTestId("friends-count")).toHaveText("0");
  await expect(page.getByTestId("video-calls-count")).toHaveText("0");
  await expect(page.getByTestId("audio-calls-count")).toHaveText("0");
  await expect(page.getByText("Video calls", { exact: true })).toBeVisible();
  await expect(page.getByText("Audio calls", { exact: true })).toBeVisible();

  // --- Edit bio and city ---
  await page.getByRole("button", { name: "Edit profile" }).click();
  await page.getByLabel("Bio").fill("I love video calls");
  await expect(page.getByText("18/160")).toBeVisible(); // character counter
  await page.getByLabel("City").fill("Chennai");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Profile saved")).toBeVisible();
  await expect(page.getByTestId("profile-bio")).toHaveText("I love video calls");
  await expect(page.getByTestId("profile-city")).toHaveText("Chennai");

  // Still there after a reload (really saved in the backend)
  await page.reload();
  await expect(page.getByTestId("profile-bio")).toHaveText("I love video calls");
  await expect(page.getByTestId("profile-city")).toHaveText("Chennai");

  // --- Clearing the city ---
  await page.getByRole("button", { name: "Edit profile" }).click();
  await page.getByLabel("City").fill("");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByTestId("profile-city")).toHaveText("No city");

  // --- Cancel leaves everything unchanged ---
  await page.getByRole("button", { name: "Edit profile" }).click();
  await page.getByLabel("Bio").fill("Not saved");
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByTestId("profile-bio")).toHaveText("I love video calls");
});

test("change password: errors, then success and log in with the new one", async ({ page, request }) => {
  const email = await createVerifiedUser(page, request, "E2E Password");
  const newPassword = "Brand-New-Kite-31";

  // exact: true because "New password" is also part of "Confirm new password"
  const current = page.getByLabel("Current password", { exact: true });
  const fresh = page.getByLabel("New password", { exact: true });
  const confirm = page.getByLabel("Confirm new password", { exact: true });
  const submit = page.getByRole("button", { name: "Change password" });

  // --- Confirm doesn't match (checked in the browser) ---
  await current.fill(PASSWORD);
  await fresh.fill(newPassword);
  await confirm.fill("something-else");
  await submit.click();
  await expect(page.getByText("New passwords do not match")).toBeVisible();

  // --- Wrong current password (checked by the backend) ---
  await current.fill("wrong-password");
  await confirm.fill(newPassword);
  await submit.click();
  await expect(page.getByText("Current password is incorrect")).toBeVisible();

  // --- Same as the current password (checked by the backend) ---
  await current.fill(PASSWORD);
  await fresh.fill(PASSWORD);
  await confirm.fill(PASSWORD);
  await submit.click();
  await expect(page.getByText("New password must be different from the current password")).toBeVisible();

  // --- Success: boxes are cleared ---
  await current.fill(PASSWORD);
  await fresh.fill(newPassword);
  await confirm.fill(newPassword);
  await submit.click();
  await expect(page.getByText("Password changed")).toBeVisible();
  await expect(current).toHaveValue("");

  // --- Log out, the old password fails, the new one works ---
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  // cacheComponents (next.config.ts) keeps the profile page in the page, hidden,
  // so "Password" must match exactly (not "Current password" etc.).
  const loginPassword = page.getByLabel("Password", { exact: true });
  await page.getByLabel("Email", { exact: true }).fill(email);
  await loginPassword.fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByText("Invalid email or password")).toBeVisible();

  await loginPassword.fill(newPassword);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/profile$/);
});

// Runs inside the browser page: remembers every name the profile page ever
// SHOWED (visible on screen), even for a split second.
function recordShownProfileNames() {
  const w = window as unknown as { shownNames: string[] };
  w.shownNames = [];
  new MutationObserver(() => {
    document.querySelectorAll('[data-testid="profile-name"]').forEach((el) => {
      const name = el.textContent ?? "";
      // checkVisibility() is false for pages Next.js keeps hidden in memory
      if (el.checkVisibility() && !w.shownNames.includes(name)) w.shownNames.push(name);
    });
  }).observe(document, { subtree: true, childList: true, characterData: true, attributes: true });
}

test("after log out, the next user never sees the previous user's profile", async ({ browser, page, request }) => {
  // User B is created in a separate browser, so this tab only ever had user A
  const otherContext = await browser.newContext();
  const emailB = await createVerifiedUser(await otherContext.newPage(), request, "E2E Second User");
  await otherContext.close();

  // User A logs in in this tab and sees their profile
  const emailA = await createVerifiedUser(page, request, "E2E First User");
  await expect(page.getByTestId("profile-name")).toHaveText("E2E First User");

  // Start recording names shown, in this page and in any page loaded later
  await page.addInitScript(recordShownProfileNames);
  await page.evaluate(recordShownProfileNames);

  // A logs out, B logs in in the SAME tab
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.evaluate(() => ((window as unknown as { shownNames: string[] }).shownNames = [])); // forget A's own visit
  await page.getByRole("textbox", { name: "Email" }).fill(emailB);
  await page.getByRole("textbox", { name: "Password" }).fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/profile$/);
  await expect(page.getByTestId("profile-name")).toHaveText("E2E Second User");

  // A's name was never on screen after B logged in...
  const shown = await page.evaluate(() => (window as unknown as { shownNames: string[] }).shownNames);
  expect(shown).toEqual(["E2E Second User"]);
  // ...and A's email isn't even in a hidden part of the page (textContent includes hidden text)
  await expect(page.locator("body")).not.toContainText(emailA);
});

test("navbar links work, and Home welcomes a logged-in user", async ({ page, request }) => {
  await createVerifiedUser(page, request, "E2E Navbar");
  const nav = page.getByRole("navigation", { name: "Main" });

  await nav.getByRole("link", { name: "Home" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByText("Welcome back, E2E Navbar!")).toBeVisible();

  await nav.getByRole("link", { name: "Friends" }).click();
  await expect(page).toHaveURL(/\/friends$/);
  // The current page is highlighted
  await expect(nav.getByRole("link", { name: "Friends" })).toHaveAttribute("aria-current", "page");

  await nav.getByRole("link", { name: "Calls" }).click();
  await expect(page).toHaveURL(/\/calls$/);

  await nav.getByRole("link", { name: "Profile" }).click();
  await expect(page).toHaveURL(/\/profile$/);
});

test("on a phone the navbar links are in the menu", async ({ page, request }) => {
  await page.setViewportSize({ width: 390, height: 800 }); // phone-sized screen
  await createVerifiedUser(page, request, "E2E Phone");
  const nav = page.getByRole("navigation", { name: "Main" });

  // Links are hidden until the menu is opened
  await expect(page.getByRole("link", { name: "Friends" })).toBeHidden();
  await nav.getByRole("button", { name: "Menu" }).click();
  await page.getByRole("link", { name: "Friends" }).click();
  await expect(page).toHaveURL(/\/friends$/);
  await expect(page.getByRole("link", { name: "Friends" })).toBeHidden(); // menu closed again
});

test("logged out: no app links in the navbar", async ({ page }) => {
  await page.goto("/login");

  const nav = page.getByRole("navigation", { name: "Main" });
  await expect(nav.getByRole("link", { name: "AI Video & Audio Chat" })).toBeVisible();
  await expect(nav.getByRole("link", { name: "Friends" })).toHaveCount(0);
  await expect(nav.getByRole("button", { name: "Log out" })).toHaveCount(0);
});
