// SPDX-License-Identifier: Apache-2.0
// Run against the Anatomy app using the same Playwright setup as qa_evidence_bay.js.
'use strict';
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const base = process.env.ANATOMY_BASE_URL || 'http://127.0.0.1:7860';
const ids = ['panel', 'atlas', 'forecast', 'qbio'];

async function acceptsFocus(control) {
  return control.evaluate(element => {
    element.focus({ preventScroll: true });
    return document.activeElement === element;
  });
}

async function testDrawers(browser, width) {
  const page = await browser.newPage({viewport: {width, height: 900}});
  try {
    await page.goto(base, {waitUntil: 'domcontentloaded'});
    await page.waitForFunction(() => Boolean(window.__anatomy?.openOrgan));
    for (const id of ids) {
      const drawer = page.locator('#' + id);
      const close = page.locator('#' + id + '-close');
      assert.equal(await drawer.getAttribute('aria-hidden'), 'true', id);
      assert.equal(await acceptsFocus(close), false, id + ' closed');
      const toggle = width < 768 ? '#uxt-more' : '#ux-more';
      const inMenu = id === 'atlas';
      const hasToolbarButton = width >= 768 && (id === 'forecast' || id === 'qbio');
      const opener = page.locator(hasToolbarButton ? '#ux-' + id : toggle);
      await opener.focus();
      assert.equal(await opener.evaluate(el => document.activeElement === el), true, id + ' trigger');
      if (inMenu) {
        await page.keyboard.press('Enter');
        await page.locator('#ux-m-atlas').focus();
        await page.keyboard.press('Enter');
      } else if (hasToolbarButton) {
        await page.keyboard.press('Enter');
      } else if (id === 'panel') {
        // Organ picking and search use this same application entry point.
        assert.equal(await page.evaluate(() => window.__anatomy.openOrgan(window.SZL_ANATOMY.ORGANS[0].key)), true);
      } else {
        // The compact layout forwards toolbar actions to these registered buttons.
        await page.locator('#btn-' + id).evaluate(el => el.click());
      }
      await drawer.waitFor({state: 'visible'});
      assert.equal(await drawer.getAttribute('aria-hidden'), 'false', id);
      if (inMenu || hasToolbarButton) {
        await page.waitForFunction(closeId => document.activeElement.id === closeId, id + '-close');
        await page.keyboard.press('Tab');
        assert.notEqual(await page.evaluate(() => document.activeElement.closest('aside[inert]')?.id || ''), id);
        await close.focus();
      } else {
        assert.equal(await acceptsFocus(close), true, id + ' open');
      }
      await page.keyboard.press('Enter');
      assert.equal(await drawer.getAttribute('aria-hidden'), 'true', id);
      assert.equal(await acceptsFocus(close), false, id + ' reclosed');
      assert.equal(await opener.evaluate(element => element === document.activeElement), true, id + ' opener');
    }
    // Opening the compact Tools sheet closes an existing drawer through the shared handler.
    if (width < 768) {
      await page.locator('#uxt-more').focus();
      await page.keyboard.press('Enter');
      await page.locator('#ux-m-atlas').focus();
      await page.keyboard.press('Enter');
      await page.waitForFunction(() => document.activeElement.id === 'atlas-close');
      await page.locator('#uxt-tools').focus();
      await page.keyboard.press('Enter');
      assert.equal(await page.locator('#atlas').getAttribute('aria-hidden'), 'true');
      assert.equal(await page.locator('#atlas').evaluate(el => el.inert), true);
      assert.equal(await page.evaluate(() => document.activeElement.id), 'uxt-tools');
    }
  } finally {
    await page.close();
  }
}

(async () => {
  const browser = await chromium.launch({executablePath: process.env.PLAYWRIGHT_EXECUTABLE_PATH || undefined});
  try {
    for (const width of [390, 1440]) await testDrawers(browser, width);
    console.log('Closed, opened and reclosed all four drawers at 390 and 1440 px.');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
