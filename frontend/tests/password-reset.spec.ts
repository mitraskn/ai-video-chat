import { expect, test } from "@playwright/test";
import { getResetLink, getVerificationLink, PASSWORD, signUp, uniqueEmail } from "./helpers";

// Forgot password: the reset email is read from Mailpit, like the verification email.

const NEW_PASSWORD = "Green-Lamp-77";
const SAME_MESSAGE = "If an account exists for this email, we sent a reset link";

test("forgot password: email link, new password, link works only once", async ({ page, request }) => {
  // A verified user (not logged in)
  const email = uniqueEmail();
  await signUp(page, "E2E Reset", email);
  await page.goto(await getVerificationLink(request, email));

  // --- Login page → Forgot password ---
  await page.goto("/login");
  await page.getByRole("link", { name: "Forgot password?" }).click();
  await expect(page).toHaveURL(/\/forgot-password$/);
  await expect(page).toHaveTitle("Forgot password - AI Video & Audio Chat");

  // By role, not label: the login page stays in memory (hidden) with its own Email box
  await page.getByRole("textbox", { name: "Email", exact: true }).fill(email);
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByText(SAME_MESSAGE)).toBeVisible();

  // --- Open the link from the email ---
  const link = await getResetLink(request, email);
  await page.goto(link);
  await expect(page).toHaveTitle("Reset password - AI Video & Audio Chat");

  // Passwords that don't match are caught before anything is sent
  await page.getByLabel("New password").fill(NEW_PASSWORD);
  await page.getByLabel("Confirm password").fill("Something-Else-1");
  await page.getByRole("button", { name: "Set new password" }).click();
  await expect(page.getByText("New passwords do not match")).toBeVisible();

  // The backend checks the sign-up rules too (a very common password)
  await page.getByLabel("New password").fill("password123");
  await page.getByLabel("Confirm password").fill("password123");
  await page.getByRole("button", { name: "Set new password" }).click();
  await expect(page.getByText(/too common/)).toBeVisible();

  // --- A good password: back to Login with a success message ---
  await page.getByLabel("New password").fill(NEW_PASSWORD);
  await page.getByLabel("Confirm password").fill(NEW_PASSWORD);
  await page.getByRole("button", { name: "Set new password" }).click();
  await expect(page).toHaveURL(/\/login\?reset=1$/);
  await expect(page.getByText("Password changed, you can log in now")).toBeVisible();

  // The old password no longer works, the new one does
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByText("Invalid email or password")).toBeVisible();
  await page.getByLabel("Password", { exact: true }).fill(NEW_PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/profile$/);

  // --- The same link a second time: refused ---
  await page.goto(link);
  await page.getByLabel("New password").fill("Another-Pass-99");
  await page.getByLabel("Confirm password").fill("Another-Pass-99");
  await page.getByRole("button", { name: "Set new password" }).click();
  await expect(page.getByText("Link invalid or expired")).toBeVisible();
  await expect(page.getByRole("link", { name: "Ask for a new link" })).toBeVisible();
});

test("forgot password: unknown email gets the same message", async ({ page }) => {
  await page.goto("/forgot-password");
  await page.getByLabel("Email").fill(uniqueEmail()); // no account
  await page.getByRole("button", { name: "Send reset link" }).click();

  await expect(page.getByText(SAME_MESSAGE)).toBeVisible();
});

test("reset password page without a token shows an error", async ({ page }) => {
  await page.goto("/reset-password");

  await expect(page.getByText("Link invalid or expired")).toBeVisible();
  await page.getByRole("link", { name: "Ask for a new link" }).click();
  await expect(page).toHaveURL(/\/forgot-password$/);
});

test("logged out: forgot and reset pages show no app links, and work after in-app navigation", async ({ page }) => {
  const nav = page.getByRole("navigation", { name: "Main" });

  // Log in → Forgot password by clicking (no full page load). The login page then
  // stays in memory, hidden, so this checks the Email label finds the right box.
  await page.goto("/login");
  await page.getByLabel("Email").fill("someone@example.com"); // the hidden login form keeps this
  await page.getByRole("link", { name: "Forgot password?" }).click();
  await expect(page).toHaveURL(/\/forgot-password$/);
  await expect(nav.getByRole("link", { name: "Friends" })).toHaveCount(0);
  await expect(nav.getByRole("button", { name: "Log out" })).toHaveCount(0);

  // getByRole skips hidden elements, so this is the VISIBLE box. It is only named
  // "Email" if its label points to it (not to the hidden login box).
  const email = page.getByRole("textbox", { name: "Email", exact: true });
  await expect(email).toHaveCount(1);
  await expect(email).toBeVisible();
  await email.fill(uniqueEmail());
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByText(SAME_MESSAGE)).toBeVisible();

  await page.goto("/reset-password?token=x");
  await expect(nav.getByRole("link", { name: "Friends" })).toHaveCount(0);
  await expect(nav.getByRole("button", { name: "Log out" })).toHaveCount(0);
});

