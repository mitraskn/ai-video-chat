import { expect, test } from "@playwright/test";
import { callFriend, expectVideoPlaying, liveTrackCount, twoFriends } from "./helpers";

// Calls between two friends, each in their own browser context (own cookies,
// like two separate browser windows). Chromium's fake camera/mic flags are set
// in playwright.config.ts, so no real devices are needed.

test("A calls B, B accepts, both see the call, A hangs up", async ({ browser, request }) => {
  const { pageA, pageB, nameA, nameB, emailB } = await twoFriends(browser, request, "E2E Caller");

  // --- A starts a video call ---
  await callFriend(pageA, emailB, "Video call");
  await expect(pageA).toHaveURL(/\/call$/);
  await expect(pageA.getByTestId("call-peer-name")).toHaveText(nameB);
  await expect(pageA.getByTestId("call-status")).toHaveText("Calling…");

  // --- B gets the popup (on the friends page) and accepts ---
  const popup = pageB.getByRole("dialog", { name: "Incoming call" });
  await expect(popup).toContainText(`${nameA} is calling…`);
  await expect(popup).toContainText("Video call");
  await popup.getByRole("button", { name: "Accept" }).click();

  // --- Both are on the call screen and see each other's video ---
  await expect(pageB).toHaveURL(/\/call$/);
  await expect(pageA.getByTestId("call-peer-name")).toHaveText(nameB);
  await expect(pageB.getByTestId("call-peer-name")).toHaveText(nameA);
  await expect(pageA.getByTestId("call-timer")).toBeVisible(); // connected: the timer runs
  await expect(pageB.getByTestId("call-timer")).toBeVisible();
  await expectVideoPlaying(pageA, "remote-video"); // proves WebRTC really connected
  await expectVideoPlaying(pageB, "remote-video");
  await expectVideoPlaying(pageA, "local-video");

  // Mute and camera buttons toggle
  await pageA.getByRole("button", { name: "Mute" }).click();
  await expect(pageA.getByRole("button", { name: "Unmute" })).toBeVisible();
  await pageA.getByRole("button", { name: "Camera off" }).click();
  await expect(pageA.getByRole("button", { name: "Camera on" })).toBeVisible();

  // --- A hangs up: both see "Call ended" and the camera/mic are stopped ---
  await pageA.getByRole("button", { name: "End call" }).click();
  await expect(pageA.getByTestId("call-message")).toHaveText("Call ended");
  await expect(pageB.getByTestId("call-message")).toHaveText("Call ended");
  expect(await liveTrackCount(pageA)).toBe(0);
  expect(await liveTrackCount(pageB)).toBe(0);

  // Back to friends works
  await pageA.getByRole("button", { name: "Back to friends" }).click();
  await expect(pageA).toHaveURL(/\/friends$/);
});

test("B rejects: A sees '<name> declined the call'", async ({ browser, request }) => {
  const { pageA, pageB, nameA, nameB, emailB } = await twoFriends(browser, request, "E2E Rejecter");

  await callFriend(pageA, emailB, "Audio call");
  const popup = pageB.getByRole("dialog", { name: "Incoming call" });
  await expect(popup).toContainText(`${nameA} is calling…`);
  await expect(popup).toContainText("Audio call");
  await popup.getByRole("button", { name: "Reject" }).click();

  await expect(pageA.getByTestId("call-message")).toHaveText(`${nameB} declined the call`);
  await expect(popup).toBeHidden();
  await expect(pageB).toHaveURL(/\/friends$/); // B stays where they were
  expect(await liveTrackCount(pageA)).toBe(0); // A's mic was stopped
});

test("friend offline: A sees '<name> is offline'", async ({ browser, request }) => {
  const { pageA, pageB, nameB, emailB } = await twoFriends(browser, request, "E2E Offline");

  await pageB.context().close(); // B closes their browser → goes offline
  await callFriend(pageA, emailB, "Video call");

  await expect(pageA.getByTestId("call-message")).toHaveText(`${nameB} is offline`);
});

// Uses the REAL Whisper + Ollama on the running backend (the fake mic only beeps,
// so the summary is usually "No speech was detected in this call.").
test("a recorded call is uploaded and appears in the call history with a summary", async ({ browser, request }) => {
  test.setTimeout(240_000); // Whisper + Ollama on a CPU can take a while

  const { pageA, pageB, nameA, nameB, emailB } = await twoFriends(browser, request, "E2E Summary");

  await callFriend(pageA, emailB, "Video call");
  const popup = pageB.getByRole("dialog", { name: "Incoming call" });
  await expect(popup.getByTestId("recording-notice")).toHaveText("This call is recorded for an AI summary");
  await popup.getByRole("button", { name: "Accept" }).click();

  // Both people are told about the recording during the call
  await expectVideoPlaying(pageA, "remote-video");
  await expect(pageA.getByTestId("recording-notice")).toBeVisible();
  await expect(pageB.getByTestId("recording-notice")).toBeVisible();
  await pageA.waitForTimeout(3000); // "talk" for a few seconds so there is audio

  // --- A hangs up: the caller's browser uploads the recording ---
  await pageA.getByRole("button", { name: "End call" }).click();
  await expect(pageA.getByText("Recording uploaded. The summary will appear in Call history.")).toBeVisible({
    timeout: 15_000,
  });

  // --- The call is in A's history, and the summary appears when ready ---
  await pageA.getByRole("link", { name: "Call history" }).click();
  await expect(pageA).toHaveURL(/\/calls$/);
  const rowA = pageA.locator('[data-testid^="call-"]', { hasText: nameB }).first();
  await expect(rowA).toContainText("Video call · Outgoing");
  await expect(rowA).toContainText("Completed"); // status badge
  // The page checks again every 5 s while the summary is being made
  await expect(rowA).not.toContainText("Summary in progress…", { timeout: 180_000 });
  await expect(rowA).not.toContainText("Summary could not be created");
  await expect(rowA.getByTestId("call-summary")).not.toBeEmpty();
  // Remember the summary now: A leaves this page next
  const summaryA = await rowA.getByTestId("call-summary").innerText();

  // --- The call also appears under "Recent calls" on A's home page ---
  await pageA.goto("/");
  await expect(pageA.getByRole("region", { name: "Recent calls" })).toContainText(nameB);

  // --- B sees the same call as incoming, with the same summary ---
  await pageB.goto("/calls");
  const rowB = pageB.locator('[data-testid^="call-"]', { hasText: nameA }).first();
  await expect(rowB).toContainText("Video call · Incoming");
  await expect(rowB).toContainText("Completed");
  await expect(rowB.getByTestId("call-summary")).toHaveText(summaryA);
});
