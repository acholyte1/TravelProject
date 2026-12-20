(function () {
    const results = document.getElementById("calendar-results");
    const filters = createTravelFilters(refresh, {
        onToggle: syncPanelState,
        initial: JSON.parse(results.dataset.filters),
        optionsUrl: "/api/travel/options?scope=calendar",
    });
    let pending;

    function withPanelState(url) {
        if (document.getElementById("panel").hidden) url.searchParams.delete("filters_open");
        else url.searchParams.set("filters_open", "1");
        return url;
    }

    // Reapply the current state after a refresh replaces all calendar links.
    function syncPanelState(url = new URL(location.href)) {
        history.replaceState(history.state, "", withPanelState(url));
        for (const link of results.querySelectorAll(".month-nav a, .day-cell")) {
            link.href = withPanelState(new URL(link.href)).href;
        }
    }
    syncPanelState();

    async function refresh() {
        const url = new URL(location.pathname, location.origin);
        url.searchParams.set("month", results.dataset.month);
        url.searchParams.set("day", results.dataset.day);
        filters.appendTo(url.searchParams);

        pending?.abort();
        const controller = new AbortController();
        pending = controller;
        results.inert = true;
        results.setAttribute("aria-busy", "true");
        try {
            const response = await fetch(url, {
                headers: {"X-Calendar-Results": "1"},
                signal: controller.signal,
                cache: "no-store",
            });
            if (!response.ok) throw new Error();
            const html = await response.text();
            if (pending !== controller) return;
            results.innerHTML = html;
            syncPanelState(url);
        } catch {
            if (pending === controller) location.assign(withPanelState(url));
        } finally {
            if (pending === controller) {
                results.inert = false;
                results.removeAttribute("aria-busy");
            }
        }
    }

    document.getElementById("reset-filters").onclick = () => {
        filters.reset();
        refresh();
    };
})();
