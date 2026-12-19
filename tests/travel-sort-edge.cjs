const assert = require('node:assert/strict');
const { chromium } = require('playwright');

(async () => {
    const browser = await chromium.launch({channel:'msedge'});
    try {
        const page = await browser.newPage({viewport:{width:1280,height:800}});
        page.setDefaultTimeout(6000);
        const rows = page.locator('.record-row');
        const scores = () => page.locator('.record-row > .record-score').allTextContents();
        const sort = page.locator('#sort-filter');
        const header = column => page.locator(`[data-sort-column="${column}"]`);
        const idle = () => page.waitForFunction(() => !document.querySelector('#record-list').hasAttribute('aria-busy'));

        async function request(action, column, direction, minScore = null) {
            const pending = page.waitForResponse(response => {
                const url = new URL(response.url());
                return url.pathname === '/api/travel/search'
                    && url.searchParams.get('sort') === column
                    && url.searchParams.get('direction') === direction
                    && url.searchParams.get('min_score') === minScore;
            });
            await action();
            assert.equal((await pending).status(), 200);
            await idle();
            assert.equal(await sort.inputValue(), `${column}:${direction}`);
            const selected = page.locator('[data-sort-column][aria-pressed="true"]');
            if (column === 'visit_count') {
                assert.equal(await selected.count(), 0);
            } else {
                assert.equal(await selected.count(), 1);
                assert.equal(await header(column).getAttribute('aria-pressed'), 'true');
                assert.equal(await header(column).locator('span').textContent(), direction === 'asc' ? '▲' : '▼');
            }
        }

        await page.goto(process.argv[2]);
        await page.waitForFunction(() => document.querySelectorAll('.record-row').length === 5);
        await idle();
        assert.equal(await sort.inputValue(), 'name:asc');
        assert.equal(await header('name').getAttribute('aria-pressed'), 'true');

        // Existing default name is ascending; clicking it reverses the direction.
        await request(() => header('name').click(), 'name', 'desc');
        for (const column of ['kind','region','status','avg_score']) {
            await request(() => header(column).click(), column, 'asc');
            if (column === 'avg_score') assert.deepEqual(await scores(), ['6.0','7.0','8.0','9.0','미평가']);
            await request(() => header(column).click(), column, 'desc');
        }
        assert.deepEqual(await scores(), ['9.0','8.0','7.0','6.0','미평가']);

        // Dropdown and header share state, including sorts not visible as columns.
        await request(() => sort.selectOption('visit_count:asc'), 'visit_count', 'asc');
        await request(() => sort.selectOption('avg_score:asc'), 'avg_score', 'asc');
        assert.deepEqual(await scores(), ['6.0','7.0','8.0','9.0','미평가']);
        await request(async () => {
            await page.locator('#min-score').fill('7');
            await page.locator('#min-score').press('Tab');
        }, 'avg_score', 'asc', '7');
        assert.deepEqual(await scores(), ['7.0','8.0','9.0']);
        await rows.first().click();
        const detail = await page.locator('#detail-card h3').textContent();
        await request(() => header('avg_score').click(), 'avg_score', 'desc', '7');
        assert.deepEqual(await scores(), ['9.0','8.0','7.0']);
        assert.equal(await page.locator('#detail-card h3').textContent(), detail);

        // Independent status and rating cells stay aligned with their headers.
        for (const width of [1280, 1024, 375]) {
            await page.setViewportSize({width,height:800});
            const layout = await page.evaluate(() => {
                const row = document.querySelector('.record-row');
                const score = row.querySelector(':scope > .record-score').getBoundingClientRect();
                const status = row.querySelector(':scope > .status').getBoundingClientRect();
                const heading = document.querySelector('[data-sort-column="avg_score"]').getBoundingClientRect();
                return {scoreRight:score.right, headerRight:heading.right, statusRight:status.right, scoreLeft:score.left};
            });
            assert.ok(Math.abs(layout.scoreRight - layout.headerRight) < 2);
            assert.ok(layout.statusRight < layout.scoreLeft);
        }
        await request(() => page.locator('#reset-filters').click(), 'name', 'asc');
        assert.equal(await page.locator('#min-score').inputValue(), '');
        assert.equal(await rows.count(), 5);
        await page.close();
    } finally {
        await browser.close();
    }
})().catch(error => { console.error(error); process.exit(1); });
