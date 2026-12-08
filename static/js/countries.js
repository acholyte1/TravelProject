const countryList = document.querySelector("#country-list");
const addCountryButton = document.querySelector("#country-add");
const countryDialog = document.querySelector("#country-dialog");
const dialogTitle = document.querySelector("#country-dialog-title");
const dialogContent = document.querySelector("#country-dialog-content");
const dialogStatus = document.querySelector("#country-dialog-status");
const closeButton = document.querySelector("#country-dialog-close");
let dialogOpener;
let loading = false;

function showStatus(message) {
    dialogStatus.textContent = message;
    dialogStatus.hidden = !message;
}

async function refreshCountryList() {
    const response = await fetch(window.location.href, { cache: "no-store" });
    if (!response.ok) throw new Error("Country list request failed");

    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    const rows = page.querySelector("#country-list tbody");
    if (!rows) throw new Error("Country list is missing");

    const { scrollLeft, scrollTop } = countryList;
    const { scrollX, scrollY } = window;
    countryList.querySelector("tbody").replaceWith(rows);
    countryList.scrollTo(scrollLeft, scrollTop);
    window.scrollTo(scrollX, scrollY);
}

async function showCountryView(url, formData) {
    if (loading) return;

    loading = true;
    countryDialog.setAttribute("aria-busy", "true");
    showStatus("불러오는 중…");
    try {
        const response = await fetch(url, {
            cache: "no-store",
            method: formData ? "POST" : "GET",
            body: formData,
        });
        if (!response.ok) throw new Error("Country request failed");

        dialogContent.innerHTML = await response.text();
        dialogContent.querySelector(".country-dialog-actions").append(closeButton);
        const form = dialogContent.querySelector("form");
        dialogTitle.textContent = form ? form.dataset.countryTitle : "국가 상세";
        const focusTarget = dialogContent.querySelector("[role='alert'], input[name='country_name'], button");
        if (focusTarget) focusTarget.focus();
        showStatus("");

        if (formData && !form) {
            try {
                await refreshCountryList();
            } catch {
                showStatus("국가를 저장했습니다. 목록을 갱신하려면 페이지를 새로고침해 주세요.");
            }
        }
    } catch {
        showStatus("국가 정보를 처리하지 못했습니다. 다시 시도해 주세요.");
    } finally {
        loading = false;
        countryDialog.removeAttribute("aria-busy");
    }
}

function openCountryDialog(opener, title) {
    dialogOpener = opener;
    dialogTitle.textContent = title;
    countryDialog.append(closeButton);
    dialogContent.replaceChildren();
    countryDialog.showModal();
    showCountryView(opener.dataset.countryView);
}

addCountryButton.addEventListener("click", (event) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    openCountryDialog(addCountryButton, "국가 추가");
});

countryList.addEventListener("click", (event) => {
    const button = event.target.closest("[data-country-view]");
    if (button) openCountryDialog(button, "국가 상세");
});

dialogContent.addEventListener("click", (event) => {
    const button = event.target.closest("[data-country-view]");
    if (button) showCountryView(button.dataset.countryView);
});

dialogContent.addEventListener("submit", (event) => {
    event.preventDefault();
    showCountryView(event.target.action, new FormData(event.target));
});

closeButton.addEventListener("click", () => {
    if (!loading) countryDialog.close();
});

countryDialog.addEventListener("cancel", (event) => {
    if (loading) event.preventDefault();
});

countryDialog.addEventListener("close", () => {
    const opener = dialogOpener.isConnected
        ? dialogOpener
        : Array.from(countryList.querySelectorAll("[data-country-view]"))
            .find((button) => button.dataset.countryView === dialogOpener.dataset.countryView);
    (opener || countryList).focus({ preventScroll: true });
});
