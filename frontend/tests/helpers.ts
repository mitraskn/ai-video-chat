// Shared helpers for the Playwright tests (this file is not a test itself).
import { APIRequestContext, Browser, expect, Page } from "@playwright/test";

// Mailpit catches every email the backend sends in development.
export const MAILPIT_URL = process.env.MAILPIT_URL ?? "http://localhost:8025";
export const PASSWORD = "Blue-Kettle-42";

// A new fake email every run, so sign-up never hits "Email already registered"
export function uniqueEmail(): string {
  return `e2e-${Date.now()}-${Math.floor(Math.random() * 1000)}@example.com`;
}

// Fill in and submit the sign-up form, then check the "check your email" message.
export async function signUp(page: Page, name: string, email: string) {
  await page.goto("/signup");
  await page.getByLabel("Name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign up" }).click();
  await expect(page.getByText("Check your email to verify your account")).toBeVisible();
}

// Mailpit API: list the IDs of all emails sent to this address (newest first).
export async function mailIdsFor(request: APIRequestContext, email: string): Promise<string[]> {
  const res = await request.get(`${MAILPIT_URL}/api/v1/search`, {
    params: { query: `to:"${email}"` },
  });
  expect(res.ok()).toBeTruthy();
  const data: { messages: { ID: string }[] } = await res.json();
  return data.messages.map((m) => m.ID);
}

// Wait for the verification email to arrive, then return the link inside it.
export async function getVerificationLink(request: APIRequestContext, email: string): Promise<string> {
  // The backend sends the email in the background, so keep checking for a few seconds
  await expect.poll(async () => (await mailIdsFor(request, email)).length, { timeout: 10_000 }).toBeGreaterThan(0);
  const [newestId] = await mailIdsFor(request, email);

  const res = await request.get(`${MAILPIT_URL}/api/v1/message/${newestId}`);
  const message: { Subject: string; Text: string } = await res.json();
  expect(message.Subject).toBe("Verify your email");

  const link = message.Text.match(/https?:\/\/\S+\/verify\?token=\S+/)?.[0];
  expect(link, "verification link in the email").toBeTruthy();
  return link!;
}

// Wait for the "Reset your password" email, then return the reset link inside it.
// Searches by subject too, because the inbox also has the verification email.
export async function getResetLink(request: APIRequestContext, email: string): Promise<string> {
  const search = async () => {
    const res = await request.get(`${MAILPIT_URL}/api/v1/search`, {
      params: { query: `to:"${email}" subject:"Reset your password"` },
    });
    expect(res.ok()).toBeTruthy();
    const data: { messages: { ID: string }[] } = await res.json();
    return data.messages.map((m) => m.ID);
  };
  // Sent in the background by the backend, so keep checking for a few seconds
  await expect.poll(async () => (await search()).length, { timeout: 10_000 }).toBeGreaterThan(0);
  const [newestId] = await search();

  const res = await request.get(`${MAILPIT_URL}/api/v1/message/${newestId}`);
  const message: { Text: string } = await res.json();
  const link = message.Text.match(/https?:\/\/\S+\/reset-password\?token=\S+/)?.[0];
  expect(link, "reset link in the email").toBeTruthy();
  return link!;
}

// Log in through the login page; ends on /profile.
export async function logIn(page: Page, email: string) {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/profile$/);
}

// Sign up, verify through Mailpit, and log in. Returns the new user's email.
export async function createVerifiedUser(page: Page, request: APIRequestContext, name: string): Promise<string> {
  const email = uniqueEmail();
  await signUp(page, name, email);
  await page.goto(await getVerificationLink(request, email));
  await expect(page).toHaveURL(/\/login\?verified=1$/);
  await logIn(page, email);
  return email;
}

// A person card in a section of the friends page that shows NO emails (Find people,
// Requests received, Requests sent): found by the person's name. (Friends' cards
// show the email and are found with getByTestId(`person-<email>`).)
export function nameCard(page: Page, sectionName: string, name: string) {
  return page
    .getByRole("region", { name: sectionName })
    .getByTestId("person")
    .filter({ hasText: name });
}

// Make two logged-in users friends through the friends page:
// A finds B by B's full email, sends a request, B accepts. Both pages end on /friends.
// Search "Find people" for a full email (finds exactly one person) and wait for
// THAT result. Until it arrives the page still shows the "browse everyone" list,
// which may contain older test users with the same name.
export async function searchByEmail(page: Page, email: string) {
  // Start listening BEFORE clicking, so the backend's reply can't be missed
  const reply = page.waitForResponse((res) => {
    const url = new URL(res.url());
    return url.pathname.endsWith("/users") && url.searchParams.get("search") === email;
  });
  await page.getByLabel("Search by name or email").fill(email);
  await page.getByRole("button", { name: "Search" }).click();
  await reply;
  await expect(page.getByRole("region", { name: "Find people" }).getByTestId("person")).toHaveCount(1);
}

export async function makeFriends(
  pageA: Page,
  pageB: Page,
  emailA: string,
  emailB: string,
  nameA: string,
  nameB: string,
) {
  await pageA.goto("/friends");
  await searchByEmail(pageA, emailB);
  const cardB = nameCard(pageA, "Find people", nameB);
  await cardB.getByRole("button", { name: "Add friend" }).click();
  await expect(cardB).toContainText("Request sent");

  await pageB.goto("/friends");
  await nameCard(pageB, "Requests received", nameA).getByRole("button", { name: "Accept" }).click();
  await expect(pageB.getByRole("region", { name: "My friends" }).getByTestId(`person-${emailA}`)).toBeVisible();

  await pageA.reload();
  await expect(pageA.getByRole("region", { name: "My friends" }).getByTestId(`person-${emailB}`)).toBeVisible();
}

// ---------- Calls ----------

// A new browser context = its own cookies, like a separate browser window
export async function newUserPage(browser: Browser): Promise<Page> {
  const context = await browser.newContext();
  return context.newPage();
}

// Two verified users who are friends, each in their own browser. Both pages end on /friends.
export async function twoFriends(browser: Browser, request: APIRequestContext, prefix: string) {
  const pageA = await newUserPage(browser);
  const pageB = await newUserPage(browser);
  const nameA = `${prefix} A`;
  const nameB = `${prefix} B`;
  const emailA = await createVerifiedUser(pageA, request, nameA);
  const emailB = await createVerifiedUser(pageB, request, nameB);
  await makeFriends(pageA, pageB, emailA, emailB, nameA, nameB);
  return { pageA, pageB, nameA, nameB, emailA, emailB };
}

// Click "Video call" / "Audio call" next to a friend in "My friends"
export async function callFriend(page: Page, email: string, kind: "Video call" | "Audio call") {
  await page
    .getByRole("region", { name: "My friends" })
    .getByTestId(`person-${email}`)
    .getByRole("button", { name: kind })
    .click();
}

// True when a <video> is really showing pictures (WebRTC frames arrived)
export async function expectVideoPlaying(page: Page, testId: string) {
  await expect
    .poll(
      () => page.getByTestId(testId).evaluate((video: HTMLVideoElement) => video.videoWidth > 0 && !video.paused),
      { timeout: 15_000 },
    )
    .toBe(true);
}

// Are any camera/mic tracks still running in this page?
export async function liveTrackCount(page: Page): Promise<number> {
  return page.evaluate(() =>
    Array.from(document.querySelectorAll("video"))
      .flatMap((video) => (video.srcObject as MediaStream | null)?.getTracks() ?? [])
      .filter((track) => track.readyState === "live").length,
  );
}

// How LOUD the friend's audio is in this page (0 = silence, 1 = loudest),
// measured on the sound that really arrived over WebRTC. Chromium's fake mic
// beeps about once a second, so we listen for 1.5 seconds and keep the peak.
export async function remoteAudioLevel(page: Page): Promise<number> {
  return page.getByTestId("remote-video").evaluate(async (video: HTMLVideoElement) => {
    const stream = video.srcObject as MediaStream | null;
    if (!stream || stream.getAudioTracks().length === 0) return 0;
    const audio = new AudioContext();
    await audio.resume();
    const analyser = audio.createAnalyser();
    analyser.fftSize = 2048;
    audio.createMediaStreamSource(stream).connect(analyser);
    const samples = new Float32Array(analyser.fftSize);
    let peak = 0;
    const end = performance.now() + 1500;
    while (performance.now() < end) {
      await new Promise((resolve) => setTimeout(resolve, 40));
      analyser.getFloatTimeDomainData(samples);
      for (const sample of samples) peak = Math.max(peak, Math.abs(sample));
    }
    await audio.close();
    return peak;
  });
}

// How BRIGHT the friend's video is in this page (0 = black, 255 = white),
// measured on the picture that really arrived. Chromium's fake camera shows a
// colourful test pattern; a disabled camera track sends black frames.
export async function remoteVideoBrightness(page: Page): Promise<number> {
  return page.getByTestId("remote-video").evaluate((video: HTMLVideoElement) => {
    const canvas = document.createElement("canvas");
    canvas.width = 64;
    canvas.height = 48;
    const context = canvas.getContext("2d")!;
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;
    let total = 0;
    for (let i = 0; i < pixels.length; i += 4) total += (pixels[i] + pixels[i + 1] + pixels[i + 2]) / 3;
    return total / (pixels.length / 4);
  });
}
