import { expect, test } from "@playwright/test";
import { createVerifiedUser } from "./helpers";

// Every page has its own browser tab title ending in the app name.

test("logged out pages have their own tab titles", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveTitle("AI Video & Audio Chat");
  await page.goto("/login");
  await expect(page).toHaveTitle("Log in - AI Video & Audio Chat");
  await page.goto("/signup");
  await expect(page).toHaveTitle("Sign up - AI Video & Audio Chat");
});

test("logged in pages have their own tab titles", async ({ page, request }) => {
  await createVerifiedUser(page, request, "E2E Titles");

  const pages = [
    { url: "/", title: "AI Video & Audio Chat" },
    { url: "/friends", title: "Friends - AI Video & Audio Chat" },
    { url: "/calls", title: "Call history - AI Video & Audio Chat" },
    { url: "/profile", title: "Profile - AI Video & Audio Chat" },
    { url: "/call", title: "Call - AI Video & Audio Chat" }, // shows "No call in progress"
  ];
  for (const { url, title } of pages) {
    await page.goto(url);
    await expect(page).toHaveTitle(title);
  }
});
