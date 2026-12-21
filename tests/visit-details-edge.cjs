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
        const controls = dialog.locator('button, select, input, textarea');
        const states = () => controls.evaluateAll(items => items.map(item => item.matches(':disabled')));
        const initial = await states();
        // Hold a real validation response until all controls have been checked.
        const address = dialog.locator('[data-url-input]').first();
        await address.fill('ftp://example.com');
        let release;
        const hold = new Promise(resolve => { release = resolve; });
        let received;
        const ready = new Promise(resolve => { received = resolve; });
        await page.route('**/countries/1/locations', async route => {
            const response = await route.fetch();
            received(response.status());
            await hold;
            await route.fulfill({response});
        }, {times: 1});
        await click('저장');
        try {
            assert.equal(await ready, 422);
            assert.deepEqual(await states(), initial.map(() => true));
        } finally {
            release();
        }
        await dialog.locator('[role=alert]').waitFor({state: 'visible'});
        assert.deepEqual(await states(), initial);
        assert.equal(await address.inputValue(), 'ftp://example.com');
        await address.fill('https://example.com');
        await save();
        await open();
        assert.equal(await dialog.locator('.td-notes p').textContent(), memo);
        assert.equal(await dialog.locator('.td-notes img, .td-notes b').count(), 0);
        const links = dialog.locator('.td-notes a');
        assert.deepEqual(await links.locator('strong').allTextContents(), ['<b>후기</b>', 'example.org']);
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
        const changed = await states();
        await confirm(false);
        assert.deepEqual(await states(), changed);
        assert(await dialog.locator('textarea').isDisabled());
        assert(await address.isDisabled());
        await city.selectOption('1');
        assert(await dialog.locator('textarea').isEnabled());
        assert(await address.isEnabled());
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
        await click('닫기');
        await page.setViewportSize({width: 1280, height: 800});
        const openThird = () => page.locator('.td-city[data-key="3"]').click();
        await openThird();
        await click('도시 수정');
        const start = dialog.locator('[name=location_in]');
        const end = dialog.locator('[name=location_out]');
        const rows = dialog.locator('.td-link');
        const days = dialog.locator('[data-date]');
        await end.fill('2026-01-03');
        for (let i = 0; i < 5; i++) {
            await click('링크 추가');
            const row = rows.last();
            assert.equal(await row.locator('.td-fold').getAttribute('aria-expanded'), 'true');
            await row.locator('[data-title]').fill('Link ' + i);
            await row.locator('[data-url-input]').fill('https://example.org/' + i);
            assert.deepEqual(await row.locator('[data-date] option').allTextContents(),
                ['날짜 미지정', '2026-01-01', '2026-01-02', '2026-01-03']);
            if (i < 4) await row.locator('[data-date]').selectOption(i % 2 ? '2026-01-01' : '2026-01-03');
        }
        await rows.nth(1).locator('[data-up]').click();
        assert(await rows.nth(1).locator('[data-down]').isDisabled());
        assert(await rows.nth(2).locator('[data-up]').isDisabled());
        const scroll = dialog.locator('.td-scroll');
        const submit = dialog.getByRole('button', {name: '저장'});
        async function checkScroll() {
            const rect = await submit.boundingBox();
            assert(rect.y + rect.height <= page.viewportSize().height);
            assert(await scroll.evaluate(el => el.scrollHeight > el.clientHeight && el.scrollWidth <= el.clientWidth));
            await scroll.evaluate(el => { el.scrollTop = 0; });
            await scroll.evaluate(el => { el.scrollTop = el.scrollHeight; });
            assert.deepEqual(await submit.boundingBox(), rect);
        }
        await checkScroll();
        await save();
        await openThird();
        assert.deepEqual(await dialog.locator('h4').allTextContents(), ['2026-01-01', '2026-01-03', '날짜 미지정']);
        assert.deepEqual(await links.locator('strong').allTextContents(), ['Link 3','Link 1','Link 0','Link 2','Link 4']);
        await click('도시 수정');
        assert.equal(await dialog.locator('.td-fold[aria-expanded=false]').count(), 5);
        const first = rows.first();
        await first.locator('.td-fold').click();
        await first.locator('[data-title]').fill('draft');
        await first.locator('.td-fold').click();
        await first.locator('.td-fold').click();
        assert.equal(await first.locator('[data-title]').inputValue(), 'draft');
        await days.first().selectOption('2026-01-02');
        assert.equal(await rows.nth(1).locator('strong').textContent(), 'draft');
        await end.fill('2026-01-02');
        assert.match(await dialog.locator('[data-reset]').innerText(), /2건/);
        await start.fill('');
        assert.equal(await days.first().locator('option').count(), 1);
        await start.fill('2026-01-01');
        await end.fill('2026-01-03');
        assert.equal(await dialog.locator('[data-reset]').innerText(), '');
        await page.setViewportSize({width:390,height:700});
        await checkScroll();
        await click('닫기');
        await openThird();
        assert.equal(await links.count(), 5);
        assert.equal(await links.first().locator('strong').innerText(), 'Link 3');
        assert.equal(await dialog.locator('h4').count(), 3);
        await click('닫기');
        await open();
        assert.match(await dialog.innerText(), /등록된 메모가 없습니다/);
        await click('닫기');

        async function dismiss(name) {
            const prompt = page.waitForEvent('dialog').then(async d => {
                const message = d.message();
                await d.dismiss();
                return message;
            });
            const [message] = await Promise.all([prompt, click(name)]);
            return message;
        }

        await page.locator('.td-city[data-key="5"]').click();
        assert.doesNotMatch(await dismiss('삭제'), /평가|메모|링크/);
        await click('도시 수정');
        const note = dialog.locator('textarea');
        await note.fill('임시 메모');
        await city.selectOption('4');
        const draft = await dismiss('저장');
        assert.match(draft, /저장하지 않은 입력/);
        assert.doesNotMatch(draft, /기존 평가|메모|외부 링크/);
        await city.selectOption('5');
        assert.equal(await note.inputValue(), '임시 메모');
        await note.fill('');
        await click('링크 추가');
        await address.fill('https://example.org/draft');
        await city.selectOption('4');
        assert.match(await dismiss('저장'), /저장하지 않은 입력/);
        await city.selectOption('5');
        assert.equal(await address.inputValue(), 'https://example.org/draft');

        await start.fill('2022-01-01');
        await end.fill('2025-12-31');
        const year = dialog.locator('[data-year]');
        const day = days.first();
        await year.selectOption('2024');
        await day.selectOption('2024-02-29');
        await save();
        async function editFifth(expected) {
            await page.locator('.td-city[data-key="5"]').click();
            assert.equal(await dialog.locator('h4').innerText(), expected);
            const deletion = await dismiss('삭제');
            assert.match(deletion, /외부 링크/);
            assert.doesNotMatch(deletion, /평가|메모/);
            await click('도시 수정');
            await first.locator('.td-fold').click();
        }
        await editFifth('2024-02-29');
        await year.selectOption('2023');
        assert.equal(await day.inputValue(), '2024-02-29');
        assert.equal(await dialog.locator('[data-reset]').innerText(), '');
        await year.selectOption('2024');
        assert.equal(await day.inputValue(), '2024-02-29');
        await year.selectOption('2025');
        await save();
        await editFifth('2024-02-29');
        await year.selectOption('2025');
        await day.selectOption('2025-03-01');
        await city.selectOption('4');
        const combined = await dismiss('저장');
        assert.match(combined, /외부 링크/);
        assert.match(combined, /저장하지 않은 입력/);
        await city.selectOption('5');
        assert.equal(await day.inputValue(), '2025-03-01');
        await save();
        await editFifth('2025-03-01');
        await year.selectOption('2022');
        await day.selectOption('');
        await save();
        await editFifth('날짜 미지정');
    } finally {
        await browser.close();
    }
})();
