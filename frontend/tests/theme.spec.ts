import { expect, Page, test } from "@playwright/test";

// Light / dark theme: follows the system on the first visit, the sun/moon
// button switches it, the choice is saved, and there is no flash on load.
// colorScheme makes the browser pretend the system setting is light or dark.

const LIGHT_BG = "rgb(255, 255, 255)";
const DARK_BG = "rgb(26, 29, 46)"; // #1a1d2e

function html(page: Page) {
  return page.locator("html");
}

function savedTheme(page: Page) {
  return page.evaluate(() => localStorage.getItem("theme"));
}

test.describe("system setting: light", () => {
  test.use({ colorScheme: "light" });

  test("first visit is light", async ({ page }) => {
    await page.goto("/login");

    await expect(html(page)).toHaveAttribute("data-theme", "light");
    await expect(page.locator("body")).toHaveCSS("background-color", LIGHT_BG);
    expect(await savedTheme(page)).toBeNull(); // nothing saved until the user chooses
  });

  test("the toggle switches the theme, saves it, and it survives a reload", async ({ page }) => {
    await page.goto("/login");

    // Light → dark
    await page.getByRole("button", { name: "Switch to dark theme" }).click();
    await expect(html(page)).toHaveAttribute("data-theme", "dark");
    await expect(page.locator("body")).toHaveCSS("background-color", DARK_BG);
    expect(await savedTheme(page)).toBe("dark");

    // Still dark after a reload, even though the system setting is light
    await page.reload();
    await expect(html(page)).toHaveAttribute("data-theme", "dark");
    await expect(page.locator("body")).toHaveCSS("background-color", DARK_BG);

    // Dark → light, and that is saved too
    await page.getByRole("button", { name: "Switch to light theme" }).click();
    await expect(html(page)).toHaveAttribute("data-theme", "light");
    await page.reload();
    await expect(html(page)).toHaveAttribute("data-theme", "light");
    expect(await savedTheme(page)).toBe("light");
  });

  test("no flash: the saved theme is set before the page starts drawing", async ({ page }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: "Switch to dark theme" }).click();
    await expect(html(page)).toHaveAttribute("data-theme", "dark");

    // Runs at the very start of every page load: notes the theme at the moment
    // <body> appears, i.e. before any content can be drawn.
    await page.addInitScript(() => {
      const w = window as unknown as { themeAtFirstBody?: string | null };
      new MutationObserver((_, observer) => {
        if (document.body) {
          w.themeAtFirstBody = document.documentElement.getAttribute("data-theme");
          observer.disconnect();
        }
      }).observe(document, { childList: true, subtree: true });
    });
    await page.reload();

    // The server sends data-theme="light"; the <head> script must already have
    // changed it to the saved "dark" before <body> existed.
    const themeAtFirstBody = await page.evaluate(
      () => (window as unknown as { themeAtFirstBody?: string | null }).themeAtFirstBody,
    );
    expect(themeAtFirstBody).toBe("dark");
  });
});

test.describe("system setting: dark", () => {
  test.use({ colorScheme: "dark" });

  test("first visit is dark", async ({ page }) => {
    await page.goto("/login");

    await expect(html(page)).toHaveAttribute("data-theme", "dark");
    await expect(page.locator("body")).toHaveCSS("background-color", DARK_BG);
  });

  test("a saved light choice wins over the dark system setting", async ({ page }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: "Switch to light theme" }).click();

    await page.reload();
    await expect(html(page)).toHaveAttribute("data-theme", "light");
    await expect(page.locator("body")).toHaveCSS("background-color", LIGHT_BG);
  });
});
