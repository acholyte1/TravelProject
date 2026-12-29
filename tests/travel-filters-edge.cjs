// Run against a local /travel URL with Playwright and Edge. Uses an isolated profile.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

(async () => {
    const url = new URL(process.argv[2]);
    assert.equal(url.hostname, '127.0.0.1');
    const browser = await chromium.launch({channel: 'msedge'});
    try {
        for (const width of [1280, 375, 320]) {
            const page = await browser.newPage({viewport: {width, height: 850}});
            const errors = [];
            page.on('pageerror', error => errors.push(error.message));
            page.setDefaultTimeout(8000);
            await page.route('**/*', route => {
                const req = route.request();
                return req.method() === 'GET' && new URL(req.url()).origin === url.origin
                    ? route.continue() : route.abort();
            });
            const trigger = key => page.locator('[data-key="' + key + '"] .picker-trigger');
            const choices = key => page.locator('#' + key + '-menu .choices input');
            const click = selector => page.locator(selector).click();
            const search = async action => {
                const pending = page.waitForResponse(r => r.url().includes('/api/travel/search?'));
                await action();
                const response = await pending;
                assert.equal(response.status(), 200);
                return (await response.json()).total;
            };
            await page.goto(url.href);
            await page.waitForSelector('.picker-trigger:enabled', {state: 'attached'});
            await page.waitForSelector('.record-row');
            const total = await page.locator('.record-row').count();
            const checkActions = async () => {
                const reset = await page.locator('#reset-filters').boundingBox();
                const toggle = await page.locator('#toggle').boundingBox();
                assert(reset && toggle && reset.x >= 0 && reset.x + reset.width <= toggle.x);
                assert(toggle.x + toggle.width <= width);
                assert(Math.abs(reset.y + reset.height / 2 - toggle.y - toggle.height / 2) < 2);
            };
            await checkActions();
            assert(await page.isHidden('#panel'));
            await click('#toggle');
            for (const key of ['trip', 'country', 'location']) {
                await trigger(key).click();
                assert.equal(await page.locator('.picker-menu:visible').count(), 1);
                const count = await choices(key).count();
                const menu = page.locator('#' + key + '-menu');
                const metrics = await menu.locator('.choices').evaluate(el => [el.clientHeight, el.scrollHeight]);
                console.log(width, key, count, metrics);
                assert(metrics[0] <= (width <= 900 ? 160 : 180));
                assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
                const text = await menu.locator('label').first().innerText();
                await menu.locator('input[type=search]').fill(text.trim().slice(0, 2));
                assert(await choices(key).count() > 0);
                assert(await choices(key).count() <= count);
            }
            await page.keyboard.press('Escape');
            await trigger('location').click();
            assert.equal(await search(() => choices('location').first().check()), 2);
            await search(() => choices('location').nth(1).check());
            await trigger('country').click();
            for (let i = 0; i < 3; i++) {
                await search(() => choices('country').nth(i).check());
                if (await page.locator('#change-message').textContent()) break;
                await search(() => choices('country').nth(i).uncheck());
            }
            assert(await page.locator('#change-message').textContent());
            await checkActions();
            assert.equal(await search(() => click('#reset-filters')), total);
            assert(await page.isVisible('#panel'));
            await trigger('trip').click();
            await search(() => choices('trip').first().check());
            await search(() => choices('trip').nth(1).check());
            assert(await page.isVisible('#aggregate'));
            await trigger('country').click();
            console.log('filtered countries', await choices('country').count());
            await trigger('location').click();
            console.log('filtered cities', await choices('location').count());
            await search(() => choices('location').first().check());
            await trigger('country').click();
            await search(() => choices('country').first().check());
            await click('#country-menu .mini-actions button:last-child');
            await click('#collapse');
            await search(() => click('[data-kind="location"]'));
            for (const id of ['region-filter', 'status-filter', 'sort-filter']) {
                await search(() => page.selectOption('#' + id, {index: 1}));
            }
            await page.fill('#min-score', '2');
            await page.fill('#max-score', '9');
            const queryResponse = page.waitForResponse(r => r.url().includes('q=no-match-123'));
            await page.fill('#travel-search', 'no-match-123');
            await queryResponse;
            await page.waitForSelector('.empty-state');
            await checkActions();
            assert.equal(await search(() => click('#reset-filters')), total);
            await page.waitForSelector('#record-list:not([aria-busy]) .record-row');
            assert.equal(await page.locator('.record-row').count(), total);
            assert(await page.isHidden('#panel'));
            for (const id of ['travel-search', 'region-filter', 'status-filter', 'min-score', 'max-score']) {
                assert.equal(await page.inputValue('#' + id), '');
            }
            assert.equal(await page.inputValue('#sort-filter'), 'name:asc');
            assert(await page.isVisible('[data-kind="all"].active'));
            assert(await page.isHidden('#aggregate'));
            assert.equal(await page.locator('#summary .tag').count(), 0);
            await page.close();
            assert.deepEqual(errors, [], 'pageerror: ' + errors.join(' | '));
            console.log("EDGE_OK", width);
        }
    } finally {
        await browser.close();
    }
})().catch(error => { console.error(error.name, error.message, error.stack.split('\n').filter(s => s.includes('travel-filters-edge.cjs:')).slice(-2)); process.exitCode = 1; });
