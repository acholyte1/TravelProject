// Read-only browser regression: close and reopen the two inline detail panels.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

(async () => {
    const url = new URL(process.argv[2]);
    assert.equal(url.hostname, '127.0.0.1');
    const browser = await chromium.launch(process.env.CHROMIUM_EXECUTABLE
        ? {executablePath: process.env.CHROMIUM_EXECUTABLE, args: ['--no-sandbox']}
        : {channel: 'msedge'});
    try {
        for (const width of [1440, 390, 320]) {
            const page = await browser.newPage({viewport: {width, height: 850}});
            page.setDefaultTimeout(12000);
            const errors = [];
            page.on('pageerror', error => errors.push(error.message));
            await page.route('**/*', route => route.request().method() === 'GET' &&
                new URL(route.request().url()).origin === url.origin ? route.continue() : route.abort());
            await page.goto(new URL('/travel', url).href);
            const rows = page.locator('.record-row');
            const detail = page.locator('#detail-card');
            const close = detail.getByRole('button', {name: '닫기', exact: true});
            const idle = () => page.waitForSelector('#record-list:not([aria-busy])');
            await close.waitFor();
            await idle();
            const total = await rows.count();
            assert(total > 0);
            const name = await detail.locator('h3').textContent();
            await close.click();
            assert.equal(await close.count(), 0);
            assert.equal(await detail.locator('h3').count(), 0);
            assert.equal(await rows.count(), total);
            assert.equal(await page.locator('.record-row.selected').count(), 0);
            assert.equal(await page.locator('.record-row:focus .record-name strong').textContent(), name);
            const sorted = page.waitForResponse(r => new URL(r.url()).pathname === '/api/travel/search');
            await page.locator('[data-sort-column="name"]').click();
            await sorted;
            await idle();
            assert.equal(await close.count(), 0);
            await rows.first().click();
            await close.waitFor();
            assert.equal(await detail.locator('h3').textContent(), await rows.first().locator('.record-name strong').textContent());
            assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));

            await page.goto(new URL('/calendar', url).href);
            const calendarClose = page.locator('#day-detail-close');
            const body = page.locator('#day-detail-content');
            const placeholder = page.locator('#day-detail-empty');
            const selected = page.locator('.day-cell[aria-current]');
            await calendarClose.waitFor();
            await page.waitForSelector('.picker-trigger:enabled', {state: 'attached'});
            const date = await body.locator('h2').textContent();
            await calendarClose.click();
            assert.equal(await body.isVisible(), false);
            assert.equal(await placeholder.isVisible(), true);
            assert.equal(await selected.evaluate(el => document.activeElement === el), true);
            const refreshed = page.waitForResponse(r => r.request().headers()['x-calendar-results'] === '1');
            await page.locator('#reset-filters').click();
            await refreshed;
            await page.waitForSelector('#calendar-results:not([aria-busy])');
            assert.equal(await body.isVisible(), false);
            await selected.click();
            await calendarClose.waitFor();
            assert.equal(await placeholder.isVisible(), false);
            assert.equal(await body.locator('h2').textContent(), date);
            await calendarClose.click();
            await page.locator('.day-cell:not([aria-current])').first().click();
            await calendarClose.waitFor();
            assert.notEqual(await body.locator('h2').textContent(), date);
            assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
            assert.deepEqual(errors, []);
            console.log(width, 'passed');
            await page.close();
            assert.deepEqual(errors, [], 'pageerror: ' + errors.join(' | '));
            console.log("EDGE_OK", width);
        }
    } finally {
        await browser.close();
    }
})().catch(error => { console.error(error); process.exitCode = 1; });
