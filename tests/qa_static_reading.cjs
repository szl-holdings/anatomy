// Checks the shipped HTML with the browser's script engine disabled and enabled.
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const origin = process.env.ANATOMY_BASE_URL || 'http://127.0.0.1:7860';

async function readWithoutScripts(browser, width) {
  const page = await browser.newPage({javaScriptEnabled:false, viewport:{width, height:800}});
  try {
    const response = await page.goto(origin, {waitUntil:'domcontentloaded'});
    assert.equal(response.status(), 200);
    const fallback = page.locator('#vf-static');
    const layout = await fallback.evaluate(el => ({
      width: el.getBoundingClientRect().width,
      height: el.getBoundingClientRect().height,
      clip: getComputedStyle(el).clipPath,
      documentWidth: document.documentElement.scrollWidth,
      viewport: innerWidth,
      formulas: el.querySelectorAll('.vf-formula').length,
      scrollHeight: document.scrollingElement.scrollHeight,
    }));
    assert.ok(layout.width >= Math.min(300, width), 'text view collapsed to '+layout.width+'px');
    assert.ok(layout.height > 800);
    assert.equal(layout.clip, 'none');
    assert.ok(layout.documentWidth <= layout.viewport + 1, 'text view overflows horizontally');
    assert.ok(layout.formulas > 0);
    assert.ok(layout.scrollHeight > 800);
    assert.equal(await page.locator('#vf-close').isVisible(), false);
    assert.equal(await page.locator('#loader').isVisible(), false);
    const first = page.getByRole('link',{name:'Project source'});
    await page.keyboard.press('Tab');
    assert.equal(await first.evaluate(el => document.activeElement === el), true);
    await page.keyboard.press('End');
    // Poll in the test runner: page scripts and requestAnimationFrame are disabled.
    for (let attempt=0; attempt<20 && await page.evaluate(() => scrollY)===0; attempt++) {
      await new Promise(resolve => setTimeout(resolve, 50));
    }
    assert.ok(await page.evaluate(() => scrollY > 0), 'End did not scroll the static document');
    const last = fallback.locator('.vf-formula').last();
    await last.scrollIntoViewIfNeeded();
    assert.equal(await last.evaluate(el => {const r=el.getBoundingClientRect();return r.bottom>0 && r.top<innerHeight;}), true);
    return layout.formulas;
  } finally { await page.close(); }
}

async function readWithScripts(browser) {
  const page=await browser.newPage({viewport:{width:390,height:800}});
  try {
    await page.goto(origin, {waitUntil:'domcontentloaded'});
    await page.waitForSelector('#nq7-launcher');
    assert.equal(await page.getByRole('link',{name:'Project source',exact:true}).count(),0);
    assert.equal(await page.locator('#vf-static').evaluate(el=>el.getBoundingClientRect().width),1);
    const more=page.locator('#uxt-more');
    await more.focus(); await page.keyboard.press('Enter');
    await page.locator('#ux-m-text').focus(); await page.keyboard.press('Enter');
    assert.equal(await page.locator('#vf-static').evaluate(el=>el.classList.contains('show')),true);
    assert.equal(await page.locator('#vf-close').isVisible(),true);
    await page.locator('#vf-close').click();
    assert.equal(await page.locator('#vf-static').evaluate(el=>el.classList.contains('show')),false);
  } finally { await page.close(); }
}

(async()=>{
  const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_EXECUTABLE_PATH || undefined});
  try {
    for(const width of [320,390,1440]) {
      const n=await readWithoutScripts(browser,width);
      console.log(width+'px: '+n+' formula entries readable without scripts');
    }
    await readWithScripts(browser);
    console.log('Interactive text view also opens and closes.');
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
