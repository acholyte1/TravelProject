// Local read-only check with an isolated Edge profile and real calendar data.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

(async () => {
    const url = new URL(process.argv[2]);
    assert.equal(url.hostname, '127.0.0.1');
    const browser = await chromium.launch({channel: 'msedge'});
    let failed = false;
    try {
        for (const width of [1280, 375, 320]) {
            const page = await browser.newPage({viewport: {width, height: 850}});
            const errors = [];
            page.on('pageerror', error => errors.push(error.message));
            page.setDefaultTimeout(12000);
            await page.route('**/*', route => {
                const req = route.request();
                return req.method() === 'GET' && new URL(req.url()).origin === url.origin
                    ? route.continue() : route.abort();
            });
            const ready = () => page.waitForSelector('.picker-trigger:enabled', {state: 'attached'});
            const idle = () => page.waitForSelector('#calendar-results:not([aria-busy])');
            const trigger = key => page.locator('[data-key="' + key + '"] .picker-trigger');
            const checkLayout = async () => {
                const left = await page.locator('#reset-filters').boundingBox();
                const right = await page.locator('#toggle').boundingBox();
                assert(left && right && left.x + left.width <= right.x);
                assert(Math.abs(left.y + left.height / 2 - right.y - right.height / 2) < 2);
                assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
            };
            // Observe both promises immediately, including rejection during teardown.
            const [options] = await Promise.all([
                page.waitForResponse(r => r.url().includes('/api/travel/options?scope=calendar')),
                page.goto(url.href),
            ]);
            const data = await options.json();
            await ready();
            const checkPanel = async expanded => {
                assert.equal(await page.isVisible('#panel'), expanded);
                assert.equal(await page.getAttribute('#toggle', 'aria-expanded'), String(expanded));
                assert.equal(await page.textContent('#arrow'), expanded ? '▴' : '▾');
            };
            await checkPanel(false);
            await checkLayout();
            await page.click('#toggle');
            const city = data.location.find(c => data.location_visits.some(v => v.id === c.id &&
                data.country_visits.some(cv => cv.trip_id === v.trip_id && cv.id === c.country_id)));
            const trip = data.location_visits.find(v => v.id === city.id &&
                data.country_visits.some(cv => cv.trip_id === v.trip_id && cv.id === city.country_id)).trip_id;
            for (const [key, id] of [['trip', trip], ['country', city.country_id], ['location', city.id]]) {
                await trigger(key).click();
                const menu = page.locator('#' + key + '-menu');
                assert.equal(await page.locator('.picker-menu:visible').count(), 1);
                await menu.locator('input[type=search]').fill(data[key].find(x => x.id === id).name.slice(0, 2));
                await menu.locator('input[type=checkbox][value="' + id + '"]').check();
                await idle();
                await checkLayout();
                await menu.locator('.mini-actions button:last-child').click();
            }
            assert.equal(await page.locator('#summary .tag').count(), 3);
            const navigate = async selector => {
                const expanded = await page.isVisible('#panel');
                const target = page.locator(selector).first();
                const href = await target.getAttribute('href');
                await target.click();
                await page.waitForURL(new URL(href, url).href);
                await checkPanel(expanded);
                await ready();
                assert.equal(await page.locator('#summary .tag').count(), 3);
                const params = new URL(page.url()).searchParams;
                assert.equal(params.get('trip_id'), String(trip));
                assert.equal(params.get('country_id'), String(city.country_id));
                assert.equal(params.get('location_id'), String(city.id));
            };
            await checkPanel(true);
            await navigate('.month-nav a:not([aria-current])');
            for (let month = 2; month <= 12 && !await page.locator('.has-record').count(); month++) {
                await navigate('.month-nav a:nth-child(' + month + ')');
            }
            await navigate('.day-cell.has-record');
            const date = () => page.locator('#day-detail h2').innerText();
            const before = await date();
            const count = await page.locator('#day-detail article').count();
            assert(count > 0);
            assert.equal(parseInt(await page.locator('.day-cell[aria-current] span').innerText()), count);
            const filteredUrl = page.url();
            await page.click('#reset-filters');
            await idle();
            await checkPanel(true);
            assert.equal(await date(), before);
            assert.equal(await page.locator('#summary .tag').count(), 0);
            assert(await page.locator('#day-detail article').count() >= count);
            await page.goto(filteredUrl);
            await ready();
            await page.click('#collapse');
            await checkPanel(false);
            await navigate('.month-nav a:not([aria-current])');
            await navigate('.day-cell:not([aria-current])');
            const collapsedDate = await date();
            await page.click('#reset-filters');
            await idle();
            await checkPanel(false);
            assert.equal(await date(), collapsedDate);
            assert.equal(await page.locator('#summary .tag').count(), 0);
            assert.deepEqual([...new URL(page.url()).searchParams.keys()], ['month', 'day']);
            await page.goto(url.href);
            await checkPanel(false);
            console.log(width, 'passed', data.trip.length, data.country.length, data.location.length);
            await page.close();
            assert.deepEqual(errors, [], 'pageerror: ' + errors.join(' | '));
            console.log("EDGE_OK", width);
        }
    } catch (error) {
        failed = true;
        throw error;
    } finally {
        try {
            await browser.close();
        } catch (cleanupError) {
            if (!failed) throw cleanupError;
            console.error('Secondary browser cleanup error:', cleanupError.message);
        }
    }
})().catch(error => {
    console.error(error.name, error.message, error.stack.split('\n').filter(line => line.includes('calendar-filters-edge.cjs:')));
    process.exitCode = 1;
});
