"use strict";

const $ = id => document.getElementById(id);
const esc = value => String(value).replace(/[&<>"']/g, c => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
})[c]);
const icon = name => `<svg class="ic" aria-hidden="true"><use href="/icons.svg#${name}"/></svg>`;
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const viewKey = "tidyturn.view";
let settings, weekend, draft, editIndex, busy = false, toastTimer;
let view = matchMedia("(max-width: 640px)").matches ? "0" : "both";
try {
  const saved = localStorage.getItem(viewKey);
  if (["0", "1", "both"].includes(saved)) view = saved;
} catch { /* Storage is optional. */ }

function show(id, text) {
  $(id).textContent = text || "";
  $(id).hidden = !text;
}

function toast(text) {
  clearTimeout(toastTimer);
  $("toast").textContent = text;
  toastTimer = setTimeout(() => $("toast").textContent = "", 3000);
}

function confirmAction(title, body, action) {
  const dialog = $("confirm");
  $("confirm-title").textContent = title;
  $("confirm-text").textContent = body;
  $("confirm-action").textContent = action;
  dialog.returnValue = "";
  dialog.showModal();
  return new Promise(resolve => dialog.addEventListener("close",
    () => resolve(dialog.returnValue === "yes"), { once: true }));
}

async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
  }).catch(() => { throw new Error("Couldn’t reach TidyTurn. Check that the local server is running."); });
  const data = await response.json().catch(() => ({}));
  if (!response.ok || !data.ok) throw new Error(data.error || "TidyTurn couldn’t complete that request.");
  return data.result;
}

// Keep writes and weekend navigation in order. A failed read never silently
// replaces the last working schedule with an empty list.
async function request(work, errorId) {
  if (busy) return;
  busy = true;
  $("error").hidden = true;
  if (errorId) show(errorId);
  document.body.classList.add("busy");
  try {
    await work();
  } catch (error) {
    if (errorId) {
      if (errorId === "catalog-error") $("save-bar").hidden = false;
      show(errorId, error.message);
      const box = $(errorId);
      box.scrollIntoView({ behavior: reduced.matches ? "instant" : "smooth", block: "center" });
      box.focus();
    } else {
      $("error").firstElementChild.textContent = error.message;
      $("error").hidden = false;
      $("retry").focus();
    }
  } finally {
    document.body.classList.remove("busy");
    busy = false;
  }
}

const dateKey = date => [date.getFullYear(), String(date.getMonth()+1).padStart(2,"0"),
  String(date.getDate()).padStart(2,"0")].join("-");
const localDate = key => new Date(key + "T12:00:00");
function shift(key, days) {
  const date = localDate(key);
  date.setDate(date.getDate() + days);
  return dateKey(date);
}
function currentWeekend() {
  const today = new Date();
  return shift(dateKey(today), today.getDay() === 0 ? -1 : 6 - today.getDay());
}
function weekendLabel(key) {
  const sat = localDate(key), sun = localDate(shift(key, 1));
  const month = d => d.toLocaleString("en-US", { month: "long" });
  const start = month(sat) + " " + sat.getDate();
  if (sat.getFullYear() !== sun.getFullYear()) return start + ", " + sat.getFullYear() + " – January 1, " + sun.getFullYear();
  return start + "–" + (month(sat) === month(sun) ? "" : month(sun)+" ") + sun.getDate() + ", " + sun.getFullYear();
}
function fmt(minutes) {
  const h = Math.floor(minutes/60), m = minutes%60;
  return h ? h + " hr" + (m ? " " + m + " min" : "") : m + " min";
}
function room(area) {
  const symbol = /kitchen/i.test(area) ? "kitchen" : /bath/i.test(area) ? "bath"
    : /bed|laundry/i.test(area) ? "bed" : /common|living/i.test(area) ? "sofa" : "house";
  return icon(symbol) + esc(area);
}

// The two illustrated markers stay with the same person when names change.
const defaults = [{color:"#a582ed",icon:"flower"}, {color:"#ffa244",icon:"sun"}];
const profile = i => settings.profiles?.[i] || defaults[i];
function avatar({icon, color}) {
  const petals = Array.from({length: 8}, (_, n) =>
    `<ellipse cx="26" cy="12" rx="8.4" ry="10.4" transform="rotate(${45*n} 26 26)"/>`).join("");
  const shapes = {
    flower: petals + '<circle cx="26" cy="26" r="15"/>',
    sun: '<path d="M26 2Q28 0 33 9Q46 3 44 17Q58 20 47 29Q56 41 41 40Q41 54 30 46Q22 58 17 45Q3 50 9 36Q-5 32 6 24Q-1 11 13 14Q13 0 23 9Z"/>',
    heart: '<path d="M26 48C-21 17 12 -7 26 12C40 -7 73 17 26 48"/>',
    cat: '<path d="M5 23L5 5Q6 1 17 11Q26 8 35 11Q47 1 47 5L47 23C57 55 -5 55 5 23"/>',
    star: '<path d="M22 5Q26 -3 30 5L36 15L47 17Q55 18 49 25L41 33L43 45Q44 51 37 48L26 42L15 48Q8 51 9 45L11 33L3 25Q-3 18 5 17L16 15Z"/>',
    cloud: '<path d="M13 43C-4 43 -4 20 10 19C11 0 39 0 40 18C56 18 56 43 39 43Z"/>'
  };
  const shape = `<g fill="${color}">${shapes[icon]}</g>`;
  return `<svg class="avatar" style="--badge:${color}" viewBox="0 0 52 52" aria-hidden="true">${shape}
    <g fill="var(--face)"><ellipse cx="20" cy="24" rx="1.6" ry="2.8"/><ellipse cx="32" cy="24" rx="1.6" ry="2.8"/></g>
    <path d="M21 31q5 5 10 0" fill="none" stroke="var(--face)" stroke-width="2" stroke-linecap="round"/>
    <g fill="#f47d71" opacity=".65"><ellipse cx="15" cy="29" rx="3" ry="1.9"/><ellipse cx="37" cy="29" rx="3" ry="1.9"/></g></svg>`;
}

function renderWho() {
  $("who").innerHTML = ["both", "0", "1"].map(key => {
    const name = key === "both" ? "Both" : esc(settings.members[key]);
    const mark = key === "both" ? icon("users") : `<i style="background:${profile(key).color}" aria-hidden="true"></i>`;
    return `<button data-who="${key}" aria-pressed="${view === key}" title="${name}">${mark}<span>${name}</span></button>`;
  }).join("");
}

function setView(key) {
  view = key;
  try { localStorage.setItem(viewKey, view); } catch { /* Private browsing. */ }
  for (const button of $("who").children) button.setAttribute("aria-pressed", button.dataset.who === key);
  renderLists();
}

const expanded = new Set();
function choreHtml(item, person) {
  const id = esc(item.id), uid = "task-" + person + "-" + id;
  const missed = item.missed_last_time && !item.done ? "Missed last weekend" : "";
  const once = item.frequency.type === "once";
  const note = item.carried_from ? "From " + localDate(item.carried_from).toLocaleDateString("en-US",
    {month:"short", day:"numeric"}) : missed;
  const details = item.details || once;
  const open = expanded.has(id);
  return `<div class="chore${item.done ? " done" : ""}">
    <input id="${uid}" type="checkbox" data-task="${id}" ${item.done ? "checked" : ""}>
    <label for="${uid}">
      <span><span class="title">${esc(item.name)}</span>
        <span class="meta">${room(item.area)}${once ? " · One-time" : ""}</span>
        ${note ? `<span class="missed">${note}</span>` : ""}</span>
      <span class="min">${item.minutes} min</span>
    </label>
    ${item.carried_from ? `<button class="letgo" data-letgo="${id}" ${item.done ? "disabled" : ""}>Let it go</button>` : ""}
    ${details ? `<button class="how" id="toggle-${uid}" data-how="${id}" aria-expanded="${open}"
      aria-controls="how-${uid}" aria-label="Details for ${esc(item.name)}">${icon("down")}</button>
      <div class="instructions" id="how-${uid}" ${open ? "" : "hidden"}><div>${esc(item.details || "")}</div>
      ${once ? `<button data-edit-once="${id}">${icon("pencil")}Edit chore</button>` : ""}</div>` : ""}
    </div>`;
}

function visible(task) {
  switch ($("filter").value) {
    case "todo": return !task.done;
    case "done": return task.done;
    case "must": return task.priority === "must";
    case "optional": return task.priority === "optional";
    default: return true;
  }
}
function group(person, index, key, title) {
  const items = person[key].filter(visible);
  if (!items.length) return "";
  const total = items.reduce((sum, task) => sum + task.minutes, 0);
  return `<section class="group ${key}">
    <h3>${title}<span>${fmt(total)}</span></h3>
    ${items.map(item => choreHtml(item, index)).join("")}</section>`;
}
function personCard(person, index, previous) {
  const p = person.progress;
  const count = p.required_done + " of " + p.required_total;
  const progress = p.required_total ? 100*p.required_done/p.required_total : 0;
  const status = {
    tight: "Optional chores would exceed the time target.",
    light: p.required_total ? "A light weekend" : ""
  }[person.status];
  const groups = group(person,index,"must","Must do") + group(person,index,"carried","Carried over") +
    group(person,index,"optional","Optional");
  const empty = p.required_total + p.optional_total === 0;
  const message = empty ? "Nothing due this weekend." : $("filter").value === "done"
    ? "No completed chores yet." : $("filter").value === "todo" ? "All caught up!" : "No matching chores.";
  return `<article class="card person-${index}" style="--badge:${profile(index).color}" aria-labelledby="member-${index}">
    <header class="card-head">
      ${avatar(profile(index))}
      <div><h2 id="member-${index}">${esc(person.name)}</h2>
        <p>${p.required_total ? count + " must-dos complete" : "No must-do chores"}</p></div>
      <span class="remaining ${p.finished ? "finished" : ""}">${p.finished ? icon("check") + "All done" :
        icon("clock") + fmt(p.remaining_minutes) + " left"}</span>
      ${p.required_total ? `<div class="track" role="progressbar" aria-label="${esc(person.name)}’s must-do chores"
        aria-valuemin="0" aria-valuemax="${p.required_total}" aria-valuenow="${p.required_done}" aria-valuetext="${count} must-do chores complete">
        <div class="fill" style="--from:${previous ?? progress}%;width:${progress}%"></div></div>` : ""}
      ${status ? `<p class="flag">${status}</p>` : ""}
    </header>
    ${groups || `<p class="empty">${message}</p>`}
    </article>`;
}

function renderLists(update = false) {
  const previous = {};
  if (update) {
    weekend.people.forEach((_, i) => {
      const fill = document.querySelector(".person-" + i + " .fill");
      if (fill) previous[i] = parseFloat(fill.style.width);
    });
  }
  $("lists").classList.toggle("single", view !== "both");
  $("lists").innerHTML = weekend.people.map((p,i) =>
    view === "both" || view === String(i) ? personCard(p, i, previous[i]) : "").join("");
  $("lists").setAttribute("aria-busy", "false");
  if (!update && !reduced.matches && $("lists").dataset.ready) $("lists").animate([
    {opacity: .45, transform: "translateY(5px)"}, {opacity: 1, transform: "none"}
  ], {duration: 190, easing:"ease-out"});
  $("lists").dataset.ready = "true";
  const over = weekend.people.filter(p => p.status === "over");
  show("over-notice", over.length ? over.map(p => p.name).join(" and ") +
    (over.length === 1 ? " has" : " have") + " more than " + fmt(weekend.budget.max) +
    " of must-do chores. All chores are still listed." : "");
}

async function loadWeekend(key) {
  const result = await api("/api/open", { date: key });
  if (weekend?.saturday !== key) expanded.clear();
  weekend = result;
  const today = currentWeekend();
  $("weekend-title").textContent = key === today ? "This weekend" : key === shift(today,7)
    ? "Next weekend" : key === shift(today,-7) ? "Last weekend" : "Weekend plan";
  $("weekend-dates").textContent = weekendLabel(key);
  $("today").hidden = key === today;
  $("prev").disabled = key <= "2024-01-06";
  $("next").disabled = key >= "9999-12-25";
  $("add").disabled = settings.catalog.length >= 500;
  $("add").title = $("add").disabled ? "Catalog full. Remove a chore to add another." : "";
  $("settings-btn").disabled = false;
  renderWho();
  renderLists();
}

$("who").onclick = event => {
  const button = event.target.closest("button");
  if (button && view !== button.dataset.who) setView(button.dataset.who);
};
$("filter").onchange = () => {
  $("filter-label").textContent = $("filter").selectedOptions[0].text;
  if (weekend) renderLists();
};
$("prev").onclick = () => request(() => loadWeekend(shift(weekend.saturday,-7)));
$("next").onclick = () => request(() => loadWeekend(shift(weekend.saturday,7)));
$("today").onclick = () => request(async () => {
  await loadWeekend(currentWeekend());
  $("weekend-title").focus();
});

async function updateTask(control, action, params) {
  const boxes = [...$("lists").querySelectorAll("[data-task]")];
  const position = boxes.indexOf(control.closest(".chore").querySelector("input"));
  await request(async () => {
    weekend = await api("/api/" + action, {date:weekend.saturday, ...params});
    const focus = document.activeElement;
    const restore = $("lists").contains(focus);
    renderLists(true);
    if (params.done && !reduced.matches) {
      $(control.id)?.animate([{scale:1}, {scale:1.14}, {scale:1}], {duration:220});
    }
    if (restore) {
      const current = $("lists").querySelectorAll("[data-task]");
      ($(focus.id) || current[Math.min(position, current.length-1)] || $("filter")).focus({preventScroll:true});
    }
    $("updates").textContent = action === "let_go" ? "Carryover dismissed." :
      weekend.people.map(p => p.name + ", " + fmt(p.progress.remaining_minutes) + " left.").join(" ");
  });
}
$("lists").onchange = async event => {
  const box = event.target;
  if (!box.matches("[data-task]")) return;
  const before = !box.checked;
  await updateTask(box, "tick", {taskId:box.dataset.task, done:box.checked});
  if (box.isConnected) box.checked = before;
};
$("lists").onclick = async event => {
  const button = event.target.closest("button");
  if (!button || busy) return;
  const { how, letgo, editOnce } = button.dataset;
  if (how) {
    const panel = $(button.getAttribute("aria-controls"));
    if (panel.hidden) expanded.add(how);
    else expanded.delete(how);
    panel.hidden = !panel.hidden;
    button.setAttribute("aria-expanded", !panel.hidden);
  }
  if (letgo && await confirmAction("Let this chore go?", "It will leave the carryover list. Its regular schedule won’t change.", "Let it go")) {
    updateTask(button, "let_go", {taskId:letgo});
  }
  if (editOnce) editTask(settings.catalog.findIndex(t => t.id === editOnce));
};

// Catalog changes stay in a draft until the household saves the batch.
const catalogIsDirty = () => draft != null && JSON.stringify(draft) !== JSON.stringify(settings.catalog);
function scheduleLabel(task) {
  const f = task.frequency;
  if (f.type === "once") return weekendLabel(f.date) + " · " + settings.members[f.owner];
  if (f.type === "every_n_weeks") return "Every " + f.weeks + " weeks";
  return f.type === "weekly" ? "Every weekend" : "Once a month";
}

function renderCatalog() {
  const search = $("query").value.trim().toLowerCase();
  const filter = $("category").value;
  const rows = draft.map((task,index) => ({task,index})).filter(({task}) => {
    const once = task.frequency.type === "once";
    const match = filter === "all" || filter === task.priority || (filter === "once" && once)
      || (filter === "repeat" && !once) || (filter === "paused" && task.enabled === false);
    return match && [task.name, task.area, task.details].join(" ").toLowerCase().includes(search);
  });
  const sort = $("sort").value;
  if (sort !== "default") rows.sort(({task:a}, {task:b}) =>
    sort === "minutes" ? b.minutes - a.minutes : a[sort].localeCompare(b[sort]));
  $("matches").textContent = rows.length + (rows.length === 1 ? " chore" : " chores");
  $("catalog-rows").innerHTML = rows.map(({task:t,index}) => `
    <div class="catalog-row">
      <button class="edit-row" data-edit="${index}" aria-label="Edit ${esc(t.name)}">
        <span><span class="title">${esc(t.name)}</span><span class="meta">${room(t.area)}</span></span>
        <span class="repeat">${esc(scheduleLabel(t))}</span>
        <span class="tag ${t.priority}">${t.enabled === false ? "Paused" : t.priority === "must" ? "Must do" : "Optional"}</span>
        <span class="min">${t.minutes} min</span>${icon("pencil")}
      </button>
      <button class="delete" data-delete="${index}" aria-label="Remove ${esc(t.name)}">${icon("trash")}</button>
    </div>`).join("") || `<p class="empty">${draft.length ? "No matches. Try a different search or filter." : "No chores yet. Add one to start your schedule."}</p>`;
  $("save-bar").hidden = !catalogIsDirty();
  $("catalog-add").disabled = draft.length >= 500;
  $("catalog-add").title = $("catalog-add").disabled ? "Catalog full. Remove a chore to add another." : "";
}
function resetSearch() {
  $("query").value = "";
  $("category").value = "all";
  $("sort").value = "default";
}
$("category").onchange = $("sort").onchange = $("query").oninput = renderCatalog;
$("catalog-rows").onclick = async event => {
  const button = event.target.closest("button");
  if (!button || busy) return;
  if ("edit" in button.dataset) return editTask(Number(button.dataset.edit));
  const index = Number(button.dataset.delete);
  if (!await confirmAction("Remove chore?", "“" + draft[index].name + "” will be removed when you save the catalog.", "Remove")) return;
  draft.splice(index,1);
  renderCatalog();
  ($("catalog-rows").querySelector(".edit-row") || $("catalog-add")).focus({preventScroll:true});
};

function changePage(catalog, focus = true) {
  const page = catalog ? "catalog" : "weekend";
  if (catalog) {
    draft = settings.catalog.slice();
    resetSearch();
    show("catalog-error");
    renderCatalog();
  } else draft = null;
  $("catalog-panel").hidden = !catalog;
  $("weekend").hidden = catalog;
  $("catalog-btn").setAttribute("aria-current", catalog ? "page" : "false");
  $("home").setAttribute("aria-current", catalog ? "false" : "page");
  document.title = catalog ? "Chore catalog · TidyTurn" : "TidyTurn";
  if (focus) {
    window.scrollTo(0,0);
    $(page+"-title").focus({preventScroll:true});
  }
}
async function navigate(catalog, fromHistory = false) {
  if (catalog === !!draft) return;
  if (!weekend || busy || (catalogIsDirty() && !await confirmAction("Discard unsaved changes?",
      "Your saved catalog will stay as it is.", "Discard"))) {
    if (fromHistory) history.replaceState(null, "", draft ? "#catalog" : "#weekend");
    return;
  }
  if (!fromHistory) history.pushState(null, "", catalog ? "#catalog" : "#weekend");
  changePage(catalog);
}
document.querySelectorAll(".top a").forEach(link => {
  link.onclick = event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    navigate(link.hash === "#catalog");
  };
});
window.onpopstate = () => navigate(location.hash === "#catalog", true);
window.onbeforeunload = event => {
  if (catalogIsDirty()) {
    event.preventDefault();
    event.returnValue = "";
  }
};
$("catalog-cancel").onclick = () => navigate(false);
$("catalog-save").onclick = () => saveCatalog(draft, "catalog-error");
$("catalog-reset").onclick = async () => {
  if (await confirmAction("Restore the starter list?", "This immediately replaces all chores, including one-time chores and unsaved edits.", "Restore list")) {
    saveCatalog(null, "catalog-error");
  }
};
$("catalog-json").onclick = () => {
  $("catalog-text").value = JSON.stringify(draft, null, 2);
  show("json-error");
  $("json-dialog").showModal();
  $("catalog-text").select();
};
$("json-form").onsubmit = async event => {
  event.preventDefault();
  let parsed;
  try {
    parsed = JSON.parse($("catalog-text").value);
  } catch {
    return show("json-error", "Invalid JSON. Check the brackets, quotes and commas.");
  }
  if (!Array.isArray(parsed) && !Array.isArray(parsed?.tasks)) return show("json-error", "Paste a chore list.");
  // Only render imported values after normalization and validation on the server.
  if (await confirmAction("Replace the catalog?", "The pasted list will replace all saved chores and pending edits.", "Replace list")) {
    saveCatalog(parsed, "json-error");
  }
};

// One editor for direct weekend additions and staged catalog changes.
function updateRule() {
  const kind = $("type").value;
  const once = kind === "once", repeat = kind === "every_n_weeks";
  $("one-time").hidden = !once;
  $("interval").hidden = !repeat;
  $("saturday").disabled = $("owner").disabled = !once;
  $("weeks").disabled = $("phase").disabled = !repeat;
  $("phase").max = Math.max(1, Number($("weeks").value)-1);
  $("rule").textContent = {
    once: "Choose a Saturday. This chore won’t repeat or carry over.",
    weekly: "TidyTurn splits recurring chores between both people automatically.",
    monthly: "TidyTurn picks the lightest weekend each month.",
    every_n_weeks: "Phase shifts the schedule by 0 to " + $("phase").max + " weeks from January 6, 2024."
  }[kind];
}
$("type").onchange = $("weeks").oninput = updateRule;
function editTask(index = -1) {
  if (busy) return;
  editIndex = index;
  const task = (draft || settings.catalog)[index];
  const freq = task?.frequency;
  $("editor-title").textContent = task ? "Edit chore" : "Add chore";
  $("apply").textContent = draft ? (task ? "Apply changes" : "Add to draft") : (task ? "Save chore" : "Add chore");
  $("areas").innerHTML = [...new Set((draft || settings.catalog).map(t => t.area))].map(a => `<option value="${esc(a)}"></option>`).join("");
  $("owner").innerHTML = settings.members.map((name,i) => `<option value="${i}">${esc(name)}</option>`).join("");
  const [a,b] = weekend.people.map(p => p.progress.remaining_minutes);
  $("owner").value = freq?.owner ?? (view === "both" ? Number(a > b) : view);
  $("saturday").value = freq?.date || weekend.saturday;
  $("task-name").value = task?.name || "";
  $("area").value = task?.area || "";
  $("details").value = task?.details || "";
  $("minutes").value = task?.minutes ?? 15;
  $("priority").value = task?.priority || (draft ? "optional" : "must");
  $("type").value = freq?.type || (draft ? "weekly" : "once");
  $("weeks").value = freq?.weeks ?? 4;
  $("phase").value = freq?.phase ?? 0;
  $("enabled-label").hidden = !task;
  $("enabled").checked = task?.enabled !== false;
  updateRule();
  show("edit-error");
  $("editor").showModal();
}
$("add").onclick = $("catalog-add").onclick = () => editTask();
$("edit-form").onsubmit = event => {
  event.preventDefault();
  const list = draft || settings.catalog;
  const name = $("task-name").value.trim();
  if (!name) {
    $("task-name").focus();
    return show("edit-error", "Enter a chore name.");
  }
  const frequency = { type: $("type").value };
  if (frequency.type === "once") {
    frequency.date = $("saturday").value;
    frequency.owner = Number($("owner").value);
  } else if (frequency.type === "every_n_weeks") {
    frequency.weeks = Number($("weeks").value);
    frequency.phase = Number($("phase").value);
  }
  const task = {id: list[editIndex]?.id || "chore-" + crypto.randomUUID(), name,
    area: $("area").value.trim() || "Around the home", minutes: Number($("minutes").value),
    priority: $("priority").value, frequency, enabled: $("enabled").checked};
  if ($("details").value.trim()) task.details = $("details").value.trim();
  const updated = list.slice();
  const index = editIndex < 0 ? list.length : editIndex;
  updated[index] = task;
  if (!draft) return saveCatalog(updated, "edit-error", task);
  draft = updated;
  $("editor").close();
  show("catalog-error");
  renderCatalog();
  let row = document.querySelector(`[data-edit="${index}"]`);
  if (!row) {
    resetSearch();
    renderCatalog();
    row = document.querySelector(`[data-edit="${index}"]`);
  }
  row.focus({preventScroll:true});
  row.scrollIntoView({block:"center", behavior:reduced.matches ? "instant" : "smooth"});
  toast(catalogIsDirty() ? "Draft updated" : "No pending changes");
};

async function saveCatalog(list, errorId, task) {
  await request(async () => {
    settings = list === null ? await api("/api/catalog/reset", {}) : await api("/api/catalog", {catalog:list});
    $("editor").close();
    $("json-dialog").close();
    if (draft) changePage(true);
    if (task) {
      $("filter").value = "all";
      $("filter-label").textContent = "All chores";
      if (task.frequency.type === "once" && view !== "both") setView(String(task.frequency.owner));
    }
    await reloadSchedule(task?.frequency.date);
    if (!$("error").hidden) return;
    if (!task) return toast(list === null ? "Starter list restored" : "Catalog saved");
    const owner = weekend.people.findIndex(p => [...p.must, ...p.optional].some(t => t.id === task.id));
    if (!task.enabled) toast("Chore paused");
    else if (owner === -1) toast("Saved · Not due this weekend");
    else if (view !== "both" && String(owner) !== view) toast("Added to " + weekend.people[owner].name + "’s list");
    else toast(editIndex === -1 ? "Chore added" : "Chore saved");
  }, errorId);
}

// Saving has already succeeded here. A refresh failure needs a read retry,
// never a second submission of a new chore.
async function reloadSchedule(date = weekend.saturday) {
  try {
    await loadWeekend(date);
  } catch (error) {
    $("error").firstElementChild.textContent = "Saved, but the schedule couldn’t reload. " + error.message;
    $("error").hidden = false;
    $("add").disabled = true;
    $("lists").replaceChildren();
  }
}
async function refresh() {
  await request(async () => {
    settings = await api("/api/state");
    await loadWeekend(weekend?.saturday || currentWeekend());
    if (!draft) changePage(location.hash === "#catalog", false);
  });
}
$("retry").onclick = refresh;
const symbols = ["flower", "sun", "heart", "cat", "star", "cloud"];
function renderProfiles() {
  $("profiles").innerHTML = settings.members.map((name, i) => {
    const person = profile(i);
    const label = i ? "Second person" : "First person";
    return `<fieldset class="profile">
      <legend class="sr">${label}</legend>
      <div class="preview">${avatar(person)}</div>
      <label>Name<input id="name-${i ? "b" : "a"}" aria-label="${label} name" required maxlength="30" autocomplete="off" value="${esc(name)}"></label>
      <label>Color<input id="color-${i}" aria-label="${label} color" type="color" value="${person.color}"></label>
      <div class="symbols">${symbols.map(icon => `<label>
        <input class="sr" type="radio" name="icon-${i}" aria-label="${icon}" value="${icon}" ${person.icon === icon ? "checked" : ""}>
        ${avatar({icon,color:person.color})}</label>`).join("")}</div>
    </fieldset>`;
  }).join("");
}
function readProfiles() {
  return [0,1].map(i => ({color:$("color-"+i).value, icon:$("settings-form").elements["icon-"+i].value}));
}
$("profiles").oninput = event => {
  if (event.target.type === "text") return;
  readProfiles().forEach((person,i) => {
    const row = $("profiles").children[i];
    row.querySelector(".preview").innerHTML = avatar(person);
    row.querySelectorAll(".symbols svg").forEach((svg,j) => {
      svg.outerHTML = avatar({color:person.color, icon:symbols[j]});
    });
  });
};
$("settings-btn").onclick = () => {
  renderProfiles();
  $("budget-min").value = settings.budget.min;
  $("budget-max").value = settings.budget.max;
  show("settings-error");
  $("settings").showModal();
};
$("settings-form").onsubmit = event => {
  event.preventDefault();
  const members = [$("name-a").value.trim(), $("name-b").value.trim()];
  const budget = {min: Number($("budget-min").value), max:Number($("budget-max").value)};
  if (members.includes("") || members[0].toLowerCase() === members[1].toLowerCase()) {
    $("name-b").focus();
    return show("settings-error", "Enter two different names.");
  }
  if (budget.max < budget.min) {
    $("budget-max").focus();
    return show("settings-error", "The maximum must be at least the minimum.");
  }
  request(async () => {
    settings = await api("/api/settings", {members, budget, profiles:readProfiles()});
    $("settings").close();
    if (draft) renderCatalog();
    toast("Settings saved");
    await reloadSchedule();
  }, "settings-error");
};
document.querySelectorAll("dialog").forEach(dialog => {
  dialog.oncancel = event => { if (busy) event.preventDefault(); };
  const cancel = dialog.querySelector("[data-close]");
  if (cancel) cancel.onclick = () => { if (!busy) dialog.close(); };
});
refresh();
