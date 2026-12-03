import { expect, test } from "@playwright/test";

test.describe("UI foundation", () => {
  test("home page leads with search and donate, rent, sell, buy", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Donate, rent, sell & buy with neighbors");
    for (const name of ["Donate", "Rent", "Sell", "Buy"]) {
      await expect(page.getByRole("link", { name, exact: true })).toBeVisible();
    }
    await expect(page.getByRole("link", { name: "Donate", exact: true })).toHaveAttribute("href", "/sell?type=free");
    await expect(page.getByRole("link", { name: "Rent", exact: true })).toHaveAttribute(
      "href",
      "/listings?listing_type=rent",
    );
    const search = page.locator("header").getByRole("searchbox", { name: "Search AskMitra" }).locator("visible=true");
    await search.fill("crib");
    await search.press("Enter");
    await expect(page).toHaveURL(/\/listings\?q=crib$/);
  });

  test("messages, notifications and team invitations require sign-in", async ({ page }) => {
    for (const path of ["/messages", "/notifications", "/vendor/team/join?token=abc"]) {
      await page.goto(path);
      await expect(page).toHaveURL(/\/login\?next=/);
    }
    // Signed out: no message or notification icons in the header.
    await page.goto("/");
    await expect(page.locator("header").getByRole("link", { name: /^Messages/ })).toHaveCount(0);
  });

  test("main menu has no Ask or Events", async ({ page }) => {
    await page.goto("/");
    const menu = page.getByRole("navigation", { name: "Main" });
    await expect(menu.getByRole("link")).toHaveText(["Classifieds", "Marketplace", "Directory"]);
  });

  test("header links to the marketplace on every screen size", async ({ page }) => {
    await page.goto("/");
    const link = page.locator("header").getByRole("link", { name: "Marketplace", exact: true });
    await expect(link).toBeVisible();
    await link.click();
    await expect(page).toHaveURL(/\/marketplace$/);
  });

  test("get-the-app page explains how to install on iPhone and Android", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("link", { name: /Get the app/ }).click();
    await expect(page).toHaveURL(/\/app$/);
    await expect(page.getByRole("heading", { level: 1, name: "Get the AskMitra app" })).toBeVisible();
    await expect(page.getByRole("heading", { level: 2, name: /iPhone/ })).toBeVisible();
    const manifest = await page.request.get("/manifest.webmanifest");
    expect((await manifest.json()).display).toBe("standalone");
    expect((await page.request.get("/offline.html")).ok()).toBe(true);
  });

  test("language toggle switches UI to Telugu and persists", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "తెలుగు" }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("పొరుగువారితో విరాళం, అద్దె, అమ్మకం & కొనుగోలు");
    await expect(page.locator("html")).toHaveAttribute("lang", "te");

    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("lang", "te");

    await page.getByRole("button", { name: "EN" }).click();
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
  });

  test("Telugu is chosen from Accept-Language on first visit", async ({ browser }) => {
    const ctx = await browser.newContext({ locale: "te-IN" });
    const page = await ctx.newPage();
    await page.goto("/");
    await expect(page.locator("html")).toHaveAttribute("lang", "te");
    await ctx.close();
  });

  test("classifieds page has search and listing-type filters", async ({ page }) => {
    await page.goto("/listings?listing_type=free");
    await expect(page.getByRole("heading", { level: 1, name: "Classifieds" })).toBeVisible();
    // The page's own search box (the header has a site-wide one too).
    await expect(page.getByRole("main").getByPlaceholder("Search classifieds")).toBeVisible();
    await expect(page.getByRole("link", { name: "Free", exact: true })).toHaveAttribute("aria-current", "page");
  });

  test("account page requires sign-in", async ({ page }) => {
    await page.goto("/account");
    await expect(page).toHaveURL(/\/login/);
    await expect(page.getByRole("heading", { name: "Welcome to AskMitra" })).toBeVisible();
  });

  test("sell page requires sign-in", async ({ page }) => {
    await page.goto("/sell");
    await expect(page).toHaveURL(/\/login\?next=%2Fsell|\/login\?next=\/sell/);
  });

  test("editing a listing requires sign-in", async ({ page }) => {
    await page.goto("/listings/00000000-0000-4000-8000-000000000000/edit");
    await expect(page).toHaveURL(/\/login/);
  });

  test("malformed listing ids are a 404", async ({ page }) => {
    const res = await page.goto("/listings/not-a-listing");
    expect(res?.status()).toBe(404);
  });

  test("unknown routes show a friendly 404", async ({ page }) => {
    const res = await page.goto("/does-not-exist");
    expect(res?.status()).toBe(404);
    await expect(page.getByText("Page not found")).toBeVisible();
  });
});

test.describe("Vendor marketplace", () => {
  test("marketplace page renders search and the sell call to action", async ({ page }) => {
    await page.goto("/marketplace");
    await expect(page.getByRole("heading", { level: 1, name: "Marketplace" })).toBeVisible();
    await expect(page.getByPlaceholder("Search products and shops")).toBeVisible();
    await expect(page.getByRole("link", { name: /Open your shop/ }).first()).toHaveAttribute("href", "/vendor");
  });

  test("vendor dashboard requires sign-in", async ({ page }) => {
    await page.goto("/vendor");
    await expect(page).toHaveURL(/\/login\?next=%2Fvendor|\/login\?next=\/vendor/);
  });

  test("social inbox requires sign-in", async ({ page }) => {
    await page.goto("/vendor/social");
    await expect(page).toHaveURL(/\/login\?next=%2Fvendor%2Fsocial|\/login\?next=\/vendor\/social/);
  });

  test("plan and billing page requires sign-in", async ({ page }) => {
    await page.goto("/vendor/plan");
    await expect(page).toHaveURL(/\/login\?next=%2Fvendor%2Fplan|\/login\?next=\/vendor\/plan/);
  });

  test("malformed shop addresses are a 404", async ({ page }) => {
    const res = await page.goto("/marketplace/Not_A_Shop!");
    expect(res?.status()).toBe(404);
  });

  test("old /shop links redirect to the marketplace", async ({ page }) => {
    await page.goto("/shop?q=saree");
    await expect(page).toHaveURL(/\/marketplace\?q=saree$/);
    const res = await page.goto("/shop/some-shop/123", { waitUntil: "commit" });
    expect(res?.url()).toMatch(/\/marketplace\/some-shop\/123$/);
  });

  test("map page shows shops and classifieds near the visitor", async ({ page }) => {
    await page.goto("/map?lat=17.385&lng=78.4867&z=11");
    await expect(page.getByRole("heading", { level: 1, name: "Near you on the map" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Shops" })).toBeVisible();
    await expect(page.getByRole("button", { name: "📍 Near me" })).toBeVisible();
    await expect(page.getByRole("combobox", { name: "Go to a town or area" })).toBeVisible();
    await expect(page.getByRole("heading", { level: 2, name: /In this area/ })).toBeVisible();
  });
});
