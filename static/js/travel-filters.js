function createTravelFilters(reload, {initial = {}, optionsUrl = "/api/travel/options", onToggle} = {}) {
    const byId = id => document.getElementById(id);
    const panel = byId("panel");
    const toggle = byId("toggle");
    const message = byId("change-message");
    const selected = {
        trip: new Set(initial.trip_id),
        country: new Set(initial.country_id),
        location: new Set(initial.location_id),
    };
    const groups = Array.from(panel.querySelectorAll(".picker"), root => ({
        root, key: root.dataset.key,
        label: root.querySelector(".picker-label").textContent,
        trigger: root.querySelector(".picker-trigger"),
        menu: root.querySelector(".picker-menu"),
        search: root.querySelector("input"),
        choices: root.querySelector(".choices"),
        clear: root.querySelector(".mini-actions button"),
    }));
    let data;
    let open = null;
    let optionsGeneration = 0;

    function closeMenu(focus = false) {
        if (!open) return;
        open.menu.hidden = true;
        open.trigger.setAttribute("aria-expanded", "false");
        open.root.querySelector(".picker-arrow").textContent = "▾";
        if (focus) open.trigger.focus();
        open = null;
    }

    function togglePanel() {
        closeMenu();
        panel.hidden = !panel.hidden;
        toggle.setAttribute("aria-expanded", String(!panel.hidden));
        byId("arrow").textContent = panel.hidden ? "▾" : "▴";
        if (panel.hidden) toggle.focus();
        onToggle?.();
    }

    function matchesCountry(city) {
        return !selected.country.size || city.parents.some(id => selected.country.has(id));
    }

    function drawChoices(group) {
        const {key, search, choices} = group;
        const query = search.value.trim().toLowerCase();
        const visited = key !== "trip" && selected.trip.size
            ? new Set(data[key + "_visits"].filter(v => selected.trip.has(v.trip_id) &&
                (!v.country_id || !selected.country.size || selected.country.has(v.country_id))).map(v => v.id))
            : null;
        const fragment = document.createDocumentFragment();
        for (const item of data[key]) {
            const checked = selected[key].has(item.id);
            if (key === "location" && !matchesCountry(item)) continue;
            if (visited && !visited.has(item.id) && !checked) continue;
            if (!item.search.includes(query)) continue;
            const label = document.createElement("label");
            const box = document.createElement("input");
            box.type = "checkbox";
            box.value = item.id;
            box.checked = checked;
            label.append(box, item.title);
            if (visited && !visited.has(item.id)) {
                label.className = "muted";
                label.append(" (선택 여행 외)");
            }
            fragment.append(label);
        }
        choices.replaceChildren(fragment.childElementCount ? fragment : "선택 가능한 항목 없음");
    }

    function update() {
        const summary = byId("summary");
        summary.replaceChildren();
        function tag(text) {
            const span = document.createElement("span");
            span.className = "tag";
            span.textContent = text;
            summary.append(span);
        }
        for (const {key, label, root, trigger, clear} of groups) {
            const items = data[key].filter(item => selected[key].has(item.id));
            const count = selected[key].size;
            if (count) tag(label + " " + count);
            clear.disabled = !count;
            trigger.title = items.map(item => item.title).join(", ");
            root.querySelector(".selection-count").textContent = count ? count + "개" : "";
            root.querySelector(".selection-label").textContent = count
                ? (items.slice(0, 2).map(item => item.name).join(" · ") || "목록에 없는 선택") + (count > 2 ? " 외 " + (count - 2) + "개" : "")
                : "전체 " + label;
        }
        if (!summary.childElementCount) summary.textContent = "상세 필터 없음";
        if (byId("aggregate")) byId("aggregate").hidden = !selected.trip.size;
    }

    function change(key) {
        message.textContent = "";
        if (key === "country" && selected.country.size) {
            let removed = 0;
            for (const city of data.location) {
                if (!matchesCountry(city) && selected.location.delete(city.id)) removed++;
            }
            if (removed) message.textContent = "국가 선택 변경으로 도시 " + removed + "개가 선택 해제되었습니다.";
        }
        update();
        reload();
    }

    for (const group of groups) {
        const {key, root, trigger, menu, search, choices, clear} = group;
        trigger.onclick = () => {
            const closing = open === group;
            closeMenu();
            if (closing) return;
            open = group;
            menu.hidden = false;
            trigger.setAttribute("aria-expanded", "true");
            root.querySelector(".picker-arrow").textContent = "▴";
            search.value = "";
            drawChoices(group);
            choices.scrollTop = 0;
            search.focus();
        };
        search.oninput = () => drawChoices(group);
        choices.onchange = ({target}) => {
            const id = Number(target.value);
            if (target.checked) selected[key].add(id);
            else selected[key].delete(id);
            if (!target.checked && target.parentElement.classList.contains("muted")) drawChoices(group);
            change(key);
        };
        clear.onclick = () => {
            selected[key].clear();
            drawChoices(group);
            change(key);
        };
        clear.nextElementSibling.onclick = () => closeMenu(true);
    }

    toggle.onclick = byId("collapse").onclick = togglePanel;
    function closeOutside(event) {
        if (open && !open.root.contains(event.target)) closeMenu();
    }
    // Closing on pointerdown would move the next mobile trigger before click.
    document.addEventListener("click", closeOutside);
    document.addEventListener("keyup", event => {
        if (event.key === "Tab") closeOutside(event);
    });
    document.addEventListener("keydown", event => {
        if (event.key === "Escape" && open) {
            event.preventDefault();
            closeMenu(true);
        }
    });

    async function initialize() {
        const generation = ++optionsGeneration;
        try {
            const response = await fetch(optionsUrl);
            if (!response.ok) throw new Error();
            const incoming = await response.json();
            if (generation !== optionsGeneration) return;
            data = incoming;
            const parents = new Map(data.country.map(c => [c.id, c]));
            const recorded = new Map();
            for (const visit of data.location_visits) {
                if (!visit.country_id) continue;
                if (!recorded.has(visit.id)) recorded.set(visit.id, new Set());
                recorded.get(visit.id).add(visit.country_id);
            }
            for (const {key, trigger} of groups) {
                for (const item of data[key]) {
                    item.parents = recorded.has(item.id) && key === "location"
                        ? [...recorded.get(item.id)] : [item.country_id];
                    const countries = item.parents.map(id => parents.get(id)).filter(Boolean);
                    const suffix = countries.map(c => c.name).join(", ") || item.start_date;
                    item.title = item.name + (suffix ? " · " + suffix : "");
                    item.search = [item.title, item.en, ...countries.map(c => c.en)].join(" ").toLowerCase();
                }
                trigger.disabled = false;
            }
            update();
            if (open) drawChoices(open);
            message.textContent = "";
        } catch {
            if (generation === optionsGeneration) message.textContent = "상세 필터 목록을 불러오지 못했습니다. 새로고침해 주세요.";
        }
    }
    initialize();

    return {
        reloadOptions: initialize,
        appendTo(params) {
            for (const [key, ids] of Object.entries(selected)) {
                if (ids.size) params.set(key + "_id", [...ids].join(","));
            }
        },
        reset() {
            closeMenu();
            for (const ids of Object.values(selected)) ids.clear();
            for (const group of groups) {
                group.search.value = "";
                group.choices.replaceChildren();
            }
            if (data) {
                message.textContent = "";
                update();
            }
        },
    };
}
