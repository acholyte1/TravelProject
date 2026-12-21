const assert = require('node:assert/strict');
const { chromium } = require('playwright');

(async () => {
    const browser = await chromium.launch({channel: 'msedge'});
    try {
        const page = await browser.newPage({viewport: {width: 390, height: 700}});
        page.setDefaultTimeout(6000);
        await page.goto(process.argv[2]);
        const dialog = page.locator('#record-dialog');
        const open = () => page.locator('.td-city[data-key="1"]').click();
        const click = name => dialog.getByRole('button', {name, exact: true}).click();
        const save = () => Promise.all([page.waitForEvent('domcontentloaded'), click('저장')]);
        const memo = '<img src=x onerror=alert(1)>\n' + '가'.repeat(800);
        await open();
        assert.match(await dialog.innerText(), /등록된 메모가 없습니다/);
        assert.match(await dialog.innerText(), /등록된 외부 링크가 없습니다/);
        await click('도시 수정');
        await dialog.locator('textarea').fill('  ' + memo + '  ');
        await click('링크 추가');
        await dialog.locator('[data-url-input]').fill('https://example.org/' + 'a'.repeat(1900));
        await dialog.locator('[data-platform]').selectOption('map');
        await click('링크 추가');
        await dialog.locator('[data-url-input]').last().fill('https://example.com');
        await dialog.locator('[data-title]').last().fill('<b>후기</b>');
        await dialog.locator('[data-up]').last().click();
        await save();
        await open();
        assert.equal(await dialog.locator('.td-notes p').textContent(), memo);
        assert.equal(await dialog.locator('.td-notes img, .td-notes b').count(), 0);
        const links = dialog.locator('.td-notes a');
        assert.deepEqual(await links.allTextContents(), ['<b>후기</b>', 'example.org']);
        assert.equal(await links.first().getAttribute('rel'), 'noopener noreferrer');
        assert.equal(await links.first().getAttribute('target'), '_blank');
        assert(await dialog.evaluate(d => d.scrollWidth <= d.clientWidth));
        await click('도시 수정');
        const city = dialog.locator('select[name=location_id]');
        await city.selectOption('2');
        async function confirm(accept) {
            const prompt = page.waitForEvent('dialog').then(async d => {
                const message = d.message();
                await (accept ? d.accept() : d.dismiss());
                assert.match(message, /기존 평가\(8점\).*메모.*링크/);
            });
            await Promise.all([prompt, accept ? save() : click('저장')]);
        }
        await confirm(false);
        await city.selectOption('1');
        assert.equal(await dialog.locator('textarea').inputValue(), memo);
        assert.equal(await dialog.locator('[data-platform]').last().inputValue(), 'map');
        await save();
        await open();
        assert.equal(await links.count(), 2);
        await click('도시 수정');
        await city.selectOption('2');
        await confirm(true);
        await open();
        assert.equal(await links.count(), 0);
        assert.match(await dialog.innerText(), /등록된 메모가 없습니다/);
    } finally {
        await browser.close();
    }
})();
