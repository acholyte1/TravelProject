(function () {
    const main = document.querySelector("main[data-api-url]");
    const apiUrl = main.dataset.apiUrl;
    const searchInput = document.getElementById("travel-search");
    const clearSearch = document.getElementById("clear-search");
    const quickTags = document.getElementById("quick-tags");
    const filterForm = document.getElementById("travel-filter-form");
    const kindButtons = Array.from(document.querySelectorAll("[data-kind]"));
    const regionFilter = document.getElementById("region-filter");
    const statusFilter = document.getElementById("status-filter");
    const sortFilter = document.getElementById("sort-filter");
    const sortButtons = Array.from(document.querySelectorAll("[data-sort-column]"));
    const minScore = document.getElementById("min-score");
    const maxScore = document.getElementById("max-score");
    const resetButton = document.getElementById("reset-filters");
    const recordList = document.getElementById("record-list");
    const detailCard = document.getElementById("detail-card");
    const errorBox = document.getElementById("travel-error");
    const resultCount = document.getElementById("result-count");
    const countryCount = document.getElementById("country-count");
    const locationCount = document.getElementById("location-count");
    const regionCount = document.getElementById("region-count");

    const detailed = createTravelFilters(loadResults);

    const state = {
        kind: "all",
        selectedKey: null,
        detailDismissed: false,
        allItems: [],
        items: [],
        debounceId: null,
        requestId: 0,
    };

    const statusLabel = {
        TRIP: "여행",
        STAY: "체류",
        WANT: "방문 희망",
        WORK: "출장",
        LIFE: "일상·무기한",
        PICK: "방문 희망",
    };

    const kindLabel = {
        country: "국가",
        location: "도시",
    };

    function valueOrDash(value) {
        return value === null || value === undefined || value === "" ? "-" : String(value);
    }

    function scoreLabel(item) {
        return item.avg_score == null ? "미평가" : item.avg_score_display;
    }

    function makeRecordKey(item) {
        return `${item.kind}:${item.id}`;
    }

    function statusClass(status) {
        return status ? `status-${String(status).toLowerCase()}` : "status-empty";
    }

    function clearNode(node) {
        while (node.firstChild) {
            node.removeChild(node.firstChild);
        }
    }

    function appendText(parent, tagName, text, className) {
        const element = document.createElement(tagName);
        if (className) {
            element.className = className;
        }
        element.textContent = text;
        parent.appendChild(element);
        return element;
    }

    function getSort() {
        const [column, direction] = sortFilter.value.split(":");
        return {column, direction};
    }

    function updateSortHeaders() {
        const {column, direction} = getSort();
        for (const button of sortButtons) {
            const active = button.dataset.sortColumn === column;
            button.setAttribute("aria-pressed", String(active));
            button.querySelector("span").textContent = active ? (direction === "asc" ? "▲" : "▼") : "↕";
            const next = active && direction === "asc" ? "내림차순" : "오름차순";
            const current = active ? ` (현재 ${direction === "asc" ? "오름차순" : "내림차순"})` : "";
            button.setAttribute("aria-label", `${button.dataset.sortLabel} ${next} 정렬${current}`);
        }
    }

    function sortByColumn(column) {
        const sort = getSort();
        const direction = sort.column === column && sort.direction === "asc" ? "desc" : "asc";
        sortFilter.value = `${column}:${direction}`;
        loadResults();
    }

    function buildParams(includeFilters) {
        const params = new URLSearchParams();
        const query = searchInput.value.trim();

        if (query) {
            params.set("q", query);
        }

        if (includeFilters) {
            if (state.kind !== "all") {
                params.set("kind", state.kind);
            }
            if (regionFilter.value) {
                params.set("region", regionFilter.value);
            }
            if (statusFilter.value) {
                params.set("status", statusFilter.value);
            }
            if (minScore.value) {
                params.set("min_score", minScore.value);
            }
            if (maxScore.value) {
                params.set("max_score", maxScore.value);
            }
            const {column, direction} = getSort();
            params.set("sort", column);
            params.set("direction", direction);
        }

        if (includeFilters) detailed.appendTo(params);
        return params;
    }

    async function fetchTravelRecords(includeFilters) {
        const params = buildParams(includeFilters);
        const url = params.toString() ? `${apiUrl}?${params.toString()}` : apiUrl;
        const response = await fetch(url);

        if (!response.ok) {
            throw new Error("검색 요청에 실패했습니다.");
        }

        return response.json();
    }

    function updateHeroStats(items) {
        const countries = items.filter((item) => item.kind === "country").length;
        const locations = items.filter((item) => item.kind === "location").length;
        const regions = new Set(items.map((item) => item.region_name).filter(Boolean)).size;

        countryCount.textContent = countries;
        locationCount.textContent = locations;
        regionCount.textContent = regions;
    }

    function populateRegionFilter(items) {
        const currentValue = regionFilter.value;
        const regions = Array.from(new Set(items.map((item) => item.region_name).filter(Boolean))).sort((a, b) => a.localeCompare(b, "ko"));

        clearNode(regionFilter);
        const defaultOption = document.createElement("option");
        defaultOption.value = "";
        defaultOption.textContent = "전체 대륙";
        regionFilter.appendChild(defaultOption);

        for (const region of regions) {
            const option = document.createElement("option");
            option.value = region;
            option.textContent = region;
            regionFilter.appendChild(option);
        }

        if (regions.includes(currentValue)) {
            regionFilter.value = currentValue;
        }
    }

    function populateQuickTags(items) {
        const existingButtons = quickTags.querySelectorAll("button");
        existingButtons.forEach((button) => button.remove());

        const tags = items
            .filter((item) => item.kind === "country")
            .map((item) => item.name)
            .filter(Boolean)
            .slice(0, 3);

        for (const tag of tags) {
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = `#${tag}`;
            button.addEventListener("click", () => {
                searchInput.value = tag;
                clearSearch.hidden = false;
                loadResults();
            });
            quickTags.appendChild(button);
        }
    }

    function renderEmptyState() {
        clearNode(recordList);
        const empty = document.createElement("div");
        empty.className = "empty-state";
        appendText(empty, "strong", "일치하는 기록이 없습니다.");
        appendText(empty, "p", "검색어를 줄이거나 필터를 초기화해 보세요.");
        recordList.appendChild(empty);
    }

    function renderDetail(item) {
        clearNode(detailCard);

        if (!item) {
            appendText(detailCard, "p", "왼쪽에서 기록을 선택하세요.");
            return;
        }

        const top = document.createElement("div");
        top.className = "detail-top";
        appendText(top, "span", kindLabel[item.kind] || valueOrDash(item.kind), "detail-kind");
        appendText(top, "span", statusLabel[item.visit_status] || valueOrDash(item.visit_status), `status ${statusClass(item.visit_status)}`);
        const close = appendText(top, "button", "닫기", "detail-close");
        close.type = "button";
        close.addEventListener("click", () => {
            const index = state.items.findIndex((record) => makeRecordKey(record) === state.selectedKey);
            state.selectedKey = null;
            state.detailDismissed = true;
            renderRecords(state.items);
            recordList.querySelectorAll(".record-row")[index]?.focus({ preventScroll: true });
        });
        detailCard.appendChild(top);

        appendText(detailCard, "p", `${kindLabel[item.kind] || valueOrDash(item.kind)} 상세`, "detail-type");
        appendText(detailCard, "h3", valueOrDash(item.name));
        appendText(detailCard, "p", item.kind === "location" ? valueOrDash(item.country_name) : "국가 기록", "detail-local");
        appendText(detailCard, "p", "등록된 방문 기록을 조회하고 있습니다.", "detail-note");

        const definitionList = document.createElement("dl");
        const details = [
            ["대륙", valueOrDash(item.region_name)],
            ["소속 국가", valueOrDash(item.country_name)],
            ["평균 평점", item.avg_score == null ? "미평가" : `${item.avg_score_display}점 (${item.score_count}건)`],
            ["방문 횟수", item.unlimited_visit_yn === "Y" ? (item.visit_status === "LIFE" ? "∞" : "무제한") : (Number(item.visit_count || 0) ? `${item.visit_count}회` : "아직 없음")],
        ];

        for (const [label, value] of details) {
            const row = document.createElement("div");
            appendText(row, "dt", label);
            appendText(row, "dd", value);
            definitionList.appendChild(row);
        }

        detailCard.appendChild(definitionList);
    }

    function renderRecords(items) {
        clearNode(recordList);
        resultCount.textContent = items.length;

        if (!items.length) {
            renderEmptyState();
            renderDetail(null);
            return;
        }

        const hasSelected = items.some((item) => makeRecordKey(item) === state.selectedKey);
        if (!hasSelected && !state.detailDismissed) {
            state.selectedKey = makeRecordKey(items[0]);
        }

        for (const item of items) {
            const key = makeRecordKey(item);
            const row = document.createElement("button");
            row.type = "button";
            row.className = `record-row${key === state.selectedKey ? " selected" : ""}`;
            row.setAttribute("role", "listitem");

            appendText(row, "span", kindLabel[item.kind] || valueOrDash(item.kind), "flag");

            const name = document.createElement("span");
            name.className = "record-name";
            appendText(name, "strong", valueOrDash(item.name));
            if (item.kind === "location") {
                appendText(name, "small", valueOrDash(item.country_name));
            }
            name.title = valueOrDash(item.name);
            row.appendChild(name);

            appendText(row, "span", valueOrDash(item.region_name), "record-region");
            appendText(row, "span", statusLabel[item.visit_status] || valueOrDash(item.visit_status), `status ${statusClass(item.visit_status)}`);
            appendText(row, "span", scoreLabel(item), `record-score${item.avg_score == null ? " unrated" : ""}`);
            appendText(row, "span", "↗", "arrow");

            row.addEventListener("click", () => {
                state.selectedKey = key;
                state.detailDismissed = false;
                renderRecords(state.items);
            });

            recordList.appendChild(row);
        }

        renderDetail(items.find((item) => makeRecordKey(item) === state.selectedKey));
    }

    function setKind(kind) {
        state.kind = kind;
        for (const button of kindButtons) {
            button.classList.toggle("active", button.dataset.kind === kind);
        }
        loadResults();
    }

    function resetFilters() {
        window.clearTimeout(state.debounceId);
        detailed.reset();
        searchInput.value = "";
        clearSearch.hidden = true;
        regionFilter.value = "";
        statusFilter.value = "";
        sortFilter.value = "name:asc";
        minScore.value = "";
        maxScore.value = "";
        state.kind = "all";
        state.selectedKey = null;

        for (const button of kindButtons) {
            button.classList.toggle("active", button.dataset.kind === "all");
        }

        loadResults();
    }

    async function loadResults() {
        const requestId = ++state.requestId;
        updateSortHeaders();
        errorBox.hidden = true;
        minScore.setCustomValidity("");
        maxScore.setCustomValidity("");
        if (minScore.value && maxScore.value && Number(minScore.value) > Number(maxScore.value)) {
            maxScore.setCustomValidity("최대 평점은 최소 평점 이상이어야 합니다.");
        }
        if (!filterForm.reportValidity()) {
            recordList.removeAttribute("aria-busy");
            return;
        }
        recordList.setAttribute("aria-busy", "true");

        try {
            const data = await fetchTravelRecords(true);
            if (requestId !== state.requestId) return;
            state.items = data.items || [];
            renderRecords(state.items);
        } catch (error) {
            if (requestId !== state.requestId) return;
            clearNode(recordList);
            resultCount.textContent = "0";
            appendText(recordList, "div", "결과를 표시할 수 없습니다.", "empty-state");
            renderDetail(null);
            errorBox.textContent = "검색 요청에 실패했습니다.";
            errorBox.hidden = false;
        } finally {
            if (requestId === state.requestId) recordList.removeAttribute("aria-busy");
        }
    }

    async function initialize() {
        try {
            const data = await fetchTravelRecords(false);
            state.allItems = data.items || [];
            updateHeroStats(state.allItems);
            populateRegionFilter(state.allItems);
            populateQuickTags(state.allItems);
        } catch (error) {
            countryCount.textContent = "-";
            locationCount.textContent = "-";
            regionCount.textContent = "-";
        }

        loadResults();
    }

    kindButtons.forEach((button) => {
        button.addEventListener("click", () => setKind(button.dataset.kind));
    });

    sortButtons.forEach((button) => {
        button.addEventListener("click", () => sortByColumn(button.dataset.sortColumn));
    });

    filterForm.addEventListener("change", loadResults);
    filterForm.addEventListener("submit", (event) => {
        event.preventDefault();
        loadResults();
    });

    for (const input of [minScore, maxScore]) {
        input.addEventListener("input", () => {
            minScore.setCustomValidity("");
            maxScore.setCustomValidity("");
        });
    }

    searchInput.addEventListener("input", () => {
        clearSearch.hidden = !searchInput.value;
        window.clearTimeout(state.debounceId);
        state.debounceId = window.setTimeout(loadResults, 250);
    });

    clearSearch.addEventListener("click", () => {
        searchInput.value = "";
        clearSearch.hidden = true;
        loadResults();
    });

    resetButton.addEventListener("click", resetFilters);

    initialize();
})();
