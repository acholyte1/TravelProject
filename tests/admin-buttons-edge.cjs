const assert = require('node:assert/strict');
const path = require('node:path');
const { chromium } = require('playwright');

const green = 'rgb(23, 111, 73)';
const clear = 'rgba(0, 0, 0, 0)';
const white = 'rgb(255, 255, 255)';
const red = 'rgb(185, 28, 28)';
const pale = 'rgb(231, 234, 220)';
const styles = {
    primary: [white, green, 'rgb(18, 90, 59)', green],
    secondary: [green, clear, pale, green],
    neutral: ['rgb(77, 87, 79)', clear, pale, 'rgb(156, 163, 157)'],
    danger: [red, clear, 'rgb(255, 240, 237)', red],
    name: [green, clear, clear, null],
    plain: [white, green, green, null],
};

(async () => {
    const browser = await chromium.launch({channel: 'msedge'});
    try {
        const page = await browser.newPage({baseURL: process.argv[2], viewport: {width: 1280, height: 900}});
        page.setDefaultTimeout(10000);
        const capture = async (name, selector) => {
            if (process.env.TRAVEL_STYLE_SCREENSHOTS) {
                await page.locator(selector).first().screenshot({
                    path: path.join(process.env.TRAVEL_STYLE_SCREENSHOTS, name + '.png'),
                });
            }
        };
        async function check(selector, kind) {
            const target = page.locator(selector).first();
            await target.scrollIntoViewIfNeeded();
            const [color, normal, hover, border] = styles[kind];
            for (const hovered of [false, true]) {
                if (hovered) await target.hover();
                else await page.mouse.move(0, 0);
                const actual = await target.evaluate(el => {
                    const s = getComputedStyle(el);
                    return [s.color, s.backgroundColor, s.borderTopWidth, s.borderTopColor,
                        s.padding, s.minHeight, s.textDecorationLine, el.matches(':hover')];
                });
                const expected = [color, hovered ? hover : normal, border ? '1px' : '0px',
                    border || color, border ? '11px 19px' : kind === 'name' ? '0px' : '12px 20px',
                    kind === 'name' ? '0px' : '44px', kind === 'name' ? 'underline' : 'none', hovered];
                assert.deepEqual(actual, expected, selector + ' hover=' + hovered);
            }
        }

        await page.goto('/trips/1');
        await check('[data-open="country"].admin-button--primary', 'primary');
        await check('[data-open="trip"]', 'secondary');
        await check('#td-toggle', 'neutral');
        await capture('detail', '.td-page');

        await page.goto('/trips');
        await check('#record-add', 'primary');
        await check('a.admin-button--secondary', 'secondary');
        await check('.record-name-button', 'name');
        await capture('list', 'main');
        await page.locator('.record-name-button').first().click();
        await check('#record-dialog .admin-button--primary', 'primary');
        await check('#record-dialog .admin-button--danger', 'danger');
        await capture('danger', '#record-dialog');
        await page.click('#record-dialog .admin-button--primary');
        await check('#record-dialog button[type=submit].admin-button--primary', 'primary');
        await check('#record-dialog button.admin-button--secondary', 'secondary');
        await capture('edit-dialog', '#record-dialog');
        await page.click('#record-dialog-close');
        await page.click('#record-add');
        await check('#record-dialog button[type=submit].admin-button--primary', 'primary');
        await capture('add-dialog', '#record-dialog');

        for (const [name, url] of [['add', '/trips/add'], ['edit', '/trips/1/edit']]) {
            await page.goto(url);
            await check('main form button[type=submit]', 'plain');
            await capture(name, 'main');
        }

        await page.goto('/countries');
        await page.locator('.record-name-button').first().click();
        await page.click('#country-tab-trips');
        await check('#country-panel-trips .record-name-button', 'name');
        await capture('linked', '#record-dialog');
        await page.click('#country-panel-trips .record-name-button');
        await check('#record-dialog .admin-button--danger', 'danger');
        console.log('Admin button styles passed in', browser.version());
    } finally {
        await browser.close();
    }
})();
