const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const path = require('node:path');

(async () => {
    const browser = await chromium.launch({channel: 'msedge'});
    try {
        const page = await browser.newPage();
        page.setDefaultTimeout(6000);
        const errors = [];
        page.on('pageerror', error => errors.push(error.message));
        const panel = page.locator('.td-trip-links');
        const open = () => panel.getByRole('button', {name: '링크 관리'}).click();
        const dialog = page.locator('#record-dialog');
        const rows = dialog.locator('.td-link');
        const save = () => dialog.getByRole('button', {name: '저장', exact: true}).click();
        const commit = () => Promise.all([page.waitForEvent('domcontentloaded'), save()]);
        const add = async (title, url) => {
            await dialog.locator('[data-add-link]').click();
            await rows.last().locator('[data-title]').fill(title);
            await rows.last().locator('[data-url-input]').fill(url);
        };
        const shot = async name => {
            if (process.env.TRIP_URL_SCREENSHOTS) {
                await page.screenshot({path: path.join(process.env.TRIP_URL_SCREENSHOTS, name + '.png')});
            }
        };
        await page.goto(process.argv[2]);
        assert.match(await panel.innerText(), /등록된 외부 링크가 없습니다/);
        await open();
        await add('취소', 'https://example.org');
        await dialog.locator('[data-cancel]').click();
        assert(!await dialog.isVisible());
        await page.reload();
        await open();
        assert.equal(await rows.count(), 0);
        await add('여행 여정표', 'https://docs.google.com/example');
        await add('비용 결산', 'https://example.org/expenses');
        await add('', 'https://photos.example.org/album');
        assert.equal(await dialog.locator('[data-date]').count(), 0);
        await commit();
        const anchors = panel.locator('a');
        assert.equal(await anchors.count(), 3);
        assert.match(await anchors.last().innerText(), /photos.example.org/);
        assert.equal(await anchors.first().getAttribute('target'), '_blank');
        assert.equal(await anchors.first().getAttribute('rel'), 'noopener noreferrer');
        const broken = await browser.newPage();
        const html = await (await page.reload()).text();
        const body = html.replace(/data-urls="[^"]*" data-size="3"/, 'data-urls="[]" data-size="3"');
        await broken.route(process.argv[2], route => route.fulfill({contentType: 'text/html; charset=utf-8', body}));
        await broken.goto(process.argv[2]);
        assert(await broken.locator('.td-trip-links button').isDisabled());
        assert.match(await broken.locator('.td-trip-links').innerText(), /새로고침/);
        await broken.close();
        for (const width of [1440, 390, 320]) {
            await page.setViewportSize({width, height: 900});
            await page.evaluate(() => scrollTo(0, 0));
            await shot('detail-' + width);
            await open();
            assert.equal(await rows.first().locator('.td-fold').getAttribute('aria-expanded'), 'false');
            await rows.first().locator('.td-fold').press('Enter');
            assert.equal(await rows.first().locator('.td-fold').getAttribute('aria-expanded'), 'true');
            assert(await rows.first().locator('[data-up]').isDisabled());
            assert(await rows.last().locator('[data-down]').isDisabled());
            await shot('editor-' + width);
            await rows.first().locator('[data-down]').click();
            assert(await rows.nth(1).locator('.td-fold').evaluate(el => el === document.activeElement));
            await rows.nth(1).locator('[data-title]').fill('여행🌏'.repeat(35));
            await rows.nth(1).locator('[data-url-input]').fill('https://example.org/' + 'a'.repeat(1900));
            assert.equal(await rows.nth(1).locator('strong').textContent(), '여행🌏'.repeat(35));
            assert.equal(await rows.nth(1).locator('[data-url-input]').inputValue(), 'https://example.org/' + 'a'.repeat(1900));
            assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
            assert(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth));
            await dialog.locator('[data-cancel]').click();
        }
        const stale = await browser.newPage();
        await stale.goto(process.argv[2]);
        await stale.locator('.td-trip-links button').click();
        await open();
        await rows.first().locator('.td-fold').click();
        await rows.first().locator('[data-url-input]').fill('ftp://example.org');
        await save();
        await dialog.locator('[role=alert]').waitFor();
        assert.equal(await rows.first().locator('[data-title]').inputValue(), '여행 여정표');
        await rows.first().locator('[data-url-input]').fill('https://example.org');
        await rows.first().locator('[data-title]').fill('<img src=x onerror=alert(1)>');
        await rows.first().locator('[data-down]').click();
        await commit();
        assert.match(await anchors.nth(1).innerText(), /<img/);
        assert.equal(await panel.locator('img').count(), 0);
        await stale.locator('.td-url-form button:not([type])').click();
        await stale.locator('dialog [role=alert]').waitFor();
        assert.match(await stale.locator('dialog [role=alert]').innerText(), /새로고침/);
        await stale.close();
        await open();
        for (let i = 0; i < 3; i++) {
            await rows.first().locator('.td-fold').click();
            await rows.first().locator('[data-remove]').click();
        }
        page.once('dialog', d => d.dismiss());
        await save();
        assert(await dialog.isVisible());
        page.once('dialog', d => d.accept());
        await commit();
        assert.equal(await anchors.count(), 0);
        await page.locator('.td-city[data-key="1"]').click();
        assert.match(await dialog.innerText(), /등록된 외부 링크가 없습니다/);
        await dialog.getByRole('button', {name: '도시 수정'}).click();
        await dialog.locator('[data-add-link]').click();
        assert(await dialog.locator('[data-date]').isVisible());
        assert.deepEqual(errors, []);
        console.log('Trip URLs passed in Edge', browser.version());
    } finally {
        await browser.close();
    }
})().catch(error => {console.error(error); process.exitCode = 1;});
