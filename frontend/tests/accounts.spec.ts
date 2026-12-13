import { expect, test } from "@playwright/test";
import { getVerificationLink, mailIdsFor, PASSWORD, signUp, uniqueEmail } from "./helpers";

// Full account flow against the real frontend + backend + Mailpit:
// sign up → verify by email → log in → see profile → change name → log out.
test("sign up, verify email, log in, edit profile and log out", async ({ page, request }) => {
  const email = uniqueEmail();

  // --- Home → Sign up (email typed in uppercase: the page must lowercase it) ---
  await page.goto("/");
  await page.getByRole("link", { name: "Sign up" }).click();
  await expect(page).toHaveURL(/\/signup$/);
  await page.getByLabel("Email").fill(email.toUpperCase());
  await expect(page.getByLabel("Email")).toHaveValue(email);
  await signUp(page, "E2E Tester", email);

  // --- Open the link from the email in Mailpit ---
  const link = await getVerificationLink(request, email);
  await page.goto(link); // backend verifies, then redirects to /login?verified=1
  await expect(page).toHaveURL(/\/login\?verified=1$/);
  await expect(page.getByText("Email verified, you can log in now")).toBeVisible();

  // --- Log in ---
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();

  // --- Profile shows the name and email ---
  await expect(page).toHaveURL(/\/profile$/);
  await expect(page.getByTestId("profile-name")).toHaveText("E2E Tester");
  await expect(page.getByTestId("profile-email")).toHaveText(email);

  // --- Change the name ---
  await page.getByRole("button", { name: "Edit profile" }).click();
  await page.getByLabel("Name").fill("E2E Renamed");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Profile saved")).toBeVisible();
  await expect(page.getByTestId("profile-name")).toHaveText("E2E Renamed");

  // Still there after a reload (really saved in the backend)
  await page.reload();
  await expect(page.getByTestId("profile-name")).toHaveText("E2E Renamed");

  // --- Log out (button in the navbar) ---
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);

  // Logged out: the profile page sends us back to login
  await page.goto("/profile");
  await expect(page).toHaveURL(/\/login$/);
});

test("opening sign up again shows an empty form", async ({ page }) => {
  await signUp(page, "E2E Signup Again", uniqueEmail()); // ends on "Check your email..."

  // Leave the page and come back to it
  await page.getByRole("link", { name: "Go to log in" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.getByRole("link", { name: "Sign up" }).click();
  await expect(page).toHaveURL(/\/signup$/);

  // getByRole only finds visible elements (Next.js keeps other pages hidden in memory)
  await expect(page.getByRole("textbox", { name: "Name", exact: true })).toHaveValue("");
  await expect(page.getByRole("textbox", { name: "Email" })).toHaveValue("");
  await expect(page.getByText("Check your email to verify your account")).toBeHidden();
});

test("unverified user sees 403 message and can resend the email", async ({ page, request }) => {
  const email = uniqueEmail();
  await signUp(page, "E2E Unverified", email);
  await expect.poll(async () => (await mailIdsFor(request, email)).length, { timeout: 10_000 }).toBe(1);

  // Try to log in without verifying
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByText("Please verify your email first")).toBeVisible();
  await expect(page).toHaveURL(/\/login$/);

  // Resend: a second email arrives in Mailpit
  await page.getByRole("button", { name: "Resend verification email" }).click();
  await expect(page.getByText("If that email is registered and not yet verified, we sent a new link.")).toBeVisible();
  await expect.poll(async () => (await mailIdsFor(request, email)).length, { timeout: 10_000 }).toBe(2);
});

test("invalid verification link shows an error", async ({ page }) => {
  await page.goto("/login?verified=0");

  await expect(page.getByText("Link invalid or expired")).toBeVisible();
  await expect(page.getByRole("button", { name: "Resend verification email" })).toBeVisible();
});

test("wrong password shows an error", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("nobody-e2e@example.com");
  await page.getByLabel("Password").fill("wrong-password");
  await page.getByRole("button", { name: "Log in" }).click();

  // (Not getByRole("alert"): Next.js adds its own hidden alert element for page changes)
  await expect(page.getByText("Invalid email or password")).toBeVisible();
  await expect(page).toHaveURL(/\/login$/);
});
