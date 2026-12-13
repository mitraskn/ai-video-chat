// Takes the screenshots for user-guide/USER-GUIDE.md by walking through the
// real app (production build) with two fresh fake users.
// Run with:  npm run docs:screenshots   (see playwright.screenshots.config.ts)
import path from "node:path";
import { Browser, expect, Page, test } from "@playwright/test";
import {
  callFriend,
  expectVideoPlaying,
  getResetLink,
  getVerificationLink,
  nameCard,
  PASSWORD,
  searchByEmail,
  uniqueEmail,
} from "../tests/helpers";

const OUT = path.join(__dirname, "..", "..", "user-guide", "images"); // <project root>/user-guide/images
const NEW_PASSWORD = "Green-Lamp-77";
const NAME_A = "Asha Demo";
const NAME_B = "Ravi Demo";

// Save one screenshot of what is on screen (not the whole long page)
async function shot(page: Page, file: string) {
  await page.screenshot({ path: path.join(OUT, file), animations: "disabled" });
}

// A browser window with its own cookies, desktop size, light theme
async function newWindow(browser: Browser): Promise<Page> {
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  await context.addInitScript(() => localStorage.setItem("theme", "light"));
  return context.newPage();
}

// A sample call for the Call history picture (the real summary needs Whisper + Ollama)
function sampleCalls() {
  const ended = new Date();
  const started = new Date(ended.getTime() - 4 * 60_000);
  const call = (id: number, callType: string, status: string, duration: number, summary: string | null) => ({
    id,
    other_user: { id: 1, name: NAME_B, email: "ravi@example.com" },
    direction: "outgoing",
    call_type: callType,
    status,
    started_at: started.toISOString(),
    ended_at: ended.toISOString(),
    duration_seconds: duration,
    summary_status: summary ? "done" : null,
    summary,
  });
  return [
    call(1, "video", "completed", 214, "- Ravi will send the project report on Friday\n- They will meet at the library at 3 pm\n- Asha will bring the slides"),
    call(2, "audio", "missed", 0, null),
  ];
}

test("user guide screenshots", async ({ browser, request }) => {
  const emailA = uniqueEmail();
  const emailB = uniqueEmail();
  const a = await newWindow(browser);

  // ---------- Sign up and verify ----------
  await a.goto("/signup");
  await a.getByLabel("Name").fill(NAME_A);
  await a.getByLabel("Email").fill(emailA);
  await a.getByLabel("Password").fill(PASSWORD);
  await shot(a, "01-sign-up.png");
  await a.getByRole("button", { name: "Sign up" }).click();
  await expect(a.getByText("Check your email to verify your account")).toBeVisible();
  await shot(a, "02-check-email.png");

  await a.goto(await getVerificationLink(request, emailA));
  await expect(a.getByText("Email verified, you can log in now")).toBeVisible();
  await a.getByLabel("Email").fill(emailA);
  await shot(a, "03-log-in.png");

  // ---------- Forgot password ----------
  await a.getByRole("link", { name: "Forgot password?" }).click();
  // Wait for the new page first, or the login page's Email box may still be the one found
  await expect(a.getByRole("heading", { name: "Forgot password" })).toBeVisible();
  // By role: the hidden login page (kept in memory) also has an Email box
  await a.getByRole("textbox", { name: "Email", exact: true }).fill(emailA);
  await a.getByRole("button", { name: "Send reset link" }).click();
  await expect(a.getByText("If an account exists for this email, we sent a reset link")).toBeVisible();
  await shot(a, "04-forgot-password.png");

  await a.goto(await getResetLink(request, emailA));
  await a.getByLabel("New password").fill(NEW_PASSWORD);
  await a.getByLabel("Confirm password").fill(NEW_PASSWORD);
  await shot(a, "05-reset-password.png");
  await a.getByRole("button", { name: "Set new password" }).click();
  await expect(a.getByText("Password changed, you can log in now")).toBeVisible();
  await shot(a, "06-password-changed.png");

  await a.getByLabel("Email").fill(emailA);
  await a.getByLabel("Password", { exact: true }).fill(NEW_PASSWORD);
  await a.getByRole("button", { name: "Log in" }).click();
  await expect(a).toHaveURL(/\/profile$/);

  // ---------- Profile ----------
  await a.getByRole("button", { name: "Edit profile" }).click();
  await a.getByLabel("Bio").fill("I love catching up with friends");
  await a.getByLabel("City").fill("Chennai");
  await shot(a, "07-edit-profile.png");
  await a.getByRole("button", { name: "Save" }).click();
  await expect(a.getByText("Profile saved")).toBeVisible();
  await shot(a, "08-profile.png");

  // ---------- Friends ----------
  const b = await newWindow(browser);
  await b.goto("/signup");
  await b.getByLabel("Name").fill(NAME_B);
  await b.getByLabel("Email").fill(emailB);
  await b.getByLabel("Password").fill(PASSWORD);
  await b.getByRole("button", { name: "Sign up" }).click();
  await expect(b.getByText("Check your email to verify your account")).toBeVisible();
  await b.goto(await getVerificationLink(request, emailB));
  await b.getByLabel("Email").fill(emailB);
  await b.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await b.getByRole("button", { name: "Log in" }).click();
  await expect(b).toHaveURL(/\/profile$/);

  await a.goto("/friends");
  await searchByEmail(a, emailB);
  await shot(a, "09-find-people.png");
  await nameCard(a, "Find people", NAME_B).getByRole("button", { name: "Add friend" }).click();
  await expect(nameCard(a, "Find people", NAME_B)).toContainText("Request sent");

  // Pictures must show only the two demo users: search Asha's email so "Find people"
  // doesn't list the other accounts in the database
  await b.goto("/friends");
  await expect(nameCard(b, "Requests received", NAME_A)).toBeVisible();
  await searchByEmail(b, emailA);
  await shot(b, "10-friend-request.png");
  await nameCard(b, "Requests received", NAME_A).getByRole("button", { name: "Accept" }).click();
  await expect(b.getByRole("region", { name: "My friends" }).getByTestId(`person-${emailA}`)).toBeVisible();

  await a.reload();
  await searchByEmail(a, emailB);
  await expect(nameCard(a, "Find people", NAME_B)).toContainText("Added as friends");
  await shot(a, "11-friends.png");

  // ---------- Video call ----------
  // Ravi stays on his Friends page, where "Find people" still shows only Asha
  // (reloading would show the other accounts, and the call connection would restart)
  await expect(nameCard(b, "Find people", NAME_A)).toContainText("Added as friends");
  await callFriend(a, emailB, "Video call");
  const popup = b.getByRole("dialog", { name: "Incoming call" });
  await expect(popup).toBeVisible();
  await shot(b, "12-incoming-call.png");
  await popup.getByRole("button", { name: "Accept" }).click();
  await expectVideoPlaying(a, "remote-video");
  await shot(a, "13-video-call.png");

  await a.getByRole("button", { name: "Mute", exact: true }).click();
  await a.getByRole("button", { name: "Camera off" }).click();
  await expect(b.getByTestId("remote-video-avatar")).toBeVisible();
  await shot(a, "14-mute-camera-off.png");
  await a.getByRole("button", { name: "End call" }).click();
  await expect(a.getByTestId("call-message")).toHaveText("Call ended");
  await shot(a, "15-call-ended.png");

  // ---------- Audio call ----------
  await a.goto("/friends");
  await callFriend(a, emailB, "Audio call");
  await b.getByRole("dialog", { name: "Incoming call" }).getByRole("button", { name: "Accept" }).click();
  await expect(a.getByTestId("call-timer")).toBeVisible();
  await expect(a.getByTestId("remote-video-avatar")).toContainText(NAME_B);
  await shot(a, "16-audio-call.png");
  await a.getByRole("button", { name: "End call" }).click();
  await expect(a.getByTestId("call-message")).toHaveText("Call ended");

  // ---------- Call history (sample summary) ----------
  await a.route("**/calls", (route) => {
    const req = route.request();
    if (req.resourceType() !== "fetch" || req.method() !== "GET") return route.continue();
    return route.fulfill({
      json: sampleCalls(),
      headers: { "Access-Control-Allow-Origin": "http://localhost:3000", "Access-Control-Allow-Credentials": "true" },
    });
  });
  await a.goto("/calls");
  await expect(a.getByTestId("call-1").getByTestId("call-summary")).toBeVisible();
  await shot(a, "17-call-history.png");

  // ---------- Home and theme ----------
  await a.goto("/");
  await expect(a.getByRole("heading", { name: `Welcome back, ${NAME_A}!` })).toBeVisible();
  await shot(a, "18-home.png");
  await a.getByRole("button", { name: "Switch to dark theme" }).click();
  await expect(a.locator("html")).toHaveAttribute("data-theme", "dark");
  await shot(a, "19-dark-theme.png");
});
