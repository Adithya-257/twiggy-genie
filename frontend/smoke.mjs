import { chromium } from "playwright";
import { spawn } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import assert from "node:assert/strict";
const dir = mkdtempSync(join(tmpdir(), "twiggy-"));
const url = "http://127.0.0.1:18647";
const server = spawn(
  process.env.PYTHON ||
    (process.platform === "win32"
      ? ".venv/Scripts/python.exe"
      : ".venv/bin/python"),
  ["-m", "uvicorn", "backend.main:app", "--port", "18647"],
  {
    cwd: "..",
    env: {
      ...process.env,
      TWIGGY_DB: join(dir, "test.sqlite3"),
      TWIGGY_MCP_URL: url + "/mcp",
      TWIGGY_PUBLIC_URL: url,
      TWIGGY_ORDER_STEP_SECONDS: "2",
    },
    stdio: ["ignore", "ignore", "inherit"],
  },
);
let browser;
try {
  for (let n = 0; n < 60; n++) {
    await new Promise((r) => setTimeout(r, 250));
    if (server.exitCode !== null) throw Error("Test server failed");
    if (await fetch(url + "/health").catch(() => false)) break;
  }
  browser = await chromium.launch({
    channel: "chrome",
    args: [
      "--use-fake-device-for-media-stream",
      "--use-fake-ui-for-media-stream",
    ],
  });
  const page = await browser.newPage({
    viewport: { width: 1360, height: 950 },
  });
  page.setDefaultTimeout(5000);
  page.on("pageerror", console.error);
  // Simulate microphone permissions and voice playback. All order operations still use FastAPI.
  await page.addInitScript(() => {
    const getMedia = navigator.mediaDevices.getUserMedia.bind(
      navigator.mediaDevices,
    );
    navigator.mediaDevices.getUserMedia = (opts) =>
      window.denied
        ? Promise.reject(new DOMException("Denied", "NotAllowedError"))
        : getMedia(opts);
    window.speechSynthesis.speak = (message) => {
      window.spoken = message.text;
      message.onend();
    };
  });
  await page.goto(url);
  await page.addScriptTag({ path: "node_modules/axe-core/axe.min.js" });
  const audit = async (name) => {
    await page.evaluate(() =>
      Promise.all(
        document
          .getAnimations()
          .filter((a) => a.effect.getTiming().iterations !== Infinity)
          .map((a) => a.finished.catch(() => {})),
      ),
    );
    const issues = await page.evaluate(async () =>
      (
        await window.axe.run({
          runOnly: {
            type: "tag",
            values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"],
          },
        })
      ).violations.map((v) => [
        v.id,
        v.nodes.length,
        v.nodes[0].target,
        v.nodes[0].failureSummary,
      ]),
    );
    console.log(name, JSON.stringify(issues));
    assert.deepEqual(issues, [], name + " accessibility");
  };
  const button = (name) => page.getByRole("button", { name, exact: true });
  const click = (name) => button(name).click();
  await page.locator("article").first().waitFor();
  for (const width of [1360, 320, 390]) {
    await page.setViewportSize({ width, height: 920 });
    await page.evaluate(() => document.fonts.ready);
    if (process.env.SNAP)
      await page.screenshot({ path: "test" + width + ".jpg" });
    assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  }
  await audit("Home");
  await click("Restaurants");
  await page.locator(".venue-photo").first().waitFor();
  const tiles = await page
    .locator(".venue-photo")
    .evaluateAll((nodes) => nodes.map((n) => n.dataset.photo));
  assert.equal(new Set(tiles).size, tiles.length);
  if (process.env.SNAP) {
    await page.setViewportSize({ width: 1360, height: 920 });
    await page.locator("#explore").scrollIntoViewIfNeeded();
    await page.evaluate(() =>
      document.querySelector("#explore").scrollIntoView(),
    );
    await page.waitForTimeout(400);
    await page.screenshot({ path: "restaurants.jpg" });
    await page.setViewportSize({ width: 390, height: 920 });
  }
  await click("South Indian");
  const venue = page.getByRole("button", { name: /View menu for/ }).first();
  await venue.waitFor();
  await audit("Restaurants");
  await venue.focus();
  const tile = await venue.locator(".venue-photo").getAttribute("data-photo");
  await page.keyboard.press("Enter");
  await page.locator("dialog .line").first().waitFor();
  assert.equal(
    await page.locator("dialog .venue-photo").getAttribute("data-photo"),
    tile,
  );
  await audit("Menu");
  await page.keyboard.press("Escape");
  await click("All cuisines");
  await click("Dishes");
  const bar = page.locator(".cart-bar");
  await page.locator(".meal-tag").first().waitFor();
  const step = page.locator("article .step").first();
  assert.equal(await bar.count(), 0);
  await step.locator("button").click();
  await bar.getByText(/1 item · ₹/).waitFor();
  const price = Number((await bar.innerText()).split("₹")[1].split(/\s/)[0]);
  const originalViewport = page.viewportSize();
  for (const width of [390, 1360]) {
    await page.setViewportSize({ width, height: 840 });
    const box = await bar.boundingBox();
    const genie = await page.locator(".floating").boundingBox();
    assert(
      box.x >= 0 && box.x + box.width < genie.x,
      JSON.stringify({ width, box, genie }),
    );
  }
  await step.locator("button").first().click();
  await bar.waitFor({ state: "detached" });
  await page.setViewportSize({ width: 390, height: 840 });
  await step.locator("button").click();
  await bar.click();
  await page.getByRole("dialog", { name: "Cart" }).waitFor();
  await audit("Cart");
  await page.getByRole("button", { name: /^Remove .* from cart$/ }).click();
  await page.getByText(/Your cart is empty/).waitFor();
  await click("Close");
  await step.locator("button").click();
  await bar.click();
  page.once("dialog", (dialog) => dialog.dismiss());
  await click("Clear cart");
  await click("Review order");
  await click("Back to cart");
  page.once("dialog", (dialog) => dialog.accept());
  await click("Clear cart");
  await page.getByText(/Your cart is empty/).waitFor();
  await bar.waitFor({ state: "detached" });
  await click("Close");
  await step.locator("button").click();
  await bar.click();
  assert(price > 0);
  await click("Review order");
  await page.getByRole("dialog", { name: "Checkout" }).waitFor();
  await audit("Checkout");
  await page.getByText("Place simulated order").click();
  await page.getByText(/PLACED|ACCEPTED/).waitFor();
  await audit("Orders");
  await click("Close");
  await page.getByRole("searchbox").fill("chaat");
  await page
    .getByText(/Pani Puri/)
    .first()
    .waitFor();
  await click("Account");
  await click("Preferences & delivery");
  await click("Save preferences");
  await page.locator("dialog").waitFor({ state: "hidden" });
  await page
    .getByLabel("Ask Genie", { exact: true })
    .first()
    .fill("something nice");
  await click("Send");
  await page.locator(".bubble").nth(2).waitFor();
  await page.locator(".trace summary").click();
  await page.getByText(/view_cart/).waitFor();
  await page.getByText(/Order #.*DELIVERED/).waitFor({ timeout: 14000 });
  const modal = page.getByRole("dialog");
  await modal.getByLabel("Speech language").selectOption("hi-IN");
  let uploaded = 0,
    transcript;
  await page.route("**/api/voice/transcribe?language=hi", (route) => {
    uploaded += route.request().postDataBuffer().length;
    return route.fulfill({ json: { text: transcript } });
  });
  const mic = modal.getByRole("button", { name: "Voice input" });
  const capture = async (text) => {
    transcript = text;
    await mic.click();
    const finish = modal.getByRole("button", { name: "Stop & transcribe" });
    await finish.waitFor();
    await page.waitForTimeout(500);
    await finish.click();
    await modal.getByText(/Check the transcript/).waitFor();
  };
  await mic.click();
  await modal.getByText("Discard recording").click();
  await capture("एक मसाला डोसा 300 के अंदर ऑर्डर करो");
  assert(uploaded > 0);
  assert.equal(
    await modal.getByRole("textbox").inputValue(),
    "एक मसाला डोसा 300 के अंदर ऑर्डर करो",
  );
  assert.equal(await modal.getByText("Confirm simulated order").count(), 0);
  await modal.getByRole("button", { name: "Send" }).click();
  await modal.getByText("Confirm simulated order").waitFor();
  await page.waitForFunction(() => window.spoken?.includes("haan"));
  await capture("हाँ");
  await page.waitForFunction(
    () => document.querySelector("dialog input").value === "हाँ",
  );
  assert.equal(await modal.getByText("Confirm simulated order").count(), 1);
  await modal.getByRole("button", { name: "Send" }).click();
  await page.waitForFunction(() =>
    window.spoken?.includes("Simulated order place ho gaya"),
  );
  await page.evaluate(() => {
    window.denied = true;
  });
  await mic.click();
  await modal.getByText(/Check microphone permissions/).waitFor();
  assert(await modal.getByRole("textbox").isEditable());
  await page.evaluate(() => (window.denied = false));
  transcript = "Mujhe veg chaat dikhao";
  await page.evaluate(() => {
    // Feed two bursts with a short mid-request pause, then silence.
    navigator.mediaDevices.getUserMedia = async () => {
      const ctx = new AudioContext();
      await ctx.resume();
      const dest = ctx.createMediaStreamDestination();
      for (const offset of [0.3, 1.2]) {
        const tone = ctx.createOscillator();
        tone.connect(dest);
        tone.start(ctx.currentTime + offset);
        tone.stop(ctx.currentTime + offset + 0.35);
      }
      setTimeout(() => ctx.close(), 4800);
      return dest.stream;
    };
  });
  const started = Date.now();
  await mic.click();
  await modal.getByText(/Check the transcript/).waitFor();
  assert(Date.now() - started >= 2700);
  assert.equal(
    await modal.getByRole("textbox").inputValue(),
    "Mujhe veg chaat dikhao",
  );
  await modal.getByRole("button", { name: "Send" }).click();
  await modal.locator(".pick").first().waitFor({ timeout: 5000 });
  assert(
    await modal
      .locator(".pick")
      .evaluateAll((cards) =>
        cards.every(
          (c) => c.scrollWidth <= c.clientWidth && c.textContent.includes("₹"),
        ),
      ),
  );
  for (const width of [390, 1360]) {
    await page.setViewportSize({ width, height: 760 });
    assert(
      await modal.evaluate((dialog) => {
        const log = dialog.querySelector(".conversation");
        const controls = dialog.querySelector(".chat-controls");
        const bottom = controls.getBoundingClientRect().top;
        log.scrollTop = 0;
        log.scrollTop = log.scrollHeight;
        return (
          log.scrollTop > 0 &&
          dialog.scrollHeight === dialog.clientHeight &&
          log.lastElementChild.getBoundingClientRect().bottom <= bottom &&
          controls.getBoundingClientRect().top === bottom &&
          dialog.querySelector("h2").getBoundingClientRect().top >= 0
        );
      }),
    );
  }
  await page.setViewportSize(originalViewport);
  const lastDish = await modal.locator(".pick strong").last().innerText();
  const lastVenue = await modal.locator(".pick span").last().innerText();
  await modal.getByRole("textbox").fill("select the last one and order it");
  await modal.getByRole("button", { name: "Send", exact: true }).click();
  await modal.getByText("Confirm simulated order").waitFor();
  const previewText = await modal.locator(".bubble").last().innerText();
  assert(
    previewText.includes(lastDish.replace(/^\d+\. /, "")) &&
      previewText.includes(lastVenue),
  );
  console.log("Passed numbered menu selection and preview without checkout");
  await click("Close");
  const credentials = async (password) => {
    await modal.getByLabel("Email").fill("shopper@example.test");
    await modal.getByLabel("Password").fill(password);
  };
  const submitAuth = async (name) => {
    await Promise.all([
      page.waitForEvent("load"),
      modal.getByRole("button", { name, exact: true }).click(),
    ]);
    await page.locator("article").first().waitFor();
  };
  await click("Account");
  await click("Sign in");
  await modal.getByText("New here? Create an account").click();
  await credentials("local-check-45");
  await submitAuth("Create account");
  await click("Account");
  await click("Preferences & delivery");
  await modal.getByLabel("Delivery address").fill("Sample address");
  await modal.getByLabel("Budget (₹)").fill("650");
  await click("Save preferences");
  await modal.waitFor({ state: "hidden" });
  await click("Account");
  await submitAuth("Sign out");
  await page.setViewportSize({ width: 1360, height: 920 });
  await click("Sign in");
  await credentials("invalid-password");
  await modal.getByRole("button", { name: "Sign in", exact: true }).click();
  await modal.getByRole("alert").waitFor();
  await credentials("local-check-45");
  await submitAuth("Sign in");
  await click("Account");
  await click("Preferences & delivery");
  assert.equal(await modal.getByLabel("Budget (₹)").inputValue(), "650");
  assert.equal(
    await modal.getByLabel("Delivery address").inputValue(),
    "Sample address",
  );
  console.log(
    "Passed registration, saved preferences, sign-out, invalid password, sign-in and profile restoration",
  );
  console.log(
    "Passed simulated Hindi recognition, manual consent, speech playback request and permission denial",
  );
  console.log(
    "Passed desktop, mobile, checkout, orders, search, preferences and chat",
  );
} finally {
  await browser?.close();
  server.kill();
}
