const pendingNameChecks = new WeakMap();

async function checkName(form, url, status, signal) {
    const dialog = form.closest("dialog");
    if (!form.isConnected || (dialog && !dialog.open)) return;

    try {
        const response = await fetch(url, { signal, cache: "no-store" });
        if (!response.ok) throw new Error("Name check failed");
        const { duplicate } = await response.json();
        if (signal.aborted) return;
        status.toggleAttribute("data-duplicate", duplicate);
        status.textContent = duplicate ? status.dataset.nameCheckMessage : "중복된 이름이 없습니다.";
    } catch {
        if (!signal.aborted) {
            status.textContent = "지금은 중복을 확인할 수 없습니다. 저장할 때 다시 확인합니다.";
        }
    }
}

function scheduleNameCheck(event) {
    const field = event.target;
    const form = field.form;
    if (!field.dataset.nameCheckKey || !form?.dataset.nameCheck) return;

    const pending = pendingNameChecks.get(form);
    if (pending) {
        clearTimeout(pending.timer);
        pending.controller.abort();
    }

    const status = form.querySelector("[data-name-check-message]");
    status.textContent = "";
    status.removeAttribute("data-duplicate");
    if (event.isComposing) return;

    const url = new URL(form.dataset.nameCheck, window.location.href);
    for (const input of form.querySelectorAll("[data-name-check-key]")) {
        url.searchParams.set(input.dataset.nameCheckKey, input.value.trim());
    }
    const params = url.searchParams;
    if ((!params.get("name") && !params.get("name_ko")) ||
        (params.has("country_id") && !params.get("country_id"))) return;

    const controller = new AbortController();
    const timer = setTimeout(() => checkName(form, url, status, controller.signal), 300);
    pendingNameChecks.set(form, { controller, timer });
}

document.addEventListener("input", scheduleNameCheck);
document.addEventListener("change", scheduleNameCheck);
document.addEventListener("compositionend", scheduleNameCheck);

document.addEventListener("change", (event) => {
    const checkbox = event.target;
    if (!checkbox.matches('input[type="checkbox"][name="unlimited_visit_yn"]')) return;
    const count = checkbox.form.elements.visit_count;
    count.value = "";
    count.disabled = checkbox.checked;
    count.required = !checkbox.checked;
});
