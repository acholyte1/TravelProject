const assert = require('node:assert/strict');
const {chromium} = require('playwright');

(async () => {
    const browser = await chromium.launch({channel: 'msedge'});
    try {
        const page = await browser.newPage();
        const errors = [];
        page.on('pageerror', error => errors.push(error.message));
        page.setDefaultTimeout(3000);
        await page.setContent(`<form id="city"><select name="trip_country_id">
            <option value="1" data-start="2026-01-31" data-end="2026-02-01">1</option>
            <option value="2" data-start="2026-02-02" data-end="2026-02-02">2</option>
            <option value="">미확정</option></select>
            <input type="date" name="location_in" value="2026-02-01"></form>
            <input type="date" name="location_out" form="city">`);
        await page.addScriptTag({path: 'static/js/city-period.js'});
        await page.evaluate(() => {
            bindCityPeriod(document.querySelector('select'));
            document.forms.city.elements.location_in.oninput = () => document.title = 'updated';
        });
        const parent = page.locator('[name=trip_country_id]');
        const start = page.locator('[name=location_in]');
        const end = page.locator('[name=location_out]');
        assert.deepEqual(await start.locator('option').allTextContents(), ['미입력','2026-01-31','2026-02-01']);
        assert.equal(await start.inputValue(), '2026-02-01');
        await parent.selectOption('2');
        assert.equal(await start.evaluate(el => el.checkValidity()), false);
        await start.selectOption('2026-02-02');
        await end.selectOption('2026-02-02');
        assert.equal(await page.title(), 'updated');
        assert.equal(await page.evaluate(() => document.forms.city.checkValidity()), true);
        assert.deepEqual(await page.evaluate(() => [...new FormData(document.forms.city).values()]),
            ['2','2026-02-02','2026-02-02']);
        await parent.selectOption('');
        assert.equal(await start.getAttribute('type'), 'date');
        assert.equal(await end.inputValue(), '2026-02-02');
        assert.deepEqual(page.viewportSize(), {width: 1280, height: 720});
        await page.close();
        assert.deepEqual(errors, [], 'pageerror: ' + errors.join(' | '));
        console.log("EDGE_OK 1280");
    } finally {
        await browser.close();
    }
})();
