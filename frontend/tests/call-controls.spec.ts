import { Browser, APIRequestContext, expect, Page, test } from "@playwright/test";
import { callFriend, remoteAudioLevel, remoteVideoBrightness, twoFriends } from "./helpers";

// The call screen's controls: mute and camera off must REALLY stop sending
// sound/picture to the friend, so these tests measure what arrives in the
// friend's browser, not just which button is shown.

// Each test signs up two users, makes them friends, connects a real call and
// then waits for real sound/pictures: more than Playwright's default 30 s,
// especially right after the dev server starts and still compiles pages.
test.describe.configure({ timeout: 90_000 });

// Thresholds for the measurements (see helpers.ts)
const SOUND = 0.01; // the fake mic's beep is far louder than this
const SILENCE = 0.005;
const PICTURE = 20; // the fake camera's test pattern is far brighter than this
const BLACK = 5;

// Two friends in a connected call (A called B, B accepted)
async function connectedCall(
  browser: Browser,
  request: APIRequestContext,
  prefix: string,
  kind: "Video call" | "Audio call",
) {
  const friends = await twoFriends(browser, request, prefix);
  await callFriend(friends.pageA, friends.emailB, kind);
  await friends.pageB.getByRole("dialog", { name: "Incoming call" }).getByRole("button", { name: "Accept" }).click();
  await expect(friends.pageA.getByTestId("call-timer")).toBeVisible();
  await expect(friends.pageB.getByTestId("call-timer")).toBeVisible();
  return friends;
}

async function endCall(page: Page) {
  await page.getByRole("button", { name: "End call" }).click();
  await expect(page.getByTestId("call-message")).toHaveText("Call ended");
}

test("mute really stops A's sound reaching B", async ({ browser, request }) => {
  const { pageA, pageB, nameA } = await connectedCall(browser, request, "E2E Mute", "Video call");

  // The timer counts up
  const timer = pageA.getByTestId("call-timer");
  await expect(timer).toHaveText(/^0:\d\d$/);
  const firstReading = await timer.textContent();
  await expect(timer).not.toHaveText(firstReading!, { timeout: 5_000 });

  // B hears A's (fake) microphone
  await expect.poll(() => remoteAudioLevel(pageB), { timeout: 15_000 }).toBeGreaterThan(SOUND);

  // --- A mutes ---
  await pageA.getByRole("button", { name: "Mute", exact: true }).click();
  const unmute = pageA.getByRole("button", { name: "Unmute" });
  await expect(unmute).toHaveAttribute("aria-pressed", "true"); // the button shows the state
  await expect(pageA.getByTestId("local-video-muted")).toBeVisible(); // icon on A's own picture
  await expect(pageB.getByTestId("remote-muted")).toBeVisible(); // B is told: "A is muted"
  await expect(pageB.getByTestId("remote-muted")).toHaveAttribute("title", `${nameA} is muted`);
  // ...and B really gets silence
  await expect.poll(() => remoteAudioLevel(pageB), { timeout: 10_000 }).toBeLessThan(SILENCE);

  // --- A unmutes: sound comes back ---
  await unmute.click();
  await expect(pageA.getByRole("button", { name: "Mute", exact: true })).toHaveAttribute("aria-pressed", "false");
  await expect(pageB.getByTestId("remote-muted")).toBeHidden();
  await expect.poll(() => remoteAudioLevel(pageB), { timeout: 10_000 }).toBeGreaterThan(SOUND);

  await endCall(pageA);
});

test("camera off really stops A's picture; B sees A's avatar", async ({ browser, request }) => {
  const { pageA, pageB } = await connectedCall(browser, request, "E2E Camera", "Video call");

  // B sees A's (fake) camera picture, not the avatar
  await expect.poll(() => remoteVideoBrightness(pageB), { timeout: 15_000 }).toBeGreaterThan(PICTURE);
  await expect(pageB.getByTestId("remote-video-avatar")).toBeHidden();

  // --- A turns the camera off ---
  await pageA.getByRole("button", { name: "Camera off" }).click();
  await expect(pageA.getByRole("button", { name: "Camera on" })).toHaveAttribute("aria-pressed", "true");
  await expect(pageA.getByTestId("local-video-avatar")).toBeVisible(); // A's own corner shows the avatar
  await expect(pageB.getByTestId("remote-video-avatar")).toBeVisible(); // B: A's avatar instead of black
  // ...and the picture B really receives is black
  await expect.poll(() => remoteVideoBrightness(pageB), { timeout: 10_000 }).toBeLessThan(BLACK);

  // --- Camera back on ---
  await pageA.getByRole("button", { name: "Camera on" }).click();
  await expect(pageA.getByRole("button", { name: "Camera off" })).toHaveAttribute("aria-pressed", "false");
  await expect(pageB.getByTestId("remote-video-avatar")).toBeHidden();
  await expect.poll(() => remoteVideoBrightness(pageB), { timeout: 10_000 }).toBeGreaterThan(PICTURE);

  await endCall(pageA);
});

test("audio-only call: no camera button, both avatars, sound and mute work", async ({ browser, request }) => {
  const { pageA, pageB, nameA, nameB } = await connectedCall(browser, request, "E2E AudioOnly", "Audio call");

  for (const [page, friend] of [
    [pageA, nameB],
    [pageB, nameA],
  ] as const) {
    await expect(page.getByRole("button", { name: /^Camera/ })).toHaveCount(0); // no camera button
    await expect(page.getByTestId("remote-video-avatar")).toContainText(friend); // friend's avatar + name
    await expect(page.getByTestId("local-video-avatar")).toContainText("You"); // my avatar
    await expect(page.getByTestId("remote-video")).toBeHidden(); // no picture
    await expect(page.getByTestId("local-video")).toBeHidden();
  }

  // Sound still flows, and mute still really silences it
  await expect.poll(() => remoteAudioLevel(pageB), { timeout: 15_000 }).toBeGreaterThan(SOUND);
  await pageA.getByRole("button", { name: "Mute", exact: true }).click();
  await expect(pageB.getByTestId("remote-video-muted")).toBeVisible(); // icon next to A's name
  await expect.poll(() => remoteAudioLevel(pageB), { timeout: 10_000 }).toBeLessThan(SILENCE);

  await endCall(pageA);
});
