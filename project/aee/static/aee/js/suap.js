/*
 * Interações de interface baseadas no Design System do SUAP
 */

document.addEventListener("DOMContentLoaded", () => {
    // 1. Alternância de tema (Padrão / Alto Contraste) com persistência
    const htmlEl = document.documentElement;
    const themeToggle = document.getElementById("suap-theme-toggle");
    const savedTheme = localStorage.getItem("suap_aee_theme");

    const applyTheme = (theme) => {
        if (theme === "contraste") {
            htmlEl.setAttribute("data-theme", "contraste");
            if (themeToggle) {
                themeToggle.setAttribute("aria-pressed", "true");
                themeToggle.textContent = "Tema Padrão";
            }
        } else {
            htmlEl.removeAttribute("data-theme");
            if (themeToggle) {
                themeToggle.setAttribute("aria-pressed", "false");
                themeToggle.textContent = "Alto Contraste";
            }
        }
    };

    applyTheme(savedTheme);

    if (themeToggle) {
        themeToggle.addEventListener("click", () => {
            const nextTheme =
                htmlEl.getAttribute("data-theme") === "contraste"
                    ? "padrao"
                    : "contraste";
            localStorage.setItem("suap_aee_theme", nextTheme);
            applyTheme(nextTheme);
        });
    }

    // 2. Drawer responsivo da barra lateral (sidebar)
    const sidebar = document.getElementById("suap-sidebar");
    const backdrop = document.getElementById("suap-backdrop");
    const menuToggle = document.getElementById("suap-menu-toggle");

    const closeSidebar = () => {
        if (!sidebar) return;
        sidebar.classList.remove("is-open");
        if (backdrop) backdrop.classList.remove("is-visible");
        if (menuToggle) menuToggle.setAttribute("aria-expanded", "false");
    };

    if (menuToggle && sidebar) {
        menuToggle.addEventListener("click", () => {
            const isOpen = sidebar.classList.toggle("is-open");
            if (backdrop) backdrop.classList.toggle("is-visible", isOpen);
            menuToggle.setAttribute("aria-expanded", String(isOpen));
        });
    }

    if (backdrop) {
        backdrop.addEventListener("click", closeSidebar);
    }

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            closeSidebar();
        }
    });

    // 3. Fechamento de alertas/mensagens flash
    document.querySelectorAll("[data-dismiss-alert]").forEach((button) => {
        button.addEventListener("click", () => {
            const alertItem = button.closest(".msg-alert");
            if (alertItem) {
                alertItem.remove();
            }
        });
    });

    // 4. Contador ao vivo de 14 dígitos no campo de matrícula
    const matriculaInput = document.getElementById("id_matricula");
    if (matriculaInput) {
        const counter = document.createElement("span");
        counter.className = "helptext";
        counter.setAttribute("aria-live", "polite");
        matriculaInput.insertAdjacentElement("afterend", counter);

        const updateCounter = () => {
            const len = matriculaInput.value.trim().length;
            counter.textContent = `${len}/14 dígitos informados`;
        };

        updateCounter();
        matriculaInput.addEventListener("input", updateCounter);
    }

    // 5. Botão "Topo da página" (padrão do Design System do SUAP)
    const btnTop = document.getElementById("topodapagina");
    if (btnTop) {
        btnTop.addEventListener("click", () => {
            window.scrollTo({ top: 0, behavior: "smooth" });
        });
    }
});
