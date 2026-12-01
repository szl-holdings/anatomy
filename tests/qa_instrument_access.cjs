// Regression coverage for the three separately implemented instrument drawers.
const assert = require('node:assert/strict');
const {chromium} = require('playwright');

const origin = process.env.ANATOMY_BASE_URL || 'http://127.0.0.1:7860';
const panels = [
  ['#v5panel', '.v5close'],
  ['#v6panel', '.v6close'],
  ['#nq7-panel', '#nq7-close'],
];

async function blocked(page, id, button) {
  return page.locator(id).locator(button).evaluate(el => {
    el.focus({preventScroll: true});
    return document.activeElement !== el;
  });
}

async function focused(page, selector) {
  await page.waitForFunction(s => document.activeElement === document.querySelector(s), selector, {timeout: 4000});
}

async function check(page, width) {
  const more = width < 768 ? '#uxt-more' : '#ux-more';
  await page.goto(origin, {waitUntil: 'domcontentloaded'});
  await page.waitForSelector('#nq7-launcher');
  for (const [id, button] of panels) {
    assert.equal(await blocked(page, id, button), true, id + ' closed control took focus');
    assert.equal(await page.locator(id).getAttribute('aria-hidden'), 'true');
  }

  const routes = [
    {panel:'#v5panel', close:'.v5close', trigger:'#v5-blood', restore:'#v5-blood'},
    {panel:'#v6panel', close:'.v6close', trigger:'#ux-m-alive', restore:more},
    {panel:'#nq7-panel', close:'#nq7-close', trigger:'#nq7-launcher', restore:'#nq7-launcher'},
  ];
  for (const {panel, close, trigger, restore} of routes) {
    for (const dismiss of ['Escape', 'Enter']) {
      if (trigger === '#ux-m-alive') {
        await page.locator(more).focus();
        await page.keyboard.press('Enter');
        await page.locator(trigger).waitFor({state:'visible'});
      }
      await page.locator(trigger).focus();
      await focused(page, trigger);
      await page.keyboard.press('Enter');
      await focused(page, panel + ' ' + close);
      assert.equal(await page.locator(panel).getAttribute('aria-hidden'), 'false');
      assert.equal(await page.locator(trigger).getAttribute('aria-expanded'), 'true');
      if (panel === '#nq7-panel') {
        await page.keyboard.press('Shift+Tab');
        assert.equal(await page.locator(panel).evaluate(el => el.contains(document.activeElement)), true);
        await page.locator(close).focus();
      } else {
        // Measure in the settled panel coordinate system after its slide transition.
        await page.locator(panel).evaluate(async element => {
          element.getBoundingClientRect();
          const transitions = element.getAnimations().filter(animation =>
            animation.transitionProperty === 'transform');
          await Promise.all(transitions.map(animation => animation.finished));
        });
        const rect = await page.locator(panel).locator(close).boundingBox();
        assert.ok(rect.width >= 44 && rect.height >= 44,
          panel + ' close target at ' + width + 'px was ' + rect.width + ' × ' + rect.height);
      }
      await page.keyboard.press(dismiss);
      await focused(page, restore);
      assert.equal(await page.locator(trigger).getAttribute('aria-expanded'), 'false');
      assert.equal(await blocked(page, panel, close), true, panel + ' reclosed control took focus');
    }
  }
  // A direct link can open the instrument without a prior keyboard launcher.
  await page.goto(origin + '/?focus-check=1#neural-quant-v7', {waitUntil:'domcontentloaded'});
  await focused(page, '#nq7-close');
  await page.keyboard.press('Escape');
  await focused(page, '#nq7-launcher');
  console.log('Passed at '+width+' px');
}

(async () => {
  const browser = await chromium.launch({executablePath:process.env.PLAYWRIGHT_EXECUTABLE_PATH || undefined});
  try {
    for (const width of [320, 390, 1440]) {
      const page = await browser.newPage({viewport:{width,height:900},reducedMotion:width===390?'reduce':'no-preference'});
      try { await check(page, width); } finally { await page.close(); }
    }
  } finally { await browser.close(); }
})().catch(error => {console.error(error);process.exitCode=1;});
