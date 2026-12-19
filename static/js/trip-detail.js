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
            const warning = data.score ? ' 기존 평가(' + data.score + '점)도 함께 삭제됩니다.' : '';
            if (!window.confirm(label + ' (' + period + ') 방문 기록을 삭제하시겠습니까?' + warning + ' 삭제 후 복구할 수 없습니다.')) return;
            const body = new FormData();
            if (data.score) body.set('confirmed_score', data.score);
            body.set('kind', kind);
            body.set('visit_id', data.key);
            submitVisit(dialog.dataset.deleteUrl, body, true);
        };
        row.append(remove);
        return row;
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
            if (visits.length > 1) {
                const hint = document.createElement('p');
                hint.textContent = '같은 국가를 여러 번 방문했습니다. 도착일과 출발일이 모두 한 방문 기간에 속하면 해당 회차에 표시됩니다. 그 외에는 회차 미확정으로 표시됩니다.';
                form.prepend(hint);
            }
            for (const item of options) {
                if (String(item.country_id) === data.country) {
                    select.add(new Option(item.location_name, item.location_id));
                }
            }
            if (select.length === 1) {
                select.options[0].text = '이 국가에 등록된 도시가 없습니다.';
                form.querySelector('button').disabled = true;
            }
        }
        const fields = {action: data.key ? 'edit' : 'add'};
        if (data.key) {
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
            content.replaceChildren(dates, actions);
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
        const buttons = dialog.querySelectorAll('button:enabled');
        buttons.forEach(button => { button.disabled = true; });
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
            if (!deleting && response.status === 409 && result?.confirm_score) {
                saving = false;
                buttons.forEach(button => { button.disabled = false; });
                if (window.confirm(result.message)) {
                    body.set('confirmed_score', result.confirm_score);
                    return submitVisit(url, body, false);
                }
                return;
            }
            if (typeof result?.error === 'string' && result.error) {
                alert.textContent = result.error;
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
        saving = false;
        buttons.forEach(button => { button.disabled = false; });
        alert.hidden = false;
        alert.focus();
    }
})();
