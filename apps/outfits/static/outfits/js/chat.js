(() => {
    document.querySelectorAll("[data-start-chat]").forEach((form) => {
        form.addEventListener("submit", (event) => {
            if (form.dataset.submitting === "true") { event.preventDefault(); return; }
            form.dataset.submitting = "true";
            const submitter = event.submitter;
            if (submitter?.name) {
                // Tombol nonaktif tidak ikut terkirim; salin pilihannya ke input tersembunyi.
                let field = form.querySelector('input[type="hidden"][data-submitter]');
                if (!field) {
                    field = document.createElement("input");
                    field.type = "hidden";
                    field.dataset.submitter = "";
                    form.append(field);
                }
                field.name = submitter.name;
                field.value = submitter.value;
            }
            form.setAttribute("aria-busy", "true");
            form.querySelectorAll('button[type="submit"]').forEach((button) => { button.disabled = true; });
        });
    });
    window.addEventListener("pageshow", () => {
        document.querySelectorAll("[data-start-chat]").forEach((form) => {
            delete form.dataset.submitting;
            form.querySelector('input[type="hidden"][data-submitter]')?.remove();
            form.removeAttribute("aria-busy");
            form.querySelectorAll('button[type="submit"]').forEach((button) => { button.disabled = false; });
        });
    });
    const toggle = document.getElementById("chat-history-toggle");
    if (!toggle) return;
    const panel = document.getElementById("chat-history-panel");
    function closeHistory(restoreFocus = false) {
        panel.hidden = true;
        toggle.setAttribute("aria-expanded", "false");
        if (restoreFocus) toggle.focus();
    }
    toggle.addEventListener("click", () => {
        if (!panel.hidden) { closeHistory(true); return; }
        panel.hidden = false;
        toggle.setAttribute("aria-expanded", "true");
        panel.querySelector("a")?.focus();
    });
    document.addEventListener("pointerdown", (event) => {
        if (!panel.hidden && !panel.contains(event.target) && !toggle.contains(event.target)) closeHistory();
    });
    document.addEventListener("focusin", (event) => {
        if (!panel.hidden && !panel.contains(event.target) && !toggle.contains(event.target)) closeHistory();
    });
    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !panel.hidden) { event.preventDefault(); closeHistory(true); }
    });
    const log = document.getElementById("chat-messages");
    log.scrollTop = log.scrollHeight;
    const form = document.getElementById("chat-form");
    const errors = document.getElementById("chat-errors");
    const status = document.getElementById("chat-status");
    const buttons = form.querySelectorAll('button[type="submit"]');
    const workspace = document.querySelector("[data-preview-status-url]");
    let previewStopped = false;
    let previewPolls = 0;
    window.addEventListener("pagehide", () => { previewStopped = true; });
    async function checkPreview() {
        if (!workspace || previewStopped || ++previewPolls > 100 || busy) return;
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 10000);
        try {
            const response = await fetch(workspace.dataset.previewStatusUrl, {
                credentials: "same-origin", cache: "no-store", signal: controller.signal,
                headers: { Accept: "application/json" },
            });
            if (previewStopped) return;
            if (!response.ok) {
                status.textContent = "Status preview belum dapat diperiksa. Foto pakaian tetap ditampilkan.";
                status.hidden = false;
                return;
            }
            const data = await response.json();
            if (previewStopped || busy) return;
            if (data.preview_status === "ready" && data.preview_url) {
                const url = new URL(data.preview_url, window.location.href);
                if (url.origin !== window.location.origin) return;
                const image = workspace.querySelector(".result-preview img");
                if (image) {
                    const original = image.src;
                    image.onerror = () => {
                        image.onerror = null;
                        image.src = original;
                        image.alt = "Foto pakaian";
                        status.textContent = "Gambar preview belum tersedia. Foto pakaian tetap ditampilkan.";
                        status.hidden = false;
                    };
                    image.src = url.href;
                    image.alt = data.preview_label;
                }
                status.textContent = data.preview_label;
                status.hidden = false;
            } else if (["queued", "running"].includes(data.preview_status)) {
                status.textContent = data.preview_status === "queued" ? "Preview masuk antrean." : "Preview sedang dibuat.";
                status.hidden = false;
                if (previewPolls < 100) setTimeout(checkPreview, 3000);
                else status.textContent = "Preview masih diproses. Buka ulang riwayat untuk memeriksa status; generate tidak diulang.";
            } else {
                const messages = {
                    stale: "Pasangan pakaian berubah. Preview lama tidak ditampilkan.",
                    failed_or_unknown: "Preview gagal atau hasilnya belum pasti. Generate tidak diulang otomatis.",
                    limit_reached: "Kuota preview pengguna sudah habis. Foto pakaian tetap ditampilkan.",
                    disabled: "Generate gambar belum diaktifkan oleh host AI. Administrator perlu mengaktifkan preview pada backend AI. Foto pakaian tetap tersedia.",
                    not_generated: "Preview belum dibuat untuk riwayat ini. Foto pakaian tetap ditampilkan.",
                };
                status.textContent = messages[data.preview_status] || "Preview belum tersedia.";
                status.hidden = false;
            }
        } catch {
            if (!previewStopped) {
                status.textContent = "Status preview belum dapat dipastikan. Buka ulang riwayat untuk memeriksa; generate tidak diulang.";
                status.hidden = false;
            }
        }
        finally { clearTimeout(timer); }
    }
    setTimeout(checkPreview, 0);
    let busy = false;
    function error(text) {
        errors.textContent = text;
        errors.hidden = !text;
    }
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (busy) return;
        error("");
        previewStopped = true;
        const data = new FormData(form);
        // Mode dipilih lewat tombol; FormData tidak menyertakan tombol pengirim.
        data.set("prompt", event.submitter?.value || "Outfit terbaik");
        busy = true;
        form.setAttribute("aria-busy", "true");
        buttons.forEach((entry) => { entry.disabled = true; });
        status.textContent = "Menyiapkan rekomendasi…";
        status.hidden = false;
        const controller = new AbortController();
        // Sync, matching and optional preview enqueue are separate API calls.
        // A cold model or first wardrobe upload can exceed thirty seconds.
        const timeout = setTimeout(() => controller.abort(), 180000);
        try {
            const response = await fetch(form.action, {
                method: "POST", body: data, credentials: "same-origin", cache: "no-store",
                headers: { Accept: "application/json" }, signal: controller.signal,
            });
            const result = await response.json();
            if (response.ok && result.ok) {
                const url = new URL(result.url, window.location.href);
                if (url.origin !== window.location.origin) throw new Error("invalid_response");
                window.location.assign(url.href);
                return;
            }
            const messages = Object.values(result.errors || {}).flat().map((entry) => entry.message);
            error(messages.join(" ") || "Pesan belum dapat dikirim. Buka ulang percakapan dari menu riwayat.");
        } catch {
            // Keep the same key: retrying an uncertain request must not duplicate a turn.
            error("Hasil pengiriman belum dapat dipastikan. Pilih mode yang sama lagi atau buka ulang dari menu riwayat.");
        } finally {
            clearTimeout(timeout);
            busy = false;
            buttons.forEach((entry) => { entry.disabled = false; });
            form.removeAttribute("aria-busy");
            status.hidden = true;
            if (!errors.hidden) errors.focus();
        }
    });
})();
