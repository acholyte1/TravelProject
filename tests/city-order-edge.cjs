const assert = require('node:assert/strict');
const { chromium } = require('playwright');

(async () => {
    const browser = await chromium.launch({channel: 'msedge'});
    try {
        const page = await browser.newPage({ viewport: {width: 390, height: 844} });
        page.setDefaultTimeout(8000);
        await page.goto(process.argv[2]);
        const ids = () => page.locator('.td-city').evaluateAll(nodes => nodes.map(n => Number(n.dataset.key)));
        const move = (key, index) => page.locator('.td-stop').filter({
            has: page.locator('.td-city[data-key="' + key + '"]')
        }).locator('.td-moves button').nth(index);
        assert.deepEqual(await ids(), [1,3,2,4,6,5]);
        assert.equal(await move(1,0).isVisible(), false);
        await page.click('#td-order-edit');
        for (const key of [5,6]) {
            assert.equal(await move(key,0).count(), 0);
        }
        for (const [key, index] of [[1,0],[3,1],[2,0],[4,1]]) {
            assert(await move(key,index).isVisible());
            assert(await move(key,index).isDisabled());
        }
        await move(1,1).click();
        assert.deepEqual(await ids(), [3,1,2,4,6,5]);
        await page.click('#td-order-cancel');
        assert.deepEqual(await ids(), [1,3,2,4,6,5]);
        await page.click('#td-order-edit');
        await move(3,0).click();
        await move(2,1).click();
        await Promise.all([page.waitForEvent('load'), page.click('#td-order-save')]);
        await page.reload();
        assert.deepEqual(await ids(), [3,1,4,2,6,5]);
        assert.equal(await page.locator('[data-rating-kind="location"][data-rating-key="1"] select').inputValue(), '8');
    } finally {
        await browser.close();
    }
})().catch(error => { console.error(error); process.exitCode = 1; });
