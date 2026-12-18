const menu = document.querySelector("#menu-toggle");
const mobile = matchMedia("(max-width:900px)");
function syncMenu() {
  if (!menu) return;
  const open = mobile.matches ? document.body.classList.contains("sidebar-open") : !document.body.classList.contains("sidebar-hidden");
  menu.setAttribute("aria-expanded", String(open));
}
syncMenu();
mobile.addEventListener("change", syncMenu);
menu?.addEventListener("click", () => {
  document.body.classList.toggle(mobile.matches ? "sidebar-open" : "sidebar-hidden");
  syncMenu();
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && document.body.classList.contains("sidebar-open")) {
    document.body.classList.remove("sidebar-open");
    syncMenu();
    menu.focus();
  }
});
document.querySelectorAll("[data-nav]").forEach(link => {
  const active = link.pathname === "/admin-dashboard/"
    ? location.pathname === link.pathname
    : location.pathname.startsWith(link.pathname) || (link.pathname === "/admin-dashboard/staff/" && location.pathname.startsWith("/admin-dashboard/roles/"));
  if (active) {
    link.classList.add("active");
    link.setAttribute("aria-current", "page");
  }
});
const publicMenu = document.querySelector(".public-menu-toggle");
if (publicMenu) {
  const narrowHeader = matchMedia("(max-width:960px)");
  const publicNav = document.querySelector("#public-nav");
  const collapse = () => publicMenu.setAttribute("aria-expanded", "false");

  publicMenu.hidden = false;
  publicMenu.addEventListener("click", () => {
    const open = publicMenu.getAttribute("aria-expanded") === "true";
    publicMenu.setAttribute("aria-expanded", String(!open));
  });
  narrowHeader.addEventListener("change", collapse);
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && narrowHeader.matches &&
        publicMenu.getAttribute("aria-expanded") === "true") {
      collapse();
      publicMenu.focus();
    }
  });
  publicNav.addEventListener("click", event => {
    const link = event.target.closest('a[href^="#"]');
    if (!link || !narrowHeader.matches || event.ctrlKey || event.metaKey ||
        event.shiftKey || event.altKey) return;
    collapse();
    const section = document.getElementById(link.hash.slice(1));
    if (section) {
      section.tabIndex = -1;
      section.focus({preventScroll: true});
    }
  });
}

const themeButton = document.querySelector("[data-theme-toggle]");
function syncThemeButton() {
  themeButton?.setAttribute("aria-pressed", String(document.documentElement.dataset.theme === "dark"));
}
syncThemeButton();
themeButton?.addEventListener("click", () => {
  const root = document.documentElement;
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  try { localStorage.setItem(root.dataset.themeKey, root.dataset.theme); } catch (error) {}
  syncThemeButton();
  document.dispatchEvent(new Event("themechange"));
});
document.querySelector("[data-print]")?.addEventListener("click", () => window.print());
document.querySelectorAll("[data-confirm]").forEach(form => {
  form.addEventListener("submit", event => {
    if (form.dataset.confirmed === "true") {
      delete form.dataset.confirmed;
      return;
    }
    const message = form.dataset.confirm;
    if (typeof HTMLDialogElement !== "function") {
      if (!window.confirm(message)) event.preventDefault();
      return;
    }
    event.preventDefault();
    const submitter = event.submitter || null;
    const dialog = document.createElement("dialog");
    dialog.className = "admin-modal";
    const heading = document.createElement("h2");
    heading.textContent = "Confirm action";
    const copy = document.createElement("p");
    copy.textContent = message;
    const actions = document.createElement("div");
    actions.className = "actions";
    const cancelBtn = document.createElement("button");
    cancelBtn.type = "button";
    cancelBtn.className = "button outline compact";
    cancelBtn.textContent = "Cancel";
    const confirmBtn = document.createElement("button");
    confirmBtn.type = "button";
    confirmBtn.className = "button danger-button compact";
    confirmBtn.textContent = "Confirm";
    actions.append(cancelBtn, confirmBtn);
    dialog.append(heading, copy, actions);
    document.body.append(dialog);
    cancelBtn.addEventListener("click", () => dialog.close());
    confirmBtn.addEventListener("click", () => {
      dialog.close();
      form.dataset.confirmed = "true";
      if (typeof form.requestSubmit === "function") form.requestSubmit(submitter);
      else form.submit();
    });
    dialog.addEventListener("close", () => dialog.remove());
    dialog.showModal();
  });
});
const pushForm = document.querySelector("#push-controls");
if (pushForm) {
  const status = document.querySelector("#push-status");
  const buttons = [...pushForm.querySelectorAll("[data-push]")];
  const postSubscription = async payload => {
    const response = await fetch(pushForm.dataset.endpoint, {
      method:"POST", credentials:"same-origin",
      headers:{"Content-Type":"application/json","X-CSRFToken":pushForm.elements.csrfmiddlewaretoken.value},
      body:JSON.stringify(payload),
    });
    if (!response.ok) throw new Error("The browser subscription could not be saved.");
  };
  for (const button of buttons) button.addEventListener("click", async () => {
    buttons.forEach(control => control.disabled = true);
    status.textContent = "Updating browser notification settings…";
    try {
      if (!window.isSecureContext || !("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
        throw new Error("This browser or connection does not support push notifications.");
      }
      const enable = button.dataset.push === "enable";
      if (enable && await Notification.requestPermission() !== "granted") {
        throw new Error("Notification permission was not granted. You can change it in your browser settings.");
      }
      await navigator.serviceWorker.register("/service-worker.js");
      const worker = await navigator.serviceWorker.ready;
      let sub = await worker.pushManager.getSubscription();
      if (enable) {
        const key = pushForm.dataset.key;
        const base64 = (key + "=".repeat((4 - key.length % 4) % 4)).replace(/-/g, "+").replace(/_/g, "/");
        sub ||= await worker.pushManager.subscribe({userVisibleOnly:true,
          applicationServerKey:Uint8Array.from(atob(base64), chr => chr.charCodeAt(0))});
        await postSubscription(sub.toJSON());
      } else if (sub) {
        await postSubscription({endpoint:sub.endpoint,disable:true});
        await sub.unsubscribe();
      }
      status.textContent = enable ? "Browser notifications enabled." : "Browser notifications disabled.";
    } catch (error) {
      status.textContent = error.message;
    } finally {
      buttons.forEach(control => control.disabled = false);
    }
  });
}

document.querySelectorAll("[data-password-toggle]").forEach(button => {
  const input = document.getElementById(button.getAttribute("aria-controls"));
  const showLabel = button.getAttribute("aria-label") || button.textContent;
  button.hidden = false;
  button.setAttribute("aria-pressed", "false");
  button.addEventListener("click", () => {
    const reveal = input.type === "password";
    input.type = reveal ? "text" : "password";
    button.setAttribute("aria-pressed", String(reveal));
    const label = reveal ? "Hide password" : showLabel;
    if (button.hasAttribute("aria-label")) button.setAttribute("aria-label", label);
    else button.textContent = label;
  });
});

const themePreference = document.querySelector("#id_theme");
themePreference?.form?.addEventListener("submit", () => {
  try { localStorage.setItem(document.documentElement.dataset.themeKey, themePreference.value); } catch (error) {}
});

const monthSummary = document.querySelector("[data-month-summary]");
if (monthSummary) {
  fetch("/api/v1/reports/monthly/", {credentials: "same-origin"})
    .then(response => {
      if (!response.ok) throw new Error();
      return response.json();
    })
    .then(({counts}) => {
      monthSummary.textContent = counts.taken + " taken · " + counts.skipped + " skipped · " + counts.missed + " missed";
    })
    .catch(() => { monthSummary.textContent = "Monthly totals unavailable."; });
}

const readAll = document.querySelector("#read-all");
readAll?.addEventListener("submit", async event => {
  event.preventDefault();
  const button = readAll.querySelector("button");
  if (button.disabled) return;
  const feedback = document.querySelector("#read-feedback");
  const badges = [...document.querySelectorAll("[data-unread]:not([hidden])")];
  const payload = new FormData(readAll);
  payload.set("action", "read-all");
  button.disabled = true;
  readAll.setAttribute("aria-busy", "true");
  badges.forEach(badge => badge.hidden = true);
  feedback.textContent = "Saving changes…";
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 12000);
  try {
    const response = await fetch(readAll.getAttribute("action"), {
      method: "POST", body: payload, credentials: "same-origin", redirect: "error",
      headers: {"Accept": "application/json"}, signal: controller.signal,
    });
    if (!response.ok || (await response.json()).ok !== true) throw new Error();
    feedback.textContent = "All notifications marked as read.";
  } catch {
    badges.forEach(badge => badge.hidden = false);
    feedback.textContent = "Could not confirm the change. Refresh or try again.";
  } finally {
    clearTimeout(timer);
    button.disabled = false;
    readAll.removeAttribute("aria-busy");
  }
});

// Keep submitter names and values in the native request, including export actions.
document.addEventListener("submit", event => {
  const form = event.target;
  if (event.defaultPrevented || form.method !== "post" || form.target === "_blank" ||
      form.querySelector('[name="download"]') || (form.getAttribute("action") || location.pathname).includes("/reports/")) return;
  if (form.dataset.sending) {
    event.preventDefault();
    return;
  }
  form.dataset.sending = "true";
  form.setAttribute("aria-busy", "true");
  const status = document.createElement("span");
  status.dataset.submitStatus = "true";
  status.setAttribute("role", "status");
  status.textContent = "Please wait…";
  form.append(status);
});
window.addEventListener("pageshow", () => {
  document.querySelectorAll("form[data-sending]").forEach(form => {
    delete form.dataset.sending;
    form.removeAttribute("aria-busy");
    form.querySelector("[data-submit-status]")?.remove();
  });
});
