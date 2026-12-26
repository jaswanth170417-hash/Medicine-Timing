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
if (event.key !== "Escape") return;
if (document.body.classList.contains("sidebar-open")) {
document.body.classList.remove("sidebar-open");
syncMenu();
menu?.focus();
}
if (publicMenu?.open) {
publicMenu.open = false;
publicMenu.querySelector("summary")?.focus();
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
const publicMenu = document.querySelector(".public-mobile-nav");
if (publicMenu) {
matchMedia("(max-width:960px)").addEventListener("change", () => { publicMenu.open = false; });
publicMenu.querySelector("nav").addEventListener("click", event => {
const link = event.target.closest('a[href^="#"]');
if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
publicMenu.open = false;
const section = document.getElementById(link.hash.slice(1));
if (section) {
section.tabIndex = -1;
section.focus({preventScroll: true});
}
});
}
const themeButtons = document.querySelectorAll("[data-theme-toggle]");
function syncThemeButtons() {
const dark = document.documentElement.dataset.theme === "dark";
themeButtons.forEach(button => button.setAttribute("aria-pressed", String(dark)));
}
syncThemeButtons();
themeButtons.forEach(button => button.addEventListener("click", () => {
const root = document.documentElement;
root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
try { localStorage.setItem(root.dataset.themeKey, root.dataset.theme); } catch (error) {}
syncThemeButtons();
document.dispatchEvent(new Event("themechange"));
}));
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

function setupDoseTimes(source) {
  const probe = document.createElement('input');
  probe.type = 'time';
  if (probe.type !== 'time') return;
  const initial = source.value.split(',').map(t => t.trim());
  if (source.value && initial.some(t => !/^([01]\d|2[0-3]):[0-5]\d$/.test(t))) return;
  const slots = document.createElement('datalist');
  slots.id = 'reminder-slots';
  for (let hour = 0; hour < 24; hour++) {
    for (const minute of ['00', '30']) {
      const option = document.createElement('option');
      option.value = String(hour).padStart(2, '0') + ':' + minute;
      slots.append(option);
    }
  }
  probe.setAttribute('list', slots.id);
  source.after(slots);
  const rows = document.createElement('div');
  const add = document.createElement('button');
  add.type = 'button';
  add.className = 'button outline';
  add.textContent = '+ Add time';
  const id = source.id;
  source.removeAttribute('id');
  source.type = 'hidden';
  source.after(rows, add);
  const help = document.getElementById(id + '_helptext');
  if (help) help.textContent = 'Choose a time for each reminder. You can add up to 24.';
  function sync() {
    const inputs = [...rows.querySelectorAll('input')];
    const seen = new Set();
    inputs.forEach((input, index) => {
      input.id = index ? id + '-' + index : id;
      input.setAttribute('aria-label', 'Reminder time ' + (index + 1));
      input.setCustomValidity(seen.has(input.value) ? 'Choose a different time.' : '');
      if (input.value) seen.add(input.value);
      input.nextElementSibling.hidden = inputs.length === 1;
    });
    source.value = inputs.map(input => input.value).join(', ');
    add.disabled = inputs.length >= 24;
  }
  function append(value) {
    const row = document.createElement('div');
    row.className = 'dose-time-row';
    const input = probe.cloneNode();
    input.required = true;
    input.value = value;
    input.addEventListener('input', sync);
    input.addEventListener('change', sync);
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'quiet';
    remove.textContent = 'Remove';
    remove.addEventListener('click', () => { row.remove(); sync(); add.focus(); });
    row.append(input, remove);
    rows.append(row);
    return input;
  }
  initial.forEach(append);
  sync();
  add.addEventListener('click', () => {
    const input = append('');
    sync();
    input.focus();
  });
}
document.querySelectorAll('form.structured-form input#id_times').forEach(setupDoseTimes);

document.querySelectorAll('[data-preview]').forEach(button => {
  button.addEventListener('click', () => {
    const done = button.getAttribute('aria-pressed') !== 'true';
    button.setAttribute('aria-pressed', String(done));
    button.closest('.home-preview-card').querySelector('li small').textContent = done ? 'Taken' : 'Scheduled reminder';
    button.querySelector('span').textContent = done ? 'Undo example' : 'Mark example dose as taken';
  });
});
document.querySelectorAll('.messages p').forEach(message => {
  const close = document.createElement('button');
  close.type = 'button';
  close.setAttribute('aria-label', 'Dismiss message');
  close.textContent = '×';
  close.addEventListener('click', () => message.remove());
  message.append(close);
});

// Show a placeholder only for slow, same-window navigation.
let skeletonTimer;
function endNavigation() {
  clearTimeout(skeletonTimer);
  document.body.classList.remove('changing-page');
}
window.addEventListener('pageshow', endNavigation);
document.addEventListener('click', event => {
  const link = event.target.closest('a[href]');
  if (!link || event.defaultPrevented || event.button || event.ctrlKey || event.metaKey ||
      event.shiftKey || event.altKey || link.target || link.hasAttribute('download') ||
      link.origin !== location.origin || link.pathname === location.pathname ||
      !link.matches('[data-nav],.dock a,.week-strip a')) return;
  endNavigation();
  skeletonTimer = setTimeout(() => {
    document.body.classList.add('changing-page');
    skeletonTimer = setTimeout(endNavigation, 4000);
  }, 320);
});
