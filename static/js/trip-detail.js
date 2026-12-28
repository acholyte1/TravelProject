(() => {
    const page = document.querySelector('.td-page');
    const dialog = page.querySelector('dialog');
    const content = dialog.querySelector('#td-content');
    const alert = dialog.querySelector('[role=alert]');
    const cards = [...page.querySelectorAll('details')];
    const toggle = page.querySelector('#td-toggle');
    const options = JSON.parse(page.querySelector('#td-options').textContent);
    const status = page.querySelector('[role=status]');
    const savedKey = 'saved:' + location.pathname;
    let saving = false;

    try {
        const saved = sessionStorage.getItem(savedKey);
        if (saved) {
            status.textContent = saved === 'deleted' ? '방문 기록을 삭제했습니다.' : '변경 사항을 저장했습니다.';
            status.hidden = false;
            sessionStorage.removeItem(savedKey);
        }
    } catch { /* Storage may be disabled. */ }

    cards.forEach(card => card.addEventListener('toggle', () => {
        toggle.textContent = cards.every(c => c.open) ? '모두 접기' : '모두 펼치기';
    }));
    toggle?.addEventListener('click', () => {
        const expand = cards.some(c => !c.open);
        cards.forEach(card => { card.open = expand; });
    });

    const order = page.querySelector('#td-order');
    const editOrder = page.querySelector('#td-order-edit');
    const saveOrder = order.querySelector('#td-order-save');
    const cancelOrder = order.querySelector('#td-order-cancel');
    const orderError = order.querySelector('[role=alert]');
    const paths = [...page.querySelectorAll('.td-path')].map(path => ({
        path, original: [...path.children]
    }));
    function readGroups() {
        const groups = [];
        page.querySelectorAll('.td-stop[data-group]').forEach(stop => {
            (groups[stop.dataset.group] ??= []).push(Number(stop.querySelector('.td-city').dataset.key));
        });
        return groups;
    }
    const initialOrder = JSON.stringify(readGroups());
    function refreshMoves() {
        page.querySelectorAll('.td-stop[data-group]').forEach(stop => {
            const [up, down] = stop.querySelectorAll('.td-moves button');
            up.disabled = saving || stop.previousElementSibling?.dataset.group !== stop.dataset.group;
            down.disabled = saving || stop.nextElementSibling?.dataset.group !== stop.dataset.group;
        });
        saveOrder.disabled = saving || JSON.stringify(readGroups()) === initialOrder;
        cancelOrder.disabled = saving;
    }
    function setEditing(active) {
        page.classList.toggle('td-ordering', active);
        order.hidden = !active;
        orderError.hidden = true;
        page.querySelectorAll('.td-city').forEach(button => { button.disabled = active; });
        refreshMoves();
    }
    editOrder.onclick = () => setEditing(true);
    cancelOrder.onclick = () => {
        paths.forEach(({path, original}) => path.replaceChildren(...original));
        setEditing(false);
        editOrder.focus();
    };
    page.querySelectorAll('.td-stop[data-group]').forEach(stop => {
        const [up, down] = stop.querySelectorAll('.td-moves button');
        up.onclick = () => {
            stop.previousElementSibling.before(stop);
            refreshMoves();
            (up.disabled ? down : up).focus();
        };
        down.onclick = () => {
            stop.nextElementSibling.after(stop);
            refreshMoves();
            (down.disabled ? up : down).focus();
        };
    });
    saveOrder.onclick = async () => {
        saving = true;
        refreshMoves();
        orderError.hidden = true;
        let message;
        try {
            const response = await fetch(order.dataset.url, {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({version: order.dataset.version, groups: readGroups()})
            });
            const result = await response.json();
            message = result.error;
            if (!response.ok || result.saved !== true) throw new Error();
            try { sessionStorage.setItem(savedKey, 'saved'); } catch {}
            location.reload();
        } catch {
            orderError.textContent = message ||
                '저장 결과를 확인할 수 없습니다. 새로고침 후 확인해 주세요.';
            orderError.hidden = false;
            saving = false;
            refreshMoves();
        }
    };

    const ratingStatus = page.querySelector('#td-rating-status');
    let ratingStatusTimer;
    function notifyRating(message, failed = false) {
        clearTimeout(ratingStatusTimer);
        ratingStatus.textContent = message;
        ratingStatus.classList.toggle('td-rating-error', failed);
        ratingStatus.hidden = false;
        ratingStatusTimer = setTimeout(() => { ratingStatus.hidden = true; }, failed ? 9000 : 4500);
    }

    page.querySelectorAll('.td-rating').forEach(form => {
        const select = form.elements.score;
        const saveButton = form.querySelector('[value="save"]');
        const cancelButton = form.querySelector('[value="cancel"]');
        let pending = false;
        const applyScore = score => {
            form.dataset.savedScore = score;
            select.value = score;
            saveButton.textContent = score ? '평가 수정' : '평가 등록';
            cancelButton.hidden = !score;
            const open = form.dataset.ratingKind === 'country' ? 'country' : 'city';
            page.querySelectorAll('[data-open="' + open + '"][data-key]').forEach(button => {
                if (button.dataset.key === form.dataset.ratingKey) button.dataset.score = score;
            });
        };

        form.addEventListener('submit', async event => {
            event.preventDefault();
            if (pending) return;
            const action = event.submitter?.value || 'save';
            if (action === 'save' && !form.reportValidity()) return;
            const body = new FormData(form);
            body.set('action', action);
            const expected = action === 'cancel' ? null : Number(body.get('score'));
            pending = true;
            select.disabled = saveButton.disabled = cancelButton.disabled = true;
            try {
                const response = await fetch(form.getAttribute('action'), {
                    method: 'POST', body, headers: {'X-Trip-Detail': '1'}, redirect: 'error'
                });
                const type = response.headers.get('Content-Type') || '';
                const result = /^application\/json(?:\s*;|$)/i.test(type)
                    ? await response.json().catch(() => null) : null;
                if (response.ok && result?.saved === true && result.score === expected) {
                    applyScore(result.score === null ? '' : String(result.score));
                    notifyRating(action === 'cancel' ? '평가를 취소했습니다.' : '평가를 저장했습니다.');
                } else {
                    applyScore(form.dataset.savedScore);
                    const message = response.status === 400 ? '평가 입력값을 확인해 주세요.'
                        : response.status === 404 ? '방문 기록을 찾을 수 없습니다. 새로고침해 주세요.'
                        : response.status === 409 ? '방문 정보가 변경되었거나 저장 충돌이 발생했습니다. 새로고침해 주세요.'
                        : '평가 저장 결과를 확인하지 못했습니다. 새로고침해 주세요.';
                    notifyRating(message, true);
                }
            } catch {
                applyScore(form.dataset.savedScore);
                notifyRating('평가 저장 결과를 확인하지 못했습니다. 새로고침 후 확인해 주세요.', true);
            } finally {
                pending = false;
                select.disabled = saveButton.disabled = cancelButton.disabled = false;
            }
        });
    });

    function show(title, cityDetail = false) {
        dialog.querySelector('#td-close').hidden = cityDetail;
        dialog.querySelector('h2').textContent = title;
        alert.hidden = true;
        if (!dialog.open) dialog.showModal();
        content.querySelector('select, input, button:not(.admin-button--danger)')?.focus();
    }

    function visitActions(kind, data, label) {
        const row = document.createElement('div');
        row.className = 'record-dialog-actions td-visit-actions';
        const remove = document.createElement('button');
        remove.type = 'button';
        remove.className = 'admin-button admin-button--danger';
        remove.textContent = '삭제';
        remove.onclick = () => {
            const period = (data.start || '미입력') + ' – ' + (data.end || '미입력');
            const deleted = [];
            if (data.score) deleted.push('기존 평가(' + data.score + '점)');
            if (data.memo) deleted.push('메모');
            if (JSON.parse(data.urls || '[]').length) deleted.push('외부 링크');
            const warning = deleted.length ? ' ' + deleted.join(', ') + ' 항목도 함께 삭제됩니다.' : '';
            if (!window.confirm(label + ' (' + period + ') 방문 기록을 삭제하시겠습니까?' + warning + ' 삭제 후 복구할 수 없습니다.')) return;
            const body = new FormData();
            if (data.score) body.set('confirmed_score', data.score);
            if (data.version) body.set('visit_version', data.version);
            body.set('kind', kind);
            body.set('visit_id', data.key);
            submitVisit(dialog.dataset.deleteUrl, body, true);
        };
        row.append(remove);
        return row;
    }

    const platformNames = {blog: '블로그', instagram: '인스타그램', youtube: '유튜브', map: '지도', other: '기타'};
    const undated = '날짜 미지정';

    function platformLabel(element, platform) {
        element.dataset.kind = platform;
        element.textContent = platformNames[platform] || '기타';
    }

    function visitNotes(data) {
        const notes = document.createElement('div');
        notes.className = 'td-notes td-scroll';
        renderNotes(notes, JSON.parse(data.urls), data);
        return notes;
    }

    function renderNotes(notes, links, data) {
        function add(parent, tag, text, className = '') {
            const el = document.createElement(tag);
            el.className = className;
            if (text) el.textContent = text;
            parent.append(el);
            return el;
        }
        let heading;
        if (data) {
            add(notes, 'h3', '메모');
            add(notes, 'p', data.memo || '등록된 메모가 없습니다.', data.memo ? '' : 'td-muted');
            heading = add(notes, 'h3', '외부 링크', 'td-divider');
        }
        let group, count = 0;
        for (const item of links) {
            let url;
            try { url = new URL(item.url); } catch { continue; }
            if (!['http:', 'https:'].includes(url.protocol)) continue;
            const day = item.visit_date || undated;
            if (data && group !== day) {
                add(notes, 'h4', day);
                group = day;
            }
            const link = add(notes, 'a', '', 'td-external');
            Object.assign(link, {href: url.href, target: '_blank', rel: 'noopener noreferrer', title: item.url});
            platformLabel(add(link, 'span', '', 'td-platform'), item.platform);
            const name = add(link, 'span');
            add(name, 'strong', item.title || url.hostname);
            if (item.title) add(name, 'small', url.hostname, 'td-muted');
            add(link, 'span', '↗').setAttribute('aria-label', '새 탭에서 열기');
            count++;
        }
        if (heading) add(heading, 'span', ' ' + count + '건');
        if (!count) add(notes, 'p', '등록된 외부 링크가 없습니다.', 'td-muted');
    }

    function setupNotes(form, select, data) {
        const notes = form.querySelector('.td-notes');
        const list = notes.querySelector('[data-links]');
        const start = form.elements.location_in;
        const end = form.elements.location_out;
        const rows = () => [...list.children];
        const date = row => select ? row.querySelector('[data-date]').value : '';
        let serial = 0;
        if (select) form.elements.memo.value = data.memo || '';
        if (select) select.onchange = () => {
            notes.disabled = Boolean(data.key && select.value !== data.value);
            form.querySelector('[data-change-hint]').hidden = !notes.disabled;
            refresh();
        };

        function updateDates(row) {
            const picker = row.querySelector('[data-date]');
            const wanted = row.dataset.wanted;
            const from = form.elements.location_in.value, to = form.elements.location_out.value;
            picker.replaceChildren(new Option(undated, ''));
            const year = row.querySelector('[data-year]');
            year?.remove();
            if (from && to && from <= to && to.length === 10 && from.length === 10) {
                // Split unusually long visits by year to bound the number of daily options.
                let first = from, last = to;
                if (+to.slice(0, 4) - +from.slice(0, 4) > 2) {
                    const years = document.createElement('select');
                    years.dataset.year = '';
                    years.setAttribute('aria-label', '방문 연도');
                    for (let y = +from.slice(0, 4); y <= +to.slice(0, 4); y++) years.add(new Option(y, y));
                    const selected = wanted >= from && wanted <= to ? wanted.slice(0, 4) : from.slice(0, 4);
                    years.value = row.dataset.browseYear || selected;
                    if (!years.value) years.value = selected;
                    const y = years.value;
                    if (y !== from.slice(0, 4)) first = y + '-01-01';
                    if (y !== to.slice(0, 4)) last = y + '-12-31';
                    years.onchange = () => {
                        row.dataset.browseYear = years.value;
                        updateDates(row);
                        row.querySelector('[data-year]').focus();
                    };
                    picker.parentElement.before(years);
                    // Browsing another year must leave the selected day available for submission.
                    if (wanted >= from && wanted <= to && wanted.slice(0, 4) !== y) {
                        picker.add(new Option(wanted + ' (현재 선택)', wanted));
                    }
                } else delete row.dataset.browseYear;
                for (let t = Date.parse(first); t <= Date.parse(last); t += 86400000) {
                    const day = new Date(t).toISOString().slice(0, 10);
                    picker.add(new Option(day, day));
                }
            }
            picker.value = wanted;
            if (!picker.value) picker.value = '';
        }

        function summarize(row) {
            const platform = row.querySelector('[data-platform]').value;
            platformLabel(row.querySelector('.td-platform'), platform);
            if (select) row.querySelector('[data-day]').textContent = date(row) || undated;
            let host = '';
            try { host = new URL(row.querySelector('[data-url-input]').value).hostname; } catch {}
            row.querySelector('strong').textContent = row.querySelector('[data-title]').value.trim() || host || '새 링크';
        }

        function refresh() {
            // Stable sort keeps manual moves within a day and places undated links last.
            const items = rows().sort((a, b) => {
                const left = date(a), right = date(b);
                return left && right ? left.localeCompare(right) : right.length - left.length;
            });
            items.forEach((row, i) => {
                if (list.children[i] !== row) list.insertBefore(row, list.children[i]);
                summarize(row);
                row.querySelector('[data-up]').disabled = !i || date(items[i - 1]) !== date(row);
                row.querySelector('[data-down]').disabled = !items[i + 1] || date(items[i + 1]) !== date(row);
            });
            notes.querySelector('[data-count]').textContent = items.length + '건';
            if (!select) return;
            const reset = items.filter(row => row.dataset.wanted && !date(row)).length;
            form.querySelector('[data-reset]').textContent = !notes.disabled && reset
                ? '저장 시 방문 기간을 벗어난 링크 ' + reset + '건이 날짜 미지정으로 변경됩니다.' : '';
        }

        function add(item = {}) {
            const row = page.querySelector('#td-link').content.firstElementChild.cloneNode(true);
            const fold = row.querySelector('.td-fold');
            const fields = row.querySelector('[data-fields]');
            fields.id = 'td-fields-' + (++serial);
            fold.setAttribute('aria-controls', fields.id);
            function expand(open) {
                fields.hidden = !open;
                fold.setAttribute('aria-expanded', String(open));
            }
            fold.onclick = () => expand(fields.hidden);
            row.addEventListener('invalid', () => expand(true), true);
            expand(!item.id);
            if (item.id) row.dataset.id = item.id;
            row.dataset.wanted = item.visit_date || '';
            if (!select) {
                row.querySelector('[data-day]').remove();
                row.querySelector('[data-date]').closest('.td-pair > div').remove();
            } else updateDates(row);
            if (select) row.querySelector('[data-date]').onchange = event => {
                row.dataset.wanted = event.target.value;
                if (row.dataset.browseYear) updateDates(row);
                refresh();
                event.target.focus();
            };
            row.querySelector('[data-title]').value = item.title || '';
            row.querySelector('[data-url-input]').value = item.url || '';
            row.querySelector('[data-platform]').value = item.platform || 'other';
            row.oninput = () => summarize(row);
            row.querySelector('[data-up]').onclick = () => { row.previousElementSibling.before(row); refresh(); fold.focus(); };
            row.querySelector('[data-down]').onclick = () => { row.nextElementSibling.after(row); refresh(); fold.focus(); };
            row.querySelector('[data-remove]').onclick = () => {
                row.remove();
                refresh();
                notes.querySelector('[data-add-link]').focus();
            };
            list.append(row);
            return row;
        }
        if (select) start.oninput = end.oninput = () => {
            rows().forEach(row => { delete row.dataset.browseYear; updateDates(row); });
            refresh();
        };
        (select ? JSON.parse(data.urls || '[]') : data.links).forEach(add);
        refresh();
        notes.querySelector('[data-add-link]').onclick = () => {
            const row = add();
            refresh();
            row.querySelector('[data-title]').focus();
        };
        function serializeLinks() {
            return JSON.stringify(rows().map(row => ({
                id: row.dataset.id ? Number(row.dataset.id) : null,
                ...(select ? {visit_date: date(row) || null} : {}),
                title: row.querySelector('[data-title]').value,
                url: row.querySelector('[data-url-input]').value,
                platform: row.querySelector('[data-platform]').value
            })));
        }
        if (!select) return serializeLinks;
        const initialMemo = form.elements.memo.value;
        const initialLinks = serializeLinks();
        form.onformdata = event => {
            const links = serializeLinks();
            if (!notes.disabled) {
                event.formData.set('urls', links);
            } else if (form.elements.memo.value !== initialMemo || links !== initialLinks) {
                // Send only a flag so the server can combine both warnings in one confirmation.
                event.formData.set('discard_draft', '1');
            }
        };
    }

    function edit(kind, data) {
        content.replaceChildren(page.querySelector('#td-' + kind).content.cloneNode(true));
        const form = content.querySelector('form');
        if (kind === 'trip') {
            form.querySelector('[data-record-view]').onclick = () => dialog.close();
            show('여행 수정');
            return;
        }
        const city = kind === 'location';
        const select = form.querySelector('select');
        if (city) {
            const visits = page.querySelectorAll('[data-url][data-country="' + data.country + '"]');
            form.setAttribute('action', visits[0].dataset.url);
            if (visits.length > 1 && !form.elements.trip_country_id) {
                const hint = document.createElement('p');
                hint.textContent = '같은 국가를 여러 번 방문했습니다. 도착일과 출발일이 모두 한 방문 기간에 속하면 해당 회차에 표시됩니다. 그 외에는 회차 미확정으로 표시됩니다.';
                form.querySelector('.td-scroll').prepend(hint);
            }
            for (const item of options) {
                if (String(item.country_id) === data.country) {
                    select.add(new Option(item.location_name, item.location_id));
                }
            }
            if (select.length === 1) {
                select.options[0].text = '이 국가에 등록된 도시가 없습니다.';
                form.querySelector('button.admin-button--primary').disabled = true;
            }
        }
        const fields = {action: data.key ? 'edit' : 'add'};
        if (data.key) {
            if (city) fields.visit_version = data.version;
            fields['trip_' + kind + '_id'] = data.key;
            if (!city) {
                const original = page.querySelector('[data-open="country"][data-key="' + data.key + '"]');
                if (original) {
                    const actions = visitActions(kind, original.dataset, original.dataset.countryName);
                    actions.append(form.querySelector('button'));
                    form.append(actions);
                }
            }
        }
        if (data.value) {
            select.value = data.value;
            form.elements[city ? 'location_in' : 'in_date'].value = data.start;
            form.elements[city ? 'location_out' : 'out_date'].value = data.end;
        }
        if (form.elements.visit_purpose) form.elements.visit_purpose.value = data.purpose || '';
        if (form.elements.trip_country_id && city) {
            const parent = form.elements.trip_country_id;
            for (const opt of [...parent.options]) if (opt.dataset.country && opt.dataset.country !== data.country) opt.remove();
            parent.value = data.parentId || '';
            bindCityPeriod(parent);
        }
        if (city) setupNotes(form, select, data);
        for (const [name, value] of Object.entries(fields)) {
            const input = document.createElement('input');
            Object.assign(input, {type: 'hidden', name, value});
            form.append(input);
        }
        show((city ? data.countryName + ' · 도시' : '방문 국가') + (data.key ? ' 수정' : ' 추가'));
    }

    page.querySelectorAll('[data-open]').forEach(button => {
        button.onclick = () => {
            const data = button.dataset;
            if (data.open !== 'city') return edit(data.open, data);
            const dates = document.createElement('p');
            dates.textContent = '도착일 ' + (data.start || '미입력') + ' · 출발일 ' + (data.end || '미입력');
            const title = data.countryName + ' · ' + button.querySelector('strong').textContent;
            const actions = visitActions('location', data, title);
            const close = document.createElement('button');
            close.className = 'admin-button admin-button--neutral';
            close.textContent = '닫기';
            close.onclick = () => dialog.close();
            actions.append(close);
            content.replaceChildren(dates, visitNotes(data), actions);
            if (data.editable === '1') {
                const change = document.createElement('button');
                change.className = 'admin-button admin-button--primary';
                change.textContent = '도시 수정';
                change.onclick = () => edit('location', data);
                actions.append(change);
            }
            show(title, true);
        };
    });

    const retry = page.querySelector('[data-retry]');
    if (retry) {
        edit('country', retry.dataset);
        alert.textContent = page.querySelector(':scope > [role=alert]').textContent;
        alert.hidden = false;
        alert.focus();
    }

    const panel = page.querySelector('.td-trip-links');
    if (panel) {
        let links;
        try { links = JSON.parse(panel.dataset.urls); } catch { /* Leave editing disabled. */ }
        const manage = panel.querySelector('button');
        if (Array.isArray(links) && String(links.length) === panel.dataset.size && panel.dataset.linksVersion &&
            links.every(item => Number.isInteger(item?.id) && typeof item.url === 'string')) {
            renderNotes(panel.querySelector('[data-preview]'), links);
            manage.onclick = () => {
                // Initialize off-screen. A failed setup must never submit an empty collection.
                const form = page.querySelector('#td-trip-links').content.firstElementChild.cloneNode(true);
                const serialize = setupNotes(form, null, {links});
                if (JSON.parse(serialize()).length !== links.length) return;
                form.querySelector('[data-cancel]').onclick = () => dialog.close();
                form.onsubmit = event => {
                    event.preventDefault();
                    event.stopPropagation();
                    const urls = serialize();
                    if (links.length && urls === '[]' && !window.confirm('이 여행의 링크를 모두 삭제할까요?')) return;
                    const body = new FormData();
                    body.set('trip_urls_version', panel.dataset.linksVersion);
                    body.set('urls', urls);
                    submitVisit(form.action, body, false);
                };
                content.replaceChildren(form);
                show('여행 링크 관리');
            };
            manage.disabled = false;
        } else {
            panel.querySelector('[data-preview]').textContent = '링크를 불러오지 못했습니다. 새로고침해 주세요.';
        }
    }
    dialog.querySelector('#td-close').onclick = () => dialog.close();
    dialog.oncancel = event => { if (saving) event.preventDefault(); };
    dialog.onsubmit = event => {
        event.preventDefault();
        submitVisit(event.target.getAttribute('action'), new FormData(event.target), false);
    };

    async function submitVisit(url, body, deleting) {
        if (saving) return;
        const operation = deleting ? '삭제' : '저장';
        saving = true;
        alert.hidden = true;
        // Snapshot only enabled controls, preserving fieldset and link ordering restrictions.
        const controls = dialog.querySelectorAll('button:enabled, select:enabled, input:enabled, textarea:enabled');
        controls.forEach(control => { control.disabled = true; });
        function unlock() {
            controls.forEach(control => { control.disabled = false; });
            saving = false;
        }
        try {
            const response = await fetch(url, {
                method: 'POST', body, headers: {'X-Trip-Detail': '1'}
            });
            const type = response.headers.get('Content-Type') || '';
            const result = /^application\/json(?:\s*;|$)/i.test(type)
                ? await response.json().catch(() => null) : null;
            if (response.ok && (deleting ? result?.deleted : result?.saved)) {
                status.textContent = operation + '했습니다.';
                status.hidden = false;
                try { sessionStorage.setItem(savedKey, deleting ? 'deleted' : 'saved'); } catch {}
                location.replace(location.pathname);
                return;
            }
            if (!deleting && response.status === 409 && Array.isArray(result?.review_candidates)) {
                unlock();
                let choices = JSON.parse(body.get('review_choices') || '{}');
                for (const item of result.review_candidates) {
                    const answer = window.prompt(item.name + ': ' + item.life_name + ' / ' + item.ordinary_name + (item.can_duplicate === false ? '\n기간 불일치: 2 = 독립 방문 (취소하면 저장하지 않음)' : (Array.isArray(item.duplicate_years) && item.duplicate_years.length === 0 ? '\n공통 관측 연도 없음: 중복 확정해도 집계 수치 변경 없음' : '') + '\n1 = 중복 방문, 2 = 독립 방문 (취소하면 저장하지 않음)'));
                    if (!(item.can_duplicate === false ? ['2'] : ['1', '2']).includes(answer)) return;
                    choices[item.other_id] = answer === '1' ? 'confirmed_duplicate' : 'confirmed_independent';
                }
                body.set('review_choices', JSON.stringify(choices));
                return submitVisit(url, body, false);
            }
            if (!deleting && response.status === 409 && (result?.confirm_score || result?.confirm_change)) {
                unlock();
                if (window.confirm(result.message)) {
                    if (result.confirm_change) body.set('confirmed_change', result.confirm_change);
                    else body.set('confirmed_score', result.confirm_score);
                    return submitVisit(url, body, false);
                }
                return;
            }
            if (typeof result?.error === 'string' && result.error) {
                alert.textContent = result.error;
            } else if (response.status === 413) {
                alert.textContent = '저장할 데이터가 너무 큽니다. 내용을 줄여 주세요.';
            } else if (response.status === 404) {
                alert.textContent = '여행 또는 방문 기록을 찾을 수 없습니다. 새로고침해 주세요.';
            } else if (response.status >= 500) {
                alert.textContent = '서버 오류로 ' + operation + ' 결과를 확인하지 못했습니다. 새로고침해 주세요.';
            } else {
                alert.textContent = operation + ' 결과를 확인하지 못했습니다. (HTTP ' + response.status + ') 새로고침해 주세요.';
            }
        } catch {
            alert.textContent = operation + ' 결과를 확인하지 못했습니다. 새로고침 후 기록을 확인해 주세요.';
        }
        unlock();
        alert.hidden = false;
        alert.focus();
    }
})();
