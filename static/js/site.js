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
  add.textContent = document.documentElement.lang === 'te' ? '+ సమయం చేర్చండి' : '+ Add time';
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
    remove.textContent = document.documentElement.lang === 'te' ? 'తొలగించు' : 'Remove';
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


// Calling codes from phonenumberslite. Keep the region as the option value
// because several countries share the same international prefix.
for (const phone of document.querySelectorAll('input[name="mobile"]')) {
  if (!Intl.DisplayNames || phone.type === 'hidden' || phone.disabled) continue;
  const codes = {"AC": 247, "AD": 376, "AE": 971, "AF": 93, "AG": 1, "AI": 1, "AL": 355, "AM": 374, "AO": 244, "AR": 54, "AS": 1, "AT": 43, "AU": 61, "AW": 297, "AX": 358, "AZ": 994, "BA": 387, "BB": 1, "BD": 880, "BE": 32, "BF": 226, "BG": 359, "BH": 973, "BI": 257, "BJ": 229, "BL": 590, "BM": 1, "BN": 673, "BO": 591, "BQ": 599, "BR": 55, "BS": 1, "BT": 975, "BW": 267, "BY": 375, "BZ": 501, "CA": 1, "CC": 61, "CD": 243, "CF": 236, "CG": 242, "CH": 41, "CI": 225, "CK": 682, "CL": 56, "CM": 237, "CN": 86, "CO": 57, "CR": 506, "CU": 53, "CV": 238, "CW": 599, "CX": 61, "CY": 357, "CZ": 420, "DE": 49, "DJ": 253, "DK": 45, "DM": 1, "DO": 1, "DZ": 213, "EC": 593, "EE": 372, "EG": 20, "EH": 212, "ER": 291, "ES": 34, "ET": 251, "FI": 358, "FJ": 679, "FK": 500, "FM": 691, "FO": 298, "FR": 33, "GA": 241, "GB": 44, "GD": 1, "GE": 995, "GF": 594, "GG": 44, "GH": 233, "GI": 350, "GL": 299, "GM": 220, "GN": 224, "GP": 590, "GQ": 240, "GR": 30, "GT": 502, "GU": 1, "GW": 245, "GY": 592, "HK": 852, "HN": 504, "HR": 385, "HT": 509, "HU": 36, "ID": 62, "IE": 353, "IL": 972, "IM": 44, "IN": 91, "IO": 246, "IQ": 964, "IR": 98, "IS": 354, "IT": 39, "JE": 44, "JM": 1, "JO": 962, "JP": 81, "KE": 254, "KG": 996, "KH": 855, "KI": 686, "KM": 269, "KN": 1, "KP": 850, "KR": 82, "KW": 965, "KY": 1, "KZ": 7, "LA": 856, "LB": 961, "LC": 1, "LI": 423, "LK": 94, "LR": 231, "LS": 266, "LT": 370, "LU": 352, "LV": 371, "LY": 218, "MA": 212, "MC": 377, "MD": 373, "ME": 382, "MF": 590, "MG": 261, "MH": 692, "MK": 389, "ML": 223, "MM": 95, "MN": 976, "MO": 853, "MP": 1, "MQ": 596, "MR": 222, "MS": 1, "MT": 356, "MU": 230, "MV": 960, "MW": 265, "MX": 52, "MY": 60, "MZ": 258, "NA": 264, "NC": 687, "NE": 227, "NF": 672, "NG": 234, "NI": 505, "NL": 31, "NO": 47, "NP": 977, "NR": 674, "NU": 683, "NZ": 64, "OM": 968, "PA": 507, "PE": 51, "PF": 689, "PG": 675, "PH": 63, "PK": 92, "PL": 48, "PM": 508, "PR": 1, "PS": 970, "PT": 351, "PW": 680, "PY": 595, "QA": 974, "RE": 262, "RO": 40, "RS": 381, "RU": 7, "RW": 250, "SA": 966, "SB": 677, "SC": 248, "SD": 249, "SE": 46, "SG": 65, "SH": 290, "SI": 386, "SJ": 47, "SK": 421, "SL": 232, "SM": 378, "SN": 221, "SO": 252, "SR": 597, "SS": 211, "ST": 239, "SV": 503, "SX": 1, "SY": 963, "SZ": 268, "TA": 290, "TC": 1, "TD": 235, "TG": 228, "TH": 66, "TJ": 992, "TK": 690, "TL": 670, "TM": 993, "TN": 216, "TO": 676, "TR": 90, "TT": 1, "TV": 688, "TW": 886, "TZ": 255, "UA": 380, "UG": 256, "US": 1, "UY": 598, "UZ": 998, "VA": 39, "VC": 1, "VE": 58, "VG": 1, "VI": 1, "VN": 84, "VU": 678, "WF": 681, "WS": 685, "XK": 383, "YE": 967, "YT": 262, "ZA": 27, "ZM": 260, "ZW": 263};
  const names = new Intl.DisplayNames([document.documentElement.lang || 'en'], {type:'region'});
  const countries = Object.keys(codes).map(region => {
    const flag = [...region].map(c => String.fromCodePoint(127397 + c.charCodeAt(0))).join('');
    return {region, text: flag + ' ' + names.of(region) + ' +' + codes[region]};
  }).sort((a,b) => a.text.slice(5).localeCompare(b.text.slice(5)));
  const search = document.createElement('input');
  search.type = 'search';
  search.placeholder = document.documentElement.lang === 'te' ? 'దేశం లేదా కోడ్' : 'Search country or code';
  search.setAttribute('aria-label', search.placeholder);
  const select = document.createElement('select');
  select.setAttribute('aria-label', search.placeholder);
  phone.before(search, select);
  phone.type = 'tel';
  phone.autocomplete = 'tel';
  function populate() {
    const matches = countries.filter(c => c.text.toLowerCase().includes(search.value.trim().toLowerCase()));
    select.replaceChildren(new Option('Choose country', ''), ...matches.map(c => new Option(c.text,c.region)));
  }
  populate();
  if (!phone.value) {
    select.value = 'IN';
    phone.value = '+91 ';
  }
  search.addEventListener('input', populate);
  select.addEventListener('change', () => {
    if (!select.value) return;
    const number = phone.value.replace(/[ ()-]/g,'');
    const old = Object.values(codes).sort((a,b) => b-a).find(n => number.startsWith('+'+n));
    phone.value = '+' + codes[select.value] + ' ' + (old ? number.slice(String(old).length+1) : number);
    phone.focus();
  });
  phone.addEventListener('input', () => {
    if (!phone.value.startsWith('+' + codes[select.value])) select.value = '';
  });
}
