import { expect, test } from "@playwright/test";
import { callFriend, expectVideoPlaying, twoFriends } from "./helpers";

// Real speech → Whisper → Ollama → summary on the Call history page.
// NOT part of the normal run: it needs Ollama + the Whisper model and takes
// minutes. Run it with:  npm run test:summary
// playwright.summary.config.ts runs this test once per spoken example, each in
// its own browser whose fake microphone plays that example's WAV file:
// 8 s of silence, the sentence ONCE, then silence (tests/fixtures/make-speech.ps1).
// So the recording is like a real call: each thing is said once.

// A check that the AI often fails for a KNOWN reason (backend/app/services/ai/README.md)
type KnownLimit = { pattern: RegExp; reason: string };

// Silence at the start of each WAV file (LEAD_SILENCE_SECONDS in make-speech.ps1).
// The fake mic starts when A calls, a few seconds BEFORE the recording starts;
// this silence makes sure the recording is already running when the sentence starts.
const LEAD_SILENCE_MS = 8_000;
const SPARE_MS = 3_000;

// How long A "talks": until the sentence is surely over, even if the recording
// started right when the fake mic did
function talkMs(sentenceMs: number) {
  return LEAD_SILENCE_MS + sentenceMs + SPARE_MS;
}

type Example = {
  sentence: string; // what the WAV file says (see tests/fixtures/make-speech.ps1)
  talkMs: number; // long enough to record the whole sentence once
  mustMention: RegExp[]; // the summary must match ALL of these (always checked)
  knownLimits?: KnownLimit[]; // also expected, but missing them = expected failure
};

const README = "see backend/app/services/ai/README.md";

// Words from the made-up example in the summary prompt (backend/app/services/ai/summarize.py).
// If one shows up in a summary, the model copied from the example instead of the call.
const PROMPT_EXAMPLE_WORDS = /penguin|zookeeper/i;

const EXAMPLES: Record<string, Example> = {
  meeting: {
    sentence: "Hi, let's meet on Friday at 3 pm to finish the project report.",
    talkMs: talkMs(5_600),
    mustMention: [/friday/i, /report|project/i],
  },
  notes: {
    sentence: "Can you send me the lecture notes by tonight? Also, the exam is on Monday at 10 am in room 204.",
    talkMs: talkMs(9_300),
    mustMention: [/monday/i],
    knownLimits: [
      { pattern: /notes/i, reason: "the small summary model sometimes drops a fact (the lecture notes)" },
      // \b = whole word, so "204" doesn't match "2040"
      { pattern: /\b204\b/, reason: "base Whisper often hears '204' as '200 and 4'" },
    ],
  },
  trip: {
    sentence: "We are going to Ooty this Saturday. Please bring warm clothes, and the bus leaves at 6 am from the college gate.",
    talkMs: talkMs(8_900),
    mustMention: [/saturday/i, /\b6\b|\bbus\b/i],
    knownLimits: [{ pattern: /ooty/i, reason: "Whisper mishears the rare name 'Ooty' (e.g. as 'Oate')" }],
  },
};

test("a spoken sentence ends up in the AI call summary", async ({ browser, request }, testInfo) => {
  const exampleName = testInfo.project.metadata.example as string;
  const example = EXAMPLES[exampleName];
  expect(example, `unknown example "${exampleName}" in playwright.summary.config.ts`).toBeDefined();

  const { pageA, pageB, nameB, emailB } = await twoFriends(browser, request, `E2E Speech ${exampleName}`);

  // --- A calls B, B accepts ---
  await callFriend(pageA, emailB, "Video call");
  await pageB.getByRole("dialog", { name: "Incoming call" }).getByRole("button", { name: "Accept" }).click();

  // Both browsers use the same fake mic, so both would say the sentence at once,
  // slightly out of step (hard for Whisper). B mutes right away: only A speaks.
  const muteB = pageB.getByRole("button", { name: "Mute", exact: true });
  await expect(muteB).toBeEnabled();
  await muteB.click();
  await expect(pageA.getByTestId("remote-muted")).toBeVisible();

  // --- A "talks" for a while (A, the caller, records the call) ---
  await expectVideoPlaying(pageA, "remote-video");
  await pageA.waitForTimeout(example.talkMs);

  // --- A ends the call; A's browser uploads the recording ---
  await pageA.getByRole("button", { name: "End call" }).click();
  await expect(pageA.getByText("Recording uploaded. The summary will appear in Call history.")).toBeVisible({
    timeout: 30_000,
  });

  // --- Wait for the summary on the Call history page ---
  await pageA.getByRole("link", { name: "Call history" }).click();
  await expect(pageA).toHaveURL(/\/calls$/);
  const row = pageA.locator('[data-testid^="call-"]', { hasText: nameB }).first();
  // The page checks again every 5 s while the summary is being made
  await expect(row).not.toContainText("Summary in progress…", { timeout: 240_000 });
  await expect(row).not.toContainText("Summary could not be created");

  const summaryBox = row.getByTestId("call-summary");
  const summary = (await summaryBox.innerText()).trim();
  // Show the summary in the test output and in the HTML report
  console.log(
    `\n----- AI summary: ${exampleName} -----\nSaid: "${example.sentence}"\n${summary}\n----------------------\n`,
  );
  await test.info().attach(`ai-summary-${exampleName}.txt`, { body: summary, contentType: "text/plain" });

  // Bullet points, shown as a list: one per important fact, 1 to 5
  const points = summaryBox.getByRole("listitem");
  expect(await points.count()).toBeGreaterThanOrEqual(1);
  expect(await points.count()).toBeLessThanOrEqual(5);

  // The important details of the sentence are kept
  for (const pattern of example.mustMention) {
    expect(summary, `the summary should match ${pattern}`).toMatch(pattern);
  }
  // ...it is NOT written as a dialogue with made-up speakers
  expect(summary).not.toMatch(/^\s*(?:[-*•]\s*)?(?:person|speaker)\s*\w*\s*:/im);
  // ...it has no filler about the transcript itself ("repeat" catches repeated,
  // repeating, repeats... in any form)
  expect(summary).not.toMatch(/repeat|no other details/i);
  // ...and nothing copied from the prompt's example
  expect(summary, "the summary copied words from the prompt's example").not.toMatch(PROMPT_EXAMPLE_WORDS);

  // --- Known limits: checked LAST, after every normal check above has passed ---
  // If this run hit a known limit, mark the test as an expected failure (with the
  // reason). Only then do the checks below run, so test.fail can never hide any
  // other problem. When the AI gets it right, the test simply passes.
  const missed = (example.knownLimits ?? []).filter((limit) => !limit.pattern.test(summary));
  test.fail(missed.length > 0, `Known limit: ${missed.map((limit) => limit.reason).join("; ")} (${README})`);
  for (const limit of missed) {
    expect(summary, `known limit: ${limit.reason}`).toMatch(limit.pattern);
  }
});
