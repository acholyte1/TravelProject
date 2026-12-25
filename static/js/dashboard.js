(function () {
    const results = document.getElementById("dashboard-results");
    const form = document.getElementById("dashboard-form");
    const message = document.getElementById("dashboard-message");
    const panel = document.getElementById("panel");
    const choices = { "year-metric": "count", "rank-kind": "country", "rating-kind": "country" };
    const detail = createTravelFilters(refresh, {
        initial: JSON.parse(results.dataset.filters),
        optionsUrl: "/api/travel/options?scope=dashboard",
        onToggle() {
            const url = new URL(location.href);
            if (panel.hidden) url.searchParams.delete("filters_open");
            else url.searchParams.set("filters_open", "1");
            history.replaceState(history.state, "", url);
        },
    });
    let pending;
    function syncYear(url) {
        const {years, year} = results.querySelector("#dashboard-year-options").dataset;
        const select = form.elements.year;
        select.replaceChildren(new Option("전체 기간", ""),
            ...JSON.parse(years).map(y => new Option(y + "년", String(y))));
        select.value = year;
        if (!year) url.searchParams.delete("year");
    }
    if (results.querySelector("#dashboard-year-options")) {
        const url = new URL(location.href);
        syncYear(url);
        if (url.href !== location.href) history.replaceState(history.state, "", url);
    }
    function currentUrl() {
        const url = new URL(location.pathname, location.origin);
        for (const [key, value] of new FormData(form)) {
            if (value !== "") url.searchParams.set(key, value);
        }
        detail.appendTo(url.searchParams);
        if (!panel.hidden) url.searchParams.set("filters_open", "1");
        return url;
    }
    function toggleViews() {
        for (const [key, selected] of Object.entries(choices)) {
            const select = results.querySelector("#" + key);
            if (select) select.value = selected;
            for (const block of results.querySelectorAll("[data-" + key + "]")) {
                block.hidden = block.getAttribute("data-" + key) !== selected;
            }
        }
    }
    function showMessage(text) {
        message.textContent = text;
        message.hidden = !text;
    }
    async function refresh({propagate = false} = {}) {
        const url = currentUrl();
        pending?.abort();
        const controller = new AbortController();
        pending = controller;
        results.inert = true;
        results.setAttribute("aria-busy", "true");
        showMessage("");
        try {
            const response = await fetch(url, {
                headers: {"X-Dashboard-Results": "1"},
                signal: controller.signal,
                cache: "no-store",
            });
            if (!response.ok) throw new Error();
            const html = await response.text();
            if (pending !== controller) return;
            results.innerHTML = html;
            syncYear(url);
            toggleViews();
            if (panel.hidden) url.searchParams.delete("filters_open");
            else url.searchParams.set("filters_open", "1");
            history.replaceState(history.state, "", url);
        } catch (error) {
            if (pending === controller) {
                showMessage("통계를 갱신하지 못했습니다. 현재 표시된 이전 결과와 필터가 다를 수 있습니다. 필터를 다시 변경하거나 새로고침해 주세요.");
                if (propagate) throw error;
            }
        } finally {
            if (pending === controller) {
                results.inert = false;
                results.removeAttribute("aria-busy");
            }
        }
    }
    // The shared record dialog can refresh this dashboard after a successful
    // save without closing the dialog, reloading the page or losing choices.
    document.getElementById("record-list").refreshDashboard = async () => {
        await detail.reloadOptions();
        await refresh({propagate: true});
    };
    form.addEventListener("change", refresh);
    form.addEventListener("submit", event => { event.preventDefault(); refresh(); });
    results.addEventListener("change", event => {
        if (Object.hasOwn(choices, event.target.id)) {
            choices[event.target.id] = event.target.value;
            toggleViews();
        }
    });
    document.getElementById("reset-filters").addEventListener("click", () => {
        form.elements.year.value = "";
        form.elements.region_id.value = "";
        form.elements.status.value = "";
        form.elements.sort.value = "count";
        form.elements.exclude_domestic.checked = false;
        form.elements.calendar_only.checked = false;
        detail.reset();
        refresh();
    });
})();
