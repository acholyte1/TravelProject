function bindCityPeriod(parent) {
    const fields = parent.form.elements;
    const years = new Map();

    function renderDays(picker, start, end, value, year) {
        picker.replaceChildren(new Option('미입력', ''));
        const first = year && year > start.slice(0, 4) ? year + '-01-01' : start;
        const last = year && year < end.slice(0, 4) ? year + '-12-31' : end;
        if (value && (value < first || value > last)) {
            const outside = value < start || value > end;
            const current = new Option(value + (outside ? ' (기간 밖)' : ' (현재 선택)'), value);
            current.disabled = outside;
            picker.add(current);
        }
        const limit = Date.parse(last);
        for (let t = Date.parse(first); t <= limit; t += 86400000) {
            const day = new Date(t).toISOString().slice(0, 10);
            picker.add(new Option(day, day));
        }
        picker.value = value;
        validate(picker);
    }

    function validate(field) {
        const invalid = field.selectedOptions?.[0]?.disabled ||
            field.validity.rangeUnderflow || field.validity.rangeOverflow;
        field.setCustomValidity(invalid ? '선택한 국가 방문 기간 안에서 날짜를 입력해 주세요.' : '');
    }

    function refresh() {
        let option = parent.selectedOptions[0];
        if (option?.value === 'auto') {
            const visits = [...parent.options].filter(item => item.dataset.start !== undefined);
            option = visits.length === 1 ? visits[0] : null;
        }
        const bound = day => day && day !== '9999-12-31' ? day : '';
        const start = bound(option?.dataset.start), end = bound(option?.dataset.end);
        const bounded = start && end && start <= end;
        for (const name of ['location_in', 'location_out']) {
            years.get(name)?.remove();
            years.delete(name);
            const old = fields[name];
            const field = document.createElement(bounded ? 'select' : 'input');
            for (const attr of ['name', 'id', 'form', 'aria-label']) {
                if (old.hasAttribute(attr)) field.setAttribute(attr, old.getAttribute(attr));
            }
            field.oninput = old.oninput;
            field.addEventListener('input', () => validate(field));
            old.replaceWith(field);
            if (!bounded) {
                field.type = 'date';
                field.min = start;
                field.max = end;
                field.value = old.value;
                validate(field);
                continue;
            }
            let year;
            if (+end.slice(0, 4) - +start.slice(0, 4) > 2) {
                year = document.createElement('select');
                year.setAttribute('aria-label', name === 'location_in' ? '도착 연도' : '출발 연도');
                for (let y = +start.slice(0, 4); y <= +end.slice(0, 4); y++) {
                    year.add(new Option(y, String(y).padStart(4, '0')));
                }
                year.value = (old.value >= start && old.value <= end ? old.value : start).slice(0, 4);
                year.onchange = () => renderDays(field, start, end, field.value, year.value);
                field.before(year);
                years.set(name, year);
            }
            renderDays(field, start, end, old.value, year?.value);
        }
    }
    parent.addEventListener('change', refresh);
    refresh();
}
