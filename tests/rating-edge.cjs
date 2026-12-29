const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const url = process.argv[2];

async function warnings(page, kind, key) {
    const city = kind === 'location';
    const open = page.locator(`[data-open="${city ? 'city' : 'country'}"][data-key="${key}"]`);
    const dialog = page.locator('dialog');
    for (const edit of [false, true]) {
        await open.click();
        if (edit) {
            if (city) await dialog.getByText('도시 수정').click();
            await dialog.locator(city ? 'select[name=location_id]' : 'select[name=country_id]').selectOption(city ? '2' : '16');
        }
        const confirmation = page.waitForEvent('dialog').then(async prompt => {
            await prompt.dismiss();
            assert.match(prompt.message(), /기존 평가\(9점\)/);
        });
        await Promise.all([confirmation, dialog.getByText(edit ? '저장' : '삭제', {exact:true}).click()]);
        await page.keyboard.press('Escape');
    }
}

async function exercise(browser, js) {
    const page = await browser.newPage({javaScriptEnabled: js, viewport: {width: 1100, height: 560}});
    page.setDefaultTimeout(6000);
    const posts = [];
    let navigations = 0;
    page.on('framenavigated', () => navigations++);
    page.on('request', req => {
        if (req.method() === 'POST') posts.push(req.url());
    });
    await page.goto(url);
    if (js) {
        await page.evaluate(() => document.fonts.ready);
        await page.locator('summary').last().click();
        assert.equal(await page.locator('details[open]').count(), 14);
    }
    const state = () => page.evaluate(() => ({
        y: scrollY, cards: Array.from(document.querySelectorAll('details'), d => d.open)
    }));
    for (const [kind, key] of [['country', 2], ['location', 1]]) {
        const form = page.locator(`[data-rating-kind="${kind}"][data-rating-key="${key}"]`);
        const select = form.locator('select');
        for (const score of js ? ['', '5', '9', '3', ''] : ['4', '8', '', '6']) {
            const conflict = score === '3';
            if (score) await select.selectOption(score);
            const button = form.locator(score ? '[value=save]' : '[value=cancel]');
            if (conflict) await form.locator('[name=target_id]').evaluate(e => { e.defaultTarget = e.value; e.value = '999'; });
            await button.evaluate(e => e.scrollIntoView({block:'center', behavior:'instant'}));
            const before = await state();
            const count = posts.length;
            const response = page.waitForResponse(r => r.request().method() === 'POST');
            if (js) {
                // Resubmit in the same task while the first request is pending.
                await form.evaluate(f => f.addEventListener('submit', () => f.requestSubmit(), {once:true}));
            }
            await button.click();
            const result = await response;
            assert.equal(result.url(), `${url}/visits/${kind}/${key}/score`);
            assert.equal(result.status(), js ? (conflict ? 409 : 200) : 303);
            if (js) {
                await page.waitForFunction(() => !document.querySelector('.td-rating select:disabled'));
                const toast = page.locator('#td-rating-status');
                assert.ok(await toast.isVisible());
                assert.match(await toast.innerText(), conflict ? /충돌/ : score ? /저장했습니다/ : /취소했습니다/);
                assert.equal(navigations, 1);
                assert.ok(before.y > 0);
                assert.deepEqual(await state(), before);
                if (conflict) await form.locator('[name=target_id]').evaluate(e => e.value = e.defaultTarget);
            }
            assert.equal(posts.length, count + 1);
            assert.equal(await select.inputValue(), conflict ? '9' : score);
            if (js && score === '9') await warnings(page, kind, key);
        }
    }
    await page.close();
}

(async () => {
    const browser = await chromium.launch({channel:'msedge'});
    try {
        await exercise(browser, false);
        await exercise(browser, true);
    } finally {
        await browser.close();
    }
})();
