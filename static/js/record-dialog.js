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

async function showRecordView(url, formData) {
    if (loading) return;

    loading = true;
    recordDialog.setAttribute("aria-busy", "true");
    showStatus("불러오는 중…");
    try {
        const response = await fetch(url, {
            cache: "no-store",
            method: formData ? "POST" : "GET",
            body: formData,
        });
        if (!response.ok) throw new Error("Record request failed");

        const deleted = response.status === 204;
        const html = await response.text();
        recordDialog.append(closeButton);
        dialogContent.innerHTML = html;
        const form = dialogContent.querySelector("form[data-record-title]");
        if (!deleted) {
            dialogContent.querySelector(".record-dialog-actions").append(closeButton);
            dialogTitle.textContent = form ? form.dataset.recordTitle : recordDialog.dataset.detailTitle;
            const focusTarget = dialogContent.querySelector("[role='alert'], input[type='text'], button");
            if (focusTarget) focusTarget.focus();
        } else {
            closeButton.focus();
        }
        showStatus("");

        if (formData && !form) {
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

addRecordButton.addEventListener("click", (event) => {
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
    if (button) showRecordView(button.dataset.recordView);
});

dialogContent.addEventListener("submit", (event) => {
    event.preventDefault();
    if (loading) return;
    const form = event.target;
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
