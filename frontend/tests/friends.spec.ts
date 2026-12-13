import { Browser, expect, Page, test } from "@playwright/test";
import { createVerifiedUser, nameCard, searchByEmail } from "./helpers";

// Each user gets their own browser context = their own cookies, like two
// separate browsers. Both users are signed up and verified through Mailpit.
async function newUserPage(browser: Browser): Promise<Page> {
  const context = await browser.newContext();
  return context.newPage();
}

// A section of the friends page, found by its heading ("Find people", ...)
function section(page: Page, name: string) {
  return page.getByRole("region", { name });
}

// A FRIEND's card (friends see each other's email: data-testid="person-<email>")
function friendCard(page: Page, email: string) {
  return section(page, "My friends").getByTestId(`person-${email}`);
}

// Search in "Find people" by full email; waits for the real result (see searchByEmail)
async function search(page: Page, email: string, expectedName: string) {
  await searchByEmail(page, email);
  await expect(nameCard(page, "Find people", expectedName)).toBeVisible();
}

test("A sends a friend request, B accepts, both see each other", async ({ browser, request }) => {
  const pageA = await newUserPage(browser);
  const pageB = await newUserPage(browser);
  const nameA = "E2E Friend A";
  const nameB = "E2E Friend B";
  const emailA = await createVerifiedUser(pageA, request, nameA);
  const emailB = await createVerifiedUser(pageB, request, nameB);

  // --- A goes from profile to friends, finds B by full email and sends a request ---
  await pageA.getByRole("link", { name: "Friends" }).click();
  await expect(pageA).toHaveURL(/\/friends$/);
  await search(pageA, emailB, nameB);
  await nameCard(pageA, "Find people", nameB).getByRole("button", { name: "Add friend" }).click();
  await expect(nameCard(pageA, "Find people", nameB)).toContainText("Request sent");
  // ...and B appears under "Requests sent" as Pending
  await expect(nameCard(pageA, "Requests sent", nameB)).toContainText("Pending");

  // --- B sees the request and accepts it ---
  await pageB.goto("/friends");
  await nameCard(pageB, "Requests received", nameA).getByRole("button", { name: "Accept" }).click();

  await expect(friendCard(pageB, emailA)).toBeVisible(); // friends see the email
  await expect(section(pageB, "Requests received")).toContainText("No pending requests");

  // --- A reloads and sees B as a friend ---
  await pageA.reload();
  await expect(friendCard(pageA, emailB)).toBeVisible();
  await expect(section(pageA, "Requests sent")).toContainText("No requests sent");
  await search(pageA, emailB, nameB);
  await expect(nameCard(pageA, "Find people", nameB)).toContainText("Added as friends");
});

test("B rejects, then A can send again", async ({ browser, request }) => {
  const pageA = await newUserPage(browser);
  const pageB = await newUserPage(browser);
  const nameA = "E2E Reject A";
  const nameB = "E2E Reject B";
  await createVerifiedUser(pageA, request, nameA);
  const emailB = await createVerifiedUser(pageB, request, nameB);

  await pageA.goto("/friends");
  await search(pageA, emailB, nameB);
  await nameCard(pageA, "Find people", nameB).getByRole("button", { name: "Add friend" }).click();
  await expect(nameCard(pageA, "Find people", nameB)).toContainText("Request sent");

  // B rejects
  await pageB.goto("/friends");
  await nameCard(pageB, "Requests received", nameA).getByRole("button", { name: "Reject" }).click();
  await expect(section(pageB, "Requests received")).toContainText("No pending requests");
  await expect(section(pageB, "My friends")).toContainText("No friends yet");

  // A sees "Add friend" again and can send a new request
  await pageA.reload();
  await search(pageA, emailB, nameB);
  const addButton = nameCard(pageA, "Find people", nameB).getByRole("button", { name: "Add friend" });
  await expect(addButton).toBeVisible();
  await addButton.click();
  await expect(nameCard(pageA, "Find people", nameB)).toContainText("Request sent");
});

test("Find people never shows emails; only a full email finds someone", async ({ browser, request }) => {
  const pageA = await newUserPage(browser);
  const pageB = await newUserPage(browser);
  const nameB = "E2E Private B";
  await createVerifiedUser(pageA, request, "E2E Private A");
  const emailB = await createVerifiedUser(pageB, request, nameB);
  await pageA.goto("/friends");
  const findPeople = section(pageA, "Find people");

  // The full email finds B, but B's card shows the name only
  await search(pageA, emailB, nameB);
  await expect(nameCard(pageA, "Find people", nameB)).not.toContainText("@");

  // Part of an email finds nobody (so emails can't be collected by searching)
  await pageA.getByLabel("Search by name or email").fill(emailB.slice(0, emailB.indexOf("@") + 4));
  await pageA.getByRole("button", { name: "Search" }).click();
  await expect(findPeople).toContainText("No people found");

  // Browsing everyone (empty search) shows names, never an email
  await pageA.getByLabel("Search by name or email").fill("");
  await pageA.getByRole("button", { name: "Search" }).click();
  await expect(findPeople.getByTestId("person").first()).toBeVisible();
  await expect(findPeople.getByRole("list")).not.toContainText("@");
});

test("friends page sends logged-out users to login", async ({ page }) => {
  await page.goto("/friends");

  await expect(page).toHaveURL(/\/login$/);
});
