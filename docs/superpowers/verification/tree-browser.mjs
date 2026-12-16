/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/* oxlint-disable no-await-in-loop -- measurements must be sequential on the same page */
// Pass a signed-in Playwright page for the disposable Vietnamese QA fixture.
// This changes display preferences. Do not point it at a shared workspace.
import assert from "node:assert/strict";
export async function measureTree(page, url) {
  assert.ok(["127.0.0.1", "localhost"].includes(new URL(url).hostname));
  const tree = page.getByTestId("work-tree");
  const btn = (name) => page.getByRole("button", { name, exact: true });
  const wait = (ms) => page.waitForTimeout(ms);
  await page.goto(url);
  await btn("Dạng cây").waitFor({ timeout: 18000 });
  const counts = {};
  const track = (r) => {
    if (r.url().includes("issues/tree/")) {
      let key = r.url().split("tree/")[1].split("?")[0] || "nodes";
      counts[key] = (counts[key] || 0) + 1;
    }
  };
  page.on("response", track);
  const mem = async () => Math.round((await page.evaluate(() => performance.memory.usedJSHeapSize)) / 1048576);
  const heap = await mem();
  async function measure(action, target) {
    return page.evaluate(
      async ([label, selector]) => {
        const button = Array.from(document.querySelectorAll("button")).find((x) => x.innerText.trim() === label);
        if (!button) throw Error("no " + label);
        const start = performance.now();
        button.click();
        while (!document.querySelector(selector)) {
          if (performance.now() - start > 8000) throw Error(selector + " timeout");
          await new Promise(requestAnimationFrame);
        }
        await new Promise(requestAnimationFrame);
        return Math.round(performance.now() - start);
      },
      [action, target]
    );
  }
  let first = [],
    toggles = [];
  for (let i = 0; i < 31; i++) {
    if (i > 0) {
      await btn("Bảng phẳng").click();
      await btn("Dạng cây").waitFor();
      await wait(120);
    }
    const speed = await measure("Dạng cây", "[data-testid=work-tree] tr[data-id]");
    if (i > 0) first.push(speed);
    if (i % 10 === 0) console.log(i, speed);
  }
  await btn("Mở tất cả").click();
  await tree.getByText("Cấp 100 / 100").waitFor();
  const parent = tree.locator('tr[data-id] [aria-expanded][aria-label^="QA-1 ·"]').first();
  await parent.waitFor();
  await parent.click();
  await wait(500);
  await parent.click();
  await wait(500);
  for (let i = 0; i < 60; i++) {
    toggles.push(
      await page.evaluate(async () => {
        const button = document.querySelector('button[aria-label^="QA-1 ·"]');
        const old = button.ariaExpanded;
        const t = performance.now();
        button.click();
        while (button.ariaExpanded === old) await new Promise(requestAnimationFrame);
        await new Promise(requestAnimationFrame);
        return Math.round(performance.now() - t);
      })
    );
  }
  const results = { first, toggles, counts: { ...counts }, heap, after: await mem() };
  page.off("response", track);
  const viewport = tree.locator("table").locator("..");
  await viewport.evaluate((el) => (el.scrollTop = el.scrollHeight));
  await tree.getByText("QA row 5000", { exact: true }).waitFor();

  await viewport.evaluate((el) => (el.scrollTop = 97 * 44));
  const td = tree.locator("tr[data-id]").filter({ hasText: "QA row 100" }).first().locator("td").first();
  await td.focus();
  await page.keyboard.press("ArrowDown");
  await wait(300);
  assert.match(await page.evaluate(() => document.activeElement.innerText), /QA row 101/);
  await tree.getByRole("checkbox", { name: "Chọn tất cả" }).check();
  assert.equal(await tree.locator("button[aria-label*='(5000)']").count(), 1);

  assert.ok(first.filter((ms) => ms < 2000).length >= 29);
  for (const parity of [0, 1]) assert.ok(toggles.filter((ms, i) => i % 2 === parity && ms < 200).length >= 29);
  return results;
}
