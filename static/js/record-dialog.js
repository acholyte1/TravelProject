const recordList = document.querySelector("#record-list");
const addRecordButton = document.querySelector("#record-add");
const recordDialog = document.querySelector("#record-dialog");
const dialogTitle = document.querySelector("#record-dialog-title");
const dialogContent = document.querySelector("#record-dialog-content");
const dialogStatus = document.querySelector("#record-dialog-status");
const closeButton = document.querySelector("#record-dialog-close");
let dialogOpener;
let loading = false;

function showStatus(message) {
    dialogStatus.textContent = message;
    dialogStatus.hidden = !message;
}

async function refreshRecordList() {
    if (typeof recordList.refreshDashboard === "function") {
        return recordList.refreshDashboard();
    }
    const response = await fetch(window.location.href, { cache: "no-store" });
    if (!response.ok) throw new Error("Record list request failed");

    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    const rows = page.querySelector("#record-list tbody");
    if (!rows) throw new Error("Record list is missing");

    const { scrollLeft, scrollTop } = recordList;
    const { scrollX, scrollY } = window;
    recordList.querySelector("tbody").replaceWith(rows);
    recordList.scrollTo(scrollLeft, scrollTop);
    window.scrollTo(scrollX, scrollY);
}

async function showRecordView(url, formData, { focusTab = false } = {}) {
    if (loading) return;

    loading = true;
    recordDialog.setAttribute("aria-busy", "true");
    showStatus("불러오는 중…");
    try {
        let response;
        while (true) {
            response = await fetch(url, {
                cache: "no-store",
                method: formData ? "POST" : "GET",
                body: formData,
            });
            if (response.status !== 409 || !formData || !(response.headers.get("Content-Type") || "").includes("application/json")) break;
            const result = await response.json();
            if (!Array.isArray(result.review_candidates)) throw new Error("Record request conflict");
            const choices = JSON.parse(formData.get("review_choices") || "{}");
            for (const item of result.review_candidates) {
                const answer = window.prompt(item.name + ": " + item.life_name + " / " + item.ordinary_name +
                    (item.can_duplicate === false ? "\n기간 불일치: 2 = 독립 방문 (취소하면 저장하지 않음)" : (Array.isArray(item.duplicate_years) && item.duplicate_years.length === 0 ? "\n공통 관측 연도 없음: 중복 확정해도 집계 수치 변경 없음" : "") + "\n1 = 중복 방문, 2 = 독립 방문 (취소하면 저장하지 않음)"));
                if (!(item.can_duplicate === false ? ["2"] : ["1", "2"]).includes(answer)) {
                    showStatus("저장을 취소했습니다.");
                    return;
                }
                choices[item.other_id] = answer === "1" ? "confirmed_duplicate" : "confirmed_independent";
            }
            formData.set("review_choices", JSON.stringify(choices));
        }
        if (!response.ok) throw new Error("Record request failed");

        const deleted = response.status === 204;
        const html = await response.text();
        recordDialog.append(closeButton);
        dialogContent.innerHTML = html;
        const form = dialogContent.querySelector("form[data-record-title]");
        const actions = dialogContent.querySelector(".record-dialog-actions");
        if (!deleted) {
            actions.append(closeButton);
            dialogTitle.textContent = form?.dataset.recordTitle || actions.dataset.recordTitle ||
                recordDialog.dataset.detailTitle;
            recordDialog.scrollTop = 0;
            const focusSelector = focusTab ? "[role='tab'][aria-selected='true']" : "[role='alert'], input[type='text']";
            const focusTarget = dialogContent.querySelector(focusSelector) || dialogTitle;
            focusTarget.focus();
        } else {
            closeButton.focus();
        }
        showStatus("");

        if (formData && !form && (typeof recordList.refreshDashboard === "function" ||
                !actions?.hasAttribute("data-record-keep-list"))) {
            try {
                await refreshRecordList();
                if (deleted) recordDialog.close();
            } catch {
                const result = deleted ? "삭제했습니다." : "저장했습니다.";
                showStatus(`${result} 목록을 갱신하려면 페이지를 새로고침해 주세요.`);
            }
        }
    } catch {
        showStatus("정보를 처리하지 못했습니다. 다시 시도해 주세요.");
    } finally {
        loading = false;
        recordDialog.removeAttribute("aria-busy");
    }
}

function openRecordDialog(opener, title) {
    dialogOpener = opener;
    dialogTitle.textContent = title;
    recordDialog.append(closeButton);
    dialogContent.replaceChildren();
    recordDialog.showModal();
    showRecordView(opener.dataset.recordView);
}

addRecordButton?.addEventListener("click", (event) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    openRecordDialog(addRecordButton, recordDialog.dataset.addTitle);
});

recordList.addEventListener("click", (event) => {
    const button = event.target.closest("[data-record-view]");
    if (button) openRecordDialog(button, recordDialog.dataset.detailTitle);
});

dialogContent.addEventListener("click", (event) => {
    const button = event.target.closest("[data-record-view]");
    if (!button) return;
    if (button.matches("a") && (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey)) return;
    event.preventDefault();
    showRecordView(button.dataset.recordView, undefined, { focusTab: button.matches("[role='tab']") });
});

dialogContent.addEventListener("keydown", (event) => {
    const tab = event.target.closest("[role='tab']");
    if (!tab || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;

    event.preventDefault();
    const tabs = Array.from(tab.closest("[role='tablist']").querySelectorAll("[role='tab']"));
    const current = tabs.indexOf(tab);
    const direction = event.key === "ArrowLeft" ? -1 : 1;
    let next = (current + direction + tabs.length) % tabs.length;
    if (event.key === "Home") next = 0;
    if (event.key === "End") next = tabs.length - 1;
    if (next !== current) tabs[next].click();
});

dialogContent.addEventListener("submit", (event) => {
    event.preventDefault();
    if (loading) return;
    const form = event.target;
    if (form.hasAttribute("data-record-filter")) {
        const url = new URL(form.action);
        url.search = new URLSearchParams(new FormData(form)).toString();
        showRecordView(url);
        return;
    }
    const confirmation = form.dataset.recordConfirm;
    if (confirmation && !window.confirm(confirmation)) return;
    showRecordView(form.action, new FormData(form));
});

closeButton.addEventListener("click", () => {
    if (!loading) recordDialog.close();
});

recordDialog.addEventListener("cancel", (event) => {
    if (loading) event.preventDefault();
});

recordDialog.addEventListener("close", () => {
    const opener = dialogOpener.isConnected
        ? dialogOpener
        : Array.from(recordList.querySelectorAll("[data-record-view]"))
            .find((button) => button.dataset.recordView === dialogOpener.dataset.recordView);
    (opener || recordList).focus({ preventScroll: true });
});
