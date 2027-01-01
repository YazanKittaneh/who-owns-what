/**
 * Opens the built app (client/build) in a real browser against invented API
 * responses. It guards the failures unit tests missed: a blank page after a
 * render crash, raw "{1, plural, ...}" templates in the text, outages shown as
 * "no results", and calls to third parties we do not intend to contact.
 *
 * Usage: yarn build && cd smoke && npm ci && npm run smoke
 */
import assert from "node:assert/strict";
import { createReadStream, existsSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { dirname, extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";
import { API, PIN } from "./fixtures.mjs";

const BUILD_DIR = join(dirname(fileURLToPath(import.meta.url)), "..", "build");
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css" };
const TIMEOUT_MS = 30000;
let pictures = 0;
// Map tiles and web fonts are part of the page; nothing else should be contacted.
const EXPECTED_HOSTS = /(^|\.)(tile\.openstreetmap\.org|fonts\.googleapis\.com|fonts\.gstatic\.com)$/;

assert(existsSync(join(BUILD_DIR, "index.html")), "client/build has no index.html: run yarn build");

const server = createServer((req, res) => {
  const path = normalize(decodeURIComponent(new URL(req.url, "http://x").pathname));
  const file = join(BUILD_DIR, path);
  const found = file.startsWith(BUILD_DIR) && existsSync(file) && statSync(file).isFile();
  const target = found ? file : join(BUILD_DIR, "index.html");
  res.setHeader("Content-Type", TYPES[extname(target)] || "application/octet-stream");
  createReadStream(target).pipe(res);
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const ORIGIN = `http://127.0.0.1:${server.address().port}`;

const browser = await chromium.launch();

/**
 * Load a page and return its text, its crashes, and any unexpected hosts.
 * `api` replaces responses by path: { status, json }, or a function returning one.
 * `saved` seeds session storage. `expected` text must appear before the page is judged.
 */
async function visit(path, expected, { api = {}, act, saved = {} } = {}) {
  const context = await browser.newContext({ locale: "en-US" });
  const page = await context.newPage();
  await page.addInitScript((entries) => {
    for (const [key, value] of Object.entries(entries))
      sessionStorage.setItem(key, JSON.stringify(value));
  }, saved);
  const crashes = [];
  const strangers = new Set();
  page.on("pageerror", (error) => crashes.push(String(error)));

  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.startsWith("/api/")) {
      const custom = api[url.pathname];
      const response = typeof custom === "function" ? await custom() : custom;
      return route.fulfill(response || { json: API[url.pathname] });
    }
    if (url.origin === ORIGIN) return route.continue();
    if (!EXPECTED_HOSTS.test(url.hostname)) strangers.add(url.hostname);
    return route.abort();
  });

  try {
    await page.goto(ORIGIN + path, { waitUntil: "networkidle" });
    const extra = act && (await act(page));
    await page.waitForLoadState("networkidle");
    const text = await textOnceItHas(page, expected);
    assert.deepEqual(crashes, [], "the page threw an error");
    assert(!/\{\d+\}|, plural,/.test(text), `raw message template in: ${text.slice(0, 400)}`);
    assert.deepEqual([...strangers], [], "the page contacted unexpected hosts");
    if (process.env.SCREENSHOTS) {
      const file = `${path.replace(/\W+/g, "-")}-${++pictures}.png`;
      await page.screenshot({ path: join(process.env.SCREENSHOTS, file), fullPage: true });
    }
    return { text, extra };
  } finally {
    await context.close();
  }
}

async function textOnceItHas(page, phrases) {
  const read = async () => (await page.locator("#root").innerText()).replace(/\s+/g, " ");
  const missing = (text) => phrases.filter((p) => !text.toLowerCase().includes(p.toLowerCase()));
  const deadline = Date.now() + TIMEOUT_MS;
  let text = await read();
  while (missing(text).length && Date.now() < deadline) {
    await page.waitForTimeout(100);
    text = await read();
  }
  assert.deepEqual(missing(text), [], `missing from: ${text.slice(0, 600) || "(blank page)"}`);
  return text;
}

const FAILURE = { status: 500, json: { error: "synthetic failure" } };
const property = `/en/pin/${PIN}`;
const box = (page) => page.locator("input").first();
const submit = (page) => page.getByRole("button", { name: "Search area" }).click();

/** Type an address and wait for the background search to answer. */
async function type(page, value) {
  await Promise.all([
    page.waitForResponse((r) => r.url().includes("/api/address/search"), { timeout: TIMEOUT_MS }),
    box(page).fill(value),
  ]);
}

/** Submit an address, replace it before its lookup answers, then let it answer. */
async function replaceWhileSubmitting(replace, expectedText) {
  let ownerSearches = 0;
  let release;
  const held = new Promise((resolve) => (release = resolve));
  let searches = 0;
  const { extra: finalText } = await visit("/en/find-owners", ["Find nearby owners"], {
    api: {
      // The autocomplete and the submit for the first text; later lookups find nothing.
      "/api/address/search": () =>
        ++searches <= 2 ? held.then(() => undefined) : { json: { result: [] } },
      "/api/owner/search-by-area": () => void ownerSearches++,
    },
    act: async (page) => {
      const searchSent = () =>
        page.waitForRequest((r) => r.url().includes("/api/address/search"), {
          timeout: TIMEOUT_MS,
        });
      await Promise.all([searchSent(), box(page).fill("100 sample")]);
      const [submitted] = await Promise.all([searchSent(), box(page).press("Enter")]);
      const over = { predicate: (r) => r === submitted, timeout: TIMEOUT_MS };
      const finished = Promise.race([
        page.waitForEvent("requestfinished", over),
        page.waitForEvent("requestfailed", over), // cancelled, as it should be
      ]);
      await replace(page);
      release();
      await finished;
      await page.waitForTimeout(500); // the page has the answer; let it react
      return box(page).inputValue();
    },
  });
  assert.equal(ownerSearches, 0, "the replaced address was submitted");
  assert.equal(finalText, expectedText, "the text was overwritten");
}

const checks = {
  "home page": () => visit("/en/", ["Browse Chicago parcels"]),
  "find owners page": () => visit("/en/find-owners", ["Find nearby owners"]),
  "saved lists page": () => visit("/en/saved-lists", ["No saved owners yet"]),
  "timeline page": () => visit(`${property}/timeline`, ["3 total records"]),
  "summary page": () => visit(`${property}/summary`, ["44 open violations"]),
  "property page": () =>
    visit(property, [
      "100 SAMPLE ST",
      "associated with 2 parcels",
      "Open violations 22",
      "Total violations 33",
      "311 service requests 44",
    ]),
  "property page in Spanish": () => visit(`/es/pin/${PIN}`, ["100 SAMPLE ST", "2 parcelas"]),
  "owner page": () => visit("/en/owner/name/SYNTHETIC%20HOLDINGS%20LLC", ["2 parcels"]),

  "portfolio table puts Chicago counts in the right columns": async () => {
    const { extra: cells } = await visit(`${property}/portfolio`, ["102 SAMPLE ST"], {
      act: async (page) => {
        const row = page.locator("tr", { hasText: "102 SAMPLE ST" });
        await row.waitFor(); // allInnerTexts() does not wait for the table to load
        return row.locator("td").allInnerTexts();
      },
    });
    const counts = cells.map((c) => c.trim()).filter((c) => ["22", "33", "44"].includes(c));
    assert.deepEqual(counts, ["44", "22", "33"], "expected 311, open, then total violations");
  },

  "owner page tells an outage apart from no results, and can retry": async () => {
    let calls = 0;
    const { text } = await visit("/en/owner/name/X", ["100 SAMPLE ST"], {
      api: { "/api/owner/current": () => (++calls === 1 ? FAILURE : undefined) },
      act: async (page) => {
        await textOnceItHas(page, ["We could not load this owner profile"]);
        await page.getByRole("button", { name: "Try again" }).click();
      },
    });
    assert(!text.includes("No current parcel records"));
  },
  "a failed autocomplete does not disturb the page": async () => {
    const { text } = await visit("/en/find-owners", ["Search an address to load nearby owners"], {
      api: { "/api/address/search": FAILURE },
      act: (page) => type(page, "100 sample"),
    });
    assert(!text.includes("We could not"), "an error appeared while the user was typing");
  },
  "owner search results in Spanish": () =>
    visit("/es/find-owners", ["SYNTHETIC HOLDINGS LLC", "2 parcelas", "102 SAMPLE ST"], {
      act: async (page) => {
        await type(page, "100 sample");
        await box(page).press("Enter");
      },
    }),
  "Enter searches what was typed, not the previous suggestions": async () => {
    let ownerSearches = 0;
    let searches = 0;
    await visit("/en/find-owners", ["No matching address found"], {
      api: {
        "/api/address/search": () => (++searches === 1 ? undefined : { json: { result: [] } }),
        "/api/owner/search-by-area": () => void ownerSearches++,
      },
      act: async (page) => {
        await type(page, "100 sample");
        await page.getByText("100 SAMPLE ST").first().waitFor();
        await box(page).fill("999 nowhere");
        await box(page).press("Enter");
      },
    });
    assert.equal(ownerSearches, 0, "the previous address was submitted");
  },
  "Tab then Enter cannot pick a suggestion for the previous text": async () => {
    let ownerSearches = 0;
    let searches = 0;
    let release;
    // Hold the new text's lookup, so the old suggestions are the only ones loaded.
    const held = new Promise((resolve) => (release = resolve));
    const nothing = { json: { result: [] } };
    await visit("/en/find-owners", ["No matching address found"], {
      api: {
        "/api/address/search": () => (++searches === 1 ? undefined : held.then(() => nothing)),
        "/api/owner/search-by-area": () => void ownerSearches++,
      },
      act: async (page) => {
        await type(page, "100 sample");
        await page.getByText("100 SAMPLE ST").first().waitFor();
        await box(page).fill("999 nowhere");
        await page.keyboard.press("Tab");
        await page.keyboard.press("Enter");
        release();
      },
    });
    assert.equal(ownerSearches, 0, "the previous address was submitted");
  },
  "a submit still loading is dropped when the text changes": () =>
    replaceWhileSubmitting((page) => box(page).fill("999 nowhere"), "999 nowhere"),
  "a submit still loading is dropped by Escape": () =>
    replaceWhileSubmitting((page) => box(page).press("Escape"), ""),
  "unusable saved results are looked up again": async () => {
    for (const results of [[], "not a list"]) {
      await visit("/en/find-owners", ["100 SAMPLE ST"], {
        saved: { "wow-address-search:100 sample": { expiresAt: Date.now() + 60000, results } },
        act: (page) => type(page, "100 sample"),
      });
    }
  },
  "an address search outage is not reported as no match": async () => {
    const { text } = await visit("/en/find-owners", ["We could not search for that address"], {
      api: { "/api/address/search": FAILURE },
      act: async (page) => {
        await type(page, "100 sample");
        await submit(page);
      },
    });
    assert(!text.includes("No matching address"));
  },
  "an unknown address is reported as no match": () =>
    visit("/en/find-owners", ["No matching address found"], {
      api: { "/api/address/search": { json: { result: [] } } },
      act: async (page) => {
        await type(page, "999 nowhere");
        await submit(page);
      },
    }),
  "a failed owner search can be retried with the same address": async () => {
    let calls = 0;
    await visit("/en/find-owners", ["No mapped parcel was available"], {
      api: {
        "/api/owner/search-by-area": () => (++calls === 1 ? FAILURE : { status: 404, json: {} }),
      },
      act: async (page) => {
        await type(page, "100 sample");
        await submit(page);
        await textOnceItHas(page, ["We could not load nearby owners"]);
        await submit(page);
      },
    });
    assert.equal(calls, 2, "the second submit did not search again");
  },
  "a slow earlier search cannot replace a newer result": async () => {
    let release;
    const held = new Promise((resolve) => (release = resolve));
    let searches = 0;
    const { text } = await visit("/en/find-owners", ["No matching address found"], {
      api: {
        "/api/address/search": () => (++searches === 1 ? undefined : { json: { result: [] } }),
        "/api/owner/search-by-area": () => held.then(() => FAILURE),
      },
      act: async (page) => {
        await type(page, "100 sample");
        await submit(page);
        await textOnceItHas(page, ["Loading nearby owners"]);
        await type(page, "999 nowhere");
        await submit(page);
        await textOnceItHas(page, ["No matching address found"]);
        await Promise.all([
          page.waitForResponse((r) => r.url().includes("search-by-area"), { timeout: TIMEOUT_MS }),
          release(),
        ]);
      },
    });
    assert(!text.includes("We could not load nearby owners"));
  },
};

// A few at a time: small CI machines cannot keep 20 pages responsive at once.
const waiting = Object.values(checks).map((check, i) => ({ check, i }));
const results = [];
const runWaiting = async () => {
  for (let next = waiting.shift(); next; next = waiting.shift())
    [results[next.i]] = await Promise.allSettled([next.check()]);
};
await Promise.all([runWaiting(), runWaiting(), runWaiting(), runWaiting()]);
results.forEach((result, i) => {
  const name = Object.keys(checks)[i];
  console.log(result.status === "fulfilled" ? `ok    ${name}` : `FAIL  ${name}`);
  if (result.status === "rejected") console.log(`      ${result.reason.message.slice(0, 700)}`);
});
await browser.close();
server.close();
process.exitCode = results.some((r) => r.status === "rejected") ? 1 : 0;
