"use strict";

const EPIC_STATUS = [["focus", "Fokus"], ["backlog", "Backlog"], ["paused", "Pausiert"], ["done", "Fertig"]];
const CATEGORIES = [["todo", "Offen"], ["doing", "In Arbeit"], ["done", "Fertig"]];
const PRIORITIES = [[1, "Dringend"], [2, "Hoch"], [3, "Mittel"], [4, "Niedrig"]];
const COLOR_NAMES = ["Rot", "Orange", "Grün", "Türkis", "Blau", "Violett", "Pink", "Grau"];
const ICONS = {
  home: ["M4 6h10", "M4 12h16", "M4 18h7"],
  sprint: ["M4 4h4v16H4z", "M10 4h4v10h-4z", "M16 4h4v13h-4z"],
  backlog: ["M4 4h16v5H4z", "M4 13h16v7H4z", "M9 16.5h6"],
  settings: ["M4 7h9", "M17 7h3", "M4 17h3", "M11 17h9", "M15 5v4", "M9 15v4"],
  plus: ["M12 5v14", "M5 12h14"],
  close: ["M6 6l12 12", "M18 6L6 18"],
  back: ["M15 5l-7 7 7 7"],
  edit: ["M4 20h4L19 9l-4-4L4 16z"],
  check: ["M5 12.5l4.5 4.5L19 7.5"],
  trash: ["M5 7h14", "M9 7V4h6v3", "M7 7l1 13h8l1-13"],
  search: ["M10.5 4a6.5 6.5 0 1 0 0 13a6.5 6.5 0 0 0 0-13", "M15.5 15.5L20 20"],
  dots: ["M6 12h.01", "M12 12h.01", "M18 12h.01"],
  grip: ["M9 6h.01", "M15 6h.01", "M9 12h.01", "M15 12h.01", "M9 18h.01", "M15 18h.01"],
  next: ["M5 12h14", "M13 6l6 6-6 6"],
  calendar: ["M4 6h16v14H4z", "M4 10h16", "M8 3v4", "M16 3v4"],
  subs: ["M4 5h6v6H4z", "M7 11v7h6", "M14 15h6v6h-6z"],
  story: ["M7 4h10v16l-5-4-5 4z"],
  panel: ["M4 5h16v14H4z", "M15 5v14"],
  help: ["M9 9a3 3 0 1 1 4 3c-.8.4-1 1-1 2", "M12 17.5h.01"],
  into: ["M12 4v12", "M7 11l5 5 5-5", "M5 20h14"],
  out: ["M12 16V4", "M7 9l5-5 5 5", "M5 20h14"],
  prio1: ["M6 11l6-6 6 6", "M6 18l6-6 6 6"],
  prio2: ["M6 15l6-6 6 6"],
  prio3: ["M6 9.5h12", "M6 14.5h12"],
  prio4: ["M6 9l6 6 6-6"],
};
const root = document.getElementById("app");
const notice = document.getElementById("notice");
const said = document.getElementById("said");
const toastBox = document.getElementById("toast");
let state = null;
let dragging = false;
let toastTimer = 0;
let sayTimer = 0;
let lastRoute = "";
let pressed = false;
let pending = false;
let drawn = 0;
let queue = Promise.resolve();
let detail = null;
let page = null;
let addingTo = null;
let lastEpic = null;
const openGroups = new Map();
const openWhileFiltering = new Map();
const NO_FILTER = { text: "", epic: "", priority: "", overdue: false };
const filters = { ...NO_FILTER };
const prefs = { panel: true, lanes: false, hideDone: false, ...readPrefs() };
const wide = window.matchMedia("(min-width:900px)");
const docked = window.matchMedia("(min-width:1200px)");
// Getippter, noch nicht gespeicherter Text. Liegt nur im Arbeitsspeicher und gehört owner.
let drafts = new Map();
let owner = null;
// Nach abgelaufener Sitzung: ausgefüllte Dialoge und die offene Story, bis sich owner wieder anmeldet
let parked = [];
let reopen = null;
let session = 0;
let requests = 0;
let adopted = 0;

function readPrefs() {
  try {
    return JSON.parse(localStorage.getItem("etappe.prefs")) || {};
  } catch {
    return {};
  }
}

function setPref(name, value) {
  prefs[name] = value;
  try {
    localStorage.setItem("etappe.prefs", JSON.stringify(prefs));
  } catch { /* privater Modus: gilt dann nur bis zum Neuladen */ }
  render();
}

function h(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else if (key === "value") node.value = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat(3).filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

// Weitere Klicks zählen nicht, solange die Anfrage läuft. Nach Erfolg ersetzt das Neuzeichnen den Knopf.
function once(action) {
  let busy = false;
  return async () => {
    if (busy) return;
    busy = true;
    busy = Boolean(await action());
  };
}

// Formular, das gesperrt ist, solange die Anfrage läuft. submit darf das Feld liefern, in dem es danach weitergeht.
function lockingForm(submit, ...children) {
  const form = h("form", {
    onsubmit: async (event) => {
      event.preventDefault();
      if (form.inert) return;
      const active = document.activeElement;
      let next = null;
      form.inert = true;
      try {
        next = await submit();
      } finally {
        form.inert = false;
      }
      if (next) next.focus();
      else if (form.contains(active) && document.activeElement === document.body) active.focus();
    },
  }, children);
  return form;
}

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  for (const d of ICONS[name]) {
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  return svg;
}

function toast(message, action, label = "Rückgängig") {
  toastBox.replaceChildren(h("span", null, message));
  if (action) {
    toastBox.append(h("button", { type: "button", onclick: () => { hideToast(); action(); } }, label));
  }
  hostToast();
  // Als Popover liegt die Meldung auch über offenen Dialogen
  toastBox.hidePopover();
  toastBox.showPopover();
  dodge();
  clearTimeout(toastTimer);
  toastTimer = setTimeout(hideToast, action ? 7000 : 3200);
  // Erst leeren und später füllen, sonst sagen Screenreader eine gleiche oder gerade umgezogene Meldung nicht an
  said.textContent = "";
  clearTimeout(sayTimer);
  sayTimer = setTimeout(() => { said.textContent = action ? `${message}. ${label} möglich.` : message; }, 100);
}

function hideToast() {
  const inside = toastBox.contains(document.activeElement);
  if (inside) document.activeElement.blur();
  toastBox.hidePopover();
  if (inside) recoverFocus(lastArea);
}

// Ein modaler Dialog sperrt alles außerhalb. Die Meldung zieht deshalb in den obersten um, ganz nach vorn,
// damit sie per Tastatur schnell erreichbar ist.
function hostToast() {
  const host = topDialog() || document.body;
  if (notice.parentNode === host) return;
  const shown = toastBox.matches(":popover-open");
  said.textContent = "";
  host.prepend(notice);
  if (shown) toastBox.showPopover();
  dodge();
}

// Schmale Fenster: Die Meldung rückt so weit hoch, bis sie keinen Knopf und keine Eingabe verdeckt.
// Breite Fenster und Dialoge haben einen festen freien Platz, siehe style.css.
function dodge() {
  toastBox.style.marginBottom = "";
  if (wide.matches || notice.parentNode !== document.body || !toastBox.matches(":popover-open")) return;
  const box = toastBox.getBoundingClientRect();
  const gap = 8;
  let top = box.top;
  const taken = [...root.querySelectorAll(".btn, .quick-open, .quick, .quick-add")].map((node) => node.getBoundingClientRect())
    .filter((rect) => rect.height && rect.left < box.right && rect.right > box.left).sort((a, b) => b.bottom - a.bottom);
  for (const rect of taken) {
    if (rect.top < top + box.height + gap && rect.bottom + gap > top) top = rect.top - gap - box.height;
  }
  if (top > 0) toastBox.style.marginBottom = `${box.top - top}px`;
}

// Fokus: Neuzeichnen und Schließen nehmen das Element weg, auf dem er steht. Wer mit der Tastatur arbeitet, macht
// danach am selben Eintrag weiter oder beim nächsten Nachbarn. trail merkt sich je Bereich das zuletzt benutzte
// Element und was vor dem Neuzeichnen darum herum stand.
const trail = new Map();
let lastArea = null;
let byKeyboard = true;
const FOCUSABLE = "a[href], button, input, select, textarea, summary";
const areaOf = (node) => (toastBox.contains(node) ? null : node.closest("dialog, #aside, #main, #nav"));
const topDialog = () => [...document.querySelectorAll("dialog[open]")].at(-1);
const usable = (node) => node.isConnected && node.getClientRects().length > 0;

function itemOf(node) {
  const item = node.closest("[data-id]");
  return item && [item.tagName, ["card", "issue", "col"].find((name) => item.classList.contains(name)), item.dataset.id].join();
}

const kindOf = (node) => [node.tagName, node.type, ...[...node.classList].filter((name) => !["todo", "doing", "done", "current"].includes(name))].join();
const nameOf = (node) => node.getAttribute("aria-label") || node.getAttribute("href") || (node.querySelector("b") || node).textContent;

// Dasselbe Element nach dem Neuzeichnen: über die id, sonst an gleicher Stelle im selben Eintrag, sonst über den Namen
function twin(node, area) {
  if (usable(node)) return node;
  const same = node.id && document.getElementById(node.id);
  if (same && area.contains(same)) return same;
  const item = itemOf(node);
  const kind = kindOf(node);
  return [...area.querySelectorAll(FOCUSABLE)].find((other) => kindOf(other) === kind && itemOf(other) === item
    && (item || nameOf(other) === nameOf(node)) && usable(other));
}

// Zuerst im selben Eintrag, dann dahinter, dann davor. Beim Nachbarn nie auf einem Knopf, der gleich etwas ändert:
// Ein zweites Enter soll nicht auch noch ihn löschen oder verschieben.
function neighbour({ node, around }, area) {
  const at = around.indexOf(node);
  const item = itemOf(node);
  const before = around.slice(0, Math.max(at, 0)).reverse();
  const order = [...before, ...around.slice(at + 1)].filter((other) => item && itemOf(other) === item);
  const calm = [...around.slice(at + 1), ...before].filter((other) => !other.matches(".mini, .check, .danger"));
  for (const other of [...order, ...calm]) {
    const found = twin(other, area);
    if (found) return found;
  }
  return null;
}

function rememberFocus() {
  trail.forEach((mark, area) => {
    const node = area.isConnected && twin(mark.node, area);
    if (node) trail.set(area, { node, around: [...area.querySelectorAll(FOCUSABLE)] });
    else if (!area.isConnected) trail.delete(area);
  });
}

function recoverFocus(area) {
  if (!byKeyboard || document.activeElement !== document.body) return;
  const dialog = topDialog();
  for (const place of dialog ? [dialog] : [area, document.getElementById("main")]) {
    const mark = place?.isConnected && trail.get(place);
    const node = mark && (twin(mark.node, place) || neighbour(mark, place));
    if (node) {
      node.focus();
      return;
    }
  }
}

document.addEventListener("focusin", (event) => {
  const area = areaOf(event.target);
  if (!area) return;
  lastArea = area;
  trail.set(area, { node: event.target, around: [] });
});
document.addEventListener("pointerdown", () => { byKeyboard = false; }, true);
document.addEventListener("keydown", (event) => {
  byKeyboard = true;
  // Der Fokus bleibt auf dem Knopf, eine gehaltene Taste würde ihn also immer wieder auslösen
  if (event.repeat && event.key === "Enter" && event.target.closest?.("button, a, summary")) event.preventDefault();
}, true);

async function api(method, path, data) {
  const started = session;
  let response;
  try {
    response = await fetch(`/api/${path}`, {
      method,
      headers: method === "GET" ? {} : { "Content-Type": "application/json", "X-Etappe": "1" },
      body: data === undefined ? undefined : JSON.stringify(data),
    });
  } catch {
    throw new Error("Der Server ist nicht erreichbar.");
  }
  const result = await response.json().catch(() => ({}));
  if (response.status === 401 && path !== "login" && started === session) expire();
  // Ein Reverse Proxy mit eigener Grenze antwortet ohne error
  const problem = result.error || (response.status === 413 ? "Die Datei ist zu groß für den Server oder den Proxy davor." : "Das hat nicht geklappt.");
  if (!response.ok) throw Object.assign(new Error(problem), { status: response.status });
  return result;
}

function expire() {
  parked.push(...[...document.querySelectorAll("dialog")].filter((dialog) => dialog.touched()));
  reopen = detail?.id ?? [...refreshSheets.keys()][0] ?? reopen;
  showLogin();
}

// Nach der Anmeldung desselben Benutzers. Bei einem anderen hat adopt() vorher alles verworfen.
function resume() {
  const id = reopen;
  reopen = null;
  if (id !== null && storyOf(id)) openStory(id);
  for (const dialog of parked.splice(0)) {
    dialog.removeAttribute("open");
    dialog.question = null;
    document.body.append(dialog);
    dialog.showModal();
    hostToast();
  }
  tieHistory();
  drafts.forEach((draft) => saveDraft(draft));
}

function forget() {
  hideToast();
  drafts = new Map();
  parked = [];
  reopen = detail = page = addingTo = lastEpic = owner = null;
  refreshSheets.clear();
  openGroups.clear();
  openWhileFiltering.clear();
  Object.assign(filters, NO_FILTER);
  document.querySelectorAll("dialog").forEach((dialog) => dialog.remove());
  tieHistory();
}

function adopt(result) {
  if (result.user !== owner) forget();
  owner = result.user;
  state = result;
}

// Schreibzugriffe laufen nacheinander. Lesen wartet auf die laufenden, hält spätere aber nicht auf.
// Die Nummer verwirft eine Antwort, die später eintrifft als die einer neueren Anfrage.
function exchange(method, path, data) {
  const started = session;
  const check = () => { if (started !== session) throw new Error("Bitte anmelden."); };
  let number;
  const request = queue.then(() => {
    check();
    number = ++requests;
    return api(method, path, data);
  }).then((result) => {
    check();
    // Antwortet ein vorgeschaltetes Portal, fehlt der Benutzer
    if (!result.user) throw new Error("Der Server ist nicht erreichbar.");
    if (number > adopted) {
      adopted = number;
      adopt(result);
    }
    return result;
  });
  if (method !== "GET") queue = request.catch(() => {});
  return request;
}

// settle läuft vor dem Neuzeichnen und bekommt den Fehler, falls es einen gab
async function send(method, path, data, settle) {
  let result = null;
  let failure = null;
  try {
    result = await exchange(method, path, data);
  } catch (error) {
    failure = error;
  }
  settle?.(failure);
  if (failure) toast(failure.message);
  render();
  return result;
}

const FIELD_NAMES = { title: "Titel", notes: "Beschreibung" };
const draftsOf = (storyId) => [...drafts.values()].filter((draft) => draft.story === storyId);
const savedItem = (draft) => state[draft.table].find((item) => item.id === draft.id);
const isOpen = (storyId) => detail?.id === storyId || page?.id === storyId || refreshSheets.has(storyId);

// base ist der gespeicherte Text, auf dem die Eingabe aufbaut
function keepDraft(table, id, field, story, value) {
  const key = `${table}/${id}/${field}`;
  const draft = drafts.get(key) || { key, table, id, field, story, busy: 0, sent: null, problem: "" };
  if (!drafts.has(key)) draft.base = savedItem(draft)?.[field];
  drafts.set(key, Object.assign(draft, { value, refused: false }));
}

// Der gespeicherte Text ist weder der, auf dem die Eingabe aufbaut, noch der eigene
function contested(draft) {
  const saved = savedItem(draft)?.[draft.field];
  return !draft.busy && ![undefined, draft.base, draft.sent, draft.value.trim()].includes(saved);
}

const saveDrafts = (storyId) => { if (state) draftsOf(storyId).forEach((draft) => saveDraft(draft)); };

function saveDraft(draft, again = false) {
  const saved = draft.table && savedItem(draft);
  // Was der Server abgelehnt hat, geht erst nach einer Änderung oder auf Wunsch wieder raus
  if (!saved || (draft.refused && !again) || contested(draft)) return;
  const text = draft.value.trim();
  if (text === (draft.busy ? draft.sent : saved[draft.field]) || (!text && draft.field === "title")) {
    if (draft.busy) draft.value = draft.sent;
    else drafts.delete(draft.key);
    if (draft.problem || again) render();
    return;
  }
  draft.sent = text;
  draft.busy += 1;
  send("PATCH", `${draft.table}/${draft.id}`, { [draft.field]: draft.value }, (error) => {
    draft.busy -= 1;
    if (error) {
      draft.problem = error.message;
      draft.refused = error.status >= 400 && error.status < 500 && error.status !== 401 && draft.value.trim() === text;
      // Danach steht fest, ob der Eintrag wirklich gelöscht ist
      if (error.status === 404) load().catch(() => {});
      return;
    }
    draft.problem = "";
    draft.base = text;
    if (!draft.busy && draft.value.trim() === text) drafts.delete(draft.key);
  });
}

// Holt zuerst den aktuellen Stand, damit eine Änderung aus einem anderen Tab auffällt
async function retry(list) {
  hideToast();
  try {
    await load();
  } catch (error) {
    toast(error.message);
    return;
  }
  render();
  for (const draft of list) {
    // Ein zweiter Klick währenddessen legt nichts doppelt an
    if (draft.path && drafts.get(draft.key) !== draft) continue;
    if (draft.path) create(draft.key, { story: draft.story, epic: draft.epic }, draft.path, draft.data);
    else saveDraft(draft, true);
  }
}

function dropDrafts(unwanted) {
  drafts.forEach((draft) => { if (unwanted(draft)) drafts.delete(draft.key); });
}

// Schnelleingabe: Der Text übersteht Neuzeichnen und Ansichtswechsel
function quickInput(key, place, props) {
  return h("input", {
    ...props, maxlength: "300", autocomplete: "off", value: drafts.get(key)?.value,
    oninput: (event) => {
      if (event.target.value) drafts.set(key, { key, ...place, value: event.target.value });
      else drafts.delete(key);
    },
  });
}

// Nach einem Fehler steht der Text wieder im Feld. Ist dort schon der nächste, bleibt er als eigener Hinweis stehen.
async function create(key, place, path, data) {
  const own = drafts;
  own.delete(key);
  const result = await send("POST", path, data, (error) => {
    if (!error) return;
    const spot = own.has(key) ? Symbol(key) : key;
    own.set(spot, { key: spot, ...place, value: data.title, path, data, problem: error.message });
  });
  if (result && path === "stories") tellIfFiltered(result.id);
  return result;
}

function draftNote(draft, gone) {
  const what = draft.table === "stories" ? FIELD_NAMES[draft.field] : draft.table ? "Unteraufgabe" : `„${draft.value}“`;
  const button = (label, onclick) => h("button", { class: "btn", type: "button", onclick }, label);
  const drop = () => { drafts.delete(draft.key); render(); };
  const note = (message, text, ...buttons) => h("div", { class: "note unsaved" },
    h("p", null, h("b", null, `${what} nicht gespeichert.`), ` ${message}`), text && h("p", { class: "text" }, text), h("div", { class: "row" }, buttons));
  if (gone) return note("Der Eintrag wurde inzwischen gelöscht. Dein Text:", draft.value, button("Text verwerfen", drop));
  if (draft.busy) return note("Neuer Versuch läuft …");
  if (draft.table && contested(draft)) {
    const theirs = savedItem(draft)[draft.field];
    return note(theirs ? "Inzwischen wurde anderswo etwas geändert. Dort steht jetzt:" : "Inzwischen wurde der Text anderswo geleert.", theirs,
      button("Meinen Text speichern", () => { draft.base = theirs; saveDraft(draft, true); }), button("Anderen übernehmen", drop));
  }
  return note(draft.problem, null, button("Erneut versuchen", () => retry([draft])), !draft.table && button("Verwerfen", drop));
}

// Hinweise für alles, was gerade in keinem sichtbaren Feld steht
function unsavedNotes() {
  const list = [...drafts.values()];
  const closed = new Set(list.filter((draft) => draft.story && !draft.busy && storyOf(draft.story) && !isOpen(draft.story)).map((draft) => draft.story));
  return [
    ...[...closed].map((id) => h("div", { class: "note unsaved" },
      h("p", null, h("b", null, `${storyKey(storyOf(id))} enthält ungespeicherten Text.`), ` ${storyOf(id).title}`),
      h("div", { class: "row" }, h("button", { class: "btn", type: "button", onclick: () => openStory(id) }, "Öffnen"),
        draftsOf(id).some((draft) => draft.problem) && h("button", {
          class: "btn", type: "button", onclick: () => retry(draftsOf(id).filter((draft) => draft.problem)),
        }, "Erneut versuchen")))),
    ...list.filter((draft) => (draft.story && !storyOf(draft.story)) || (draft.epic && !epicOf(draft.epic))).map((draft) => draftNote(draft, true)),
    ...list.filter((draft) => typeof draft.key === "symbol" && !draft.story && (!draft.epic || epicOf(draft.epic))).map((draft) => draftNote(draft)),
  ];
}

const epicOf = (id) => state.epics.find((epic) => epic.id === id);
const storiesOf = (id) => state.stories.filter((story) => story.epic_id === id);
const subsOf = (id) => state.subtasks.filter((sub) => sub.story_id === id);
const activeSprint = () => state.sprints.find((sprint) => sprint.state === "active");
const plannedSprints = () => state.sprints.filter((sprint) => sprint.state === "planned")
  .sort((a, b) => a.start_date.localeCompare(b.start_date) || a.id - b.id);
// Alle Sprints, die Stories annehmen: der laufende, dann die geplanten, der nächste zuerst
const openSprints = () => [activeSprint(), ...plannedSprints()].filter(Boolean);
const sprintStories = (sprint) => state.stories.filter((story) => story.sprint_id === sprint.id)
  .sort((a, b) => a.board_position - b.board_position || a.id - b.id);
const columnOf = (story) => state.columns.find((column) => column.id === story.column_id);
const storyOf = (id) => state.stories.find((story) => story.id === id);
const storyKey = (story) => `ET-${story.id}`;
const inActiveSprint = (story) => Boolean(activeSprint() && story.sprint_id === activeSprint().id);
const sprintOf = (story) => openSprints().find((sprint) => sprint.id === story.sprint_id);
const isOverdue = (story) => story.status !== "done" && story.due_date !== null && daysUntil(story.due_date) < 0;
const pointSum = (stories) => stories.reduce((sum, story) => sum + (story.points || 0), 0);
const idsOf = (items) => items.map((item) => item.id);
const doneCount = (items) => items.filter((item) => item.status === "done").length;
const plural = (count, one, many) => `${count} ${count === 1 ? one : many}`;

function isoDate(offset = 0, from = new Date()) {
  const day = new Date(from.getFullYear(), from.getMonth(), from.getDate() + offset);
  return `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;
}

const parseDate = (value) => new Date(`${value}T00:00:00`);
const yearOf = (value) => value.slice(0, 4);
const dateText = (value, year) => parseDate(value).toLocaleDateString("de-DE", { day: "numeric", month: "short", ...(year && { year: "numeric" }) });
const shortDate = (value) => dateText(value, yearOf(value) !== yearOf(isoDate()));
// Beide Enden eines Zeitraums: das Jahr zweimal, wenn es dazwischen wechselt, sonst höchstens am Ende
const spanDates = ({ start_date: start, end_date: end }) => [dateText(start, yearOf(start) !== yearOf(end)),
  yearOf(start) === yearOf(end) ? shortDate(end) : dateText(end, true)];
// Zeitstempel des Servers sind UTC
const localDay = (stamp) => isoDate(0, new Date(`${stamp.replace(" ", "T")}Z`));
const daysBetween = (from, to) => Math.round((parseDate(to) - parseDate(from)) / 86400000);
const daysUntil = (value) => daysBetween(isoDate(), value);

function timing(sprint) {
  const start = daysUntil(sprint.start_date);
  const end = daysUntil(sprint.end_date);
  if (start > 0) return start === 1 ? "startet morgen" : `startet in ${start} Tagen`;
  if (end < 0) return `seit ${plural(-end, "Tag", "Tagen")} vorbei`;
  if (end === 0) return "endet heute";
  return `noch ${plural(end, "Tag", "Tage")}`;
}

function track(stories, color) {
  const rank = { done: 0, doing: 1, todo: 2 };
  const sorted = stories.map((story) => story.status).sort((a, b) => rank[a] - rank[b]);
  const label = sorted.length ? `${doneCount(stories)} von ${sorted.length} Stories fertig` : "Noch keine Stories";
  const node = h("div", { class: "track", role: "img", "aria-label": label, "data-color": color });
  if (!sorted.length || sorted.length > 14) {
    const fill = h("i");
    fill.style.width = `${sorted.length ? (doneCount(stories) / sorted.length) * 100 : 0}%`;
    node.append(h("div", { class: "bar" }, fill));
    return node;
  }
  // Jede Story bekommt einen gleich langen Abschnitt mit Punkt am Ende. So entspricht die gefüllte Länge dem Anteil.
  for (const status of sorted) {
    node.append(h("span", { class: `leg ${status === "done" ? "done" : ""}` }), h("span", { class: `stop ${status}` }));
  }
  return node;
}

function dueText(value) {
  const days = daysUntil(value);
  if (days === 0) return "heute";
  if (days === 1) return "morgen";
  return days < 0 ? `seit ${plural(-days, "Tag", "Tagen")}` : shortDate(value);
}

// Textgrundlage für Suche und Filter, einmal je Zustand gesammelt: Beide fragen bei jedem Tastendruck alle Stories ab
const texts = new WeakMap();
function textsOf(story) {
  if (!texts.has(state)) {
    const all = new Map(state.stories.map((item) => [item.id, { own: `${storyKey(item)} ${item.title} ${item.notes}`.toLowerCase(), subs: [] }]));
    for (const { story_id: id, title } of state.subtasks) all.get(id)?.subs.push({ title, text: title.toLowerCase() });
    texts.set(state, all);
  }
  return texts.get(state).get(story.id);
}

const inStory = (story, words) => textsOf(story).own.includes(words);
const inSubs = (story, words) => textsOf(story).subs.find((sub) => sub.text.includes(words));

function matches(story) {
  const words = filters.text.trim().toLowerCase();
  if (words && !inStory(story, words) && !inSubs(story, words)) return false;
  if (filters.epic && story.epic_id !== Number(filters.epic)) return false;
  if (filters.priority && story.priority !== Number(filters.priority)) return false;
  return !filters.overdue || isOverdue(story);
}

const filtering = () => Boolean(filters.text.trim() || filters.epic || filters.priority || filters.overdue);

function filterNote() {
  return h("div", { class: "note row" }, "Keine Story passt zum Filter.",
    h("button", { class: "btn", type: "button", onclick: resetFilters }, "Filter zurücksetzen"));
}

// Meldet eine neue Story, die in dieser Ansicht stünde, wenn der Filter sie nicht ausblenden würde
function tellIfFiltered(id) {
  const story = state && storyOf(id);
  if (!story || matches(story)) return false;
  const listed = { "#/sprint": inActiveSprint(story), "#/backlog": sprintOf(story) || story.status !== "done" }[location.hash];
  if (listed) toast(`${storyKey(story)} angelegt, aber vom Filter ausgeblendet`, resetFilters, "Filter zurücksetzen");
  return Boolean(listed);
}

// Wo eine Story gerade liegt, mit den Nachbarn in Sprint, Spalte und Epic
function placeOf(story) {
  const sprint = sprintOf(story);
  const stories = sprint ? sprintStories(sprint) : [];
  return {
    id: story.id, column_id: story.column_id, sprint_id: sprint?.id ?? null, done_at: story.done_at, sprint: idsOf(stories),
    column: idsOf(stories.filter((other) => other.column_id === story.column_id)), epic: idsOf(storiesOf(story.epic_id)),
  };
}

// Bietet an, einen Wechsel von Spalte oder Sprint zurückzunehmen. sorted: Dabei hat sich auch der Platz im Epic geändert.
function offerUndo(before, changes, sorted) {
  const undo = {};
  if ("column_id" in changes && changes.column_id !== before.column_id) undo.column_id = before.column_id;
  if ("sprint_id" in changes && changes.sprint_id !== before.sprint_id) undo.sprint_id = before.sprint_id;
  if (!Object.keys(undo).length) return;
  const story = storyOf(before.id);
  if (!story) return;
  const sprint = sprintOf(story);
  const place = !("sprint_id" in undo) ? `in „${columnOf(story).name}“`
    : !sprint ? "im Backlog" : sprint.state === "active" ? "im Sprint" : `in „${sprint.name}“`;
  toast(`${storyKey(story)} ist jetzt ${place}`, () => takeBack(before, undo, sorted));
}

// Eine einzige Anfrage, damit nie nur ein Teil zurückgenommen ist. Die Reihenfolge baut auf dem aktuellen
// Stand auf, was sich inzwischen sonst geändert hat, bleibt also.
async function takeBack(before, undo, sorted) {
  await queue;
  if (!state) return;
  const story = storyOf(before.id);
  const sprint = openSprints().find((item) => item.id === before.sprint_id);
  const data = { kind: "board", ids: sprint ? sprintOrder(sprint, before) : [], moved: before.id, ...undo };
  if (sorted && story) Object.assign(data, { kind: "stories", board: data.ids, ids: putBack(idsOf(storiesOf(story.epic_id)), before.epic, before.id) });
  if ("column_id" in undo && before.done_at && story?.status !== "done") data.done_at = before.done_at;
  let failure = null;
  await send("POST", "order", data, (error) => { failure = error; });
  // Kam die Anfrage gar nicht durch, bleibt das Angebot stehen
  if (failure && state && !(failure.status < 500)) toast(failure.message, () => takeBack(before, undo, sorted));
}

const putBack = (all, old, id) => mergeOrder(all, old.filter((other) => other === id || all.includes(other)), id);

// Im laufenden Sprint zählt der Platz in der Spalte. Der in der gesamten Sprint-Liste gilt nur, wenn er dazu passt.
function sprintOrder(sprint, before) {
  const all = idsOf(sprintStories(sprint));
  if (sprint.state === "planned") return putBack(all, before.sprint, before.id);
  const column = before.column.filter((id) => id === before.id || (all.includes(id) && storyOf(id).column_id === before.column_id));
  const order = putBack(all, before.sprint, before.id);
  return order.filter((id) => column.includes(id)).join() === column.join() ? order : putBack(all, column, before.id);
}

async function moveStory(story, changes) {
  const before = placeOf(story);
  const result = await send("PATCH", `stories/${story.id}`, changes);
  if (result) offerUndo(before, changes);
  return result;
}

function selectBox(options, selected, props) {
  const select = h("select", props, options.map(([value, label]) => h("option", { value }, label)));
  select.value = String(selected);
  return select;
}

// Beim Tippen meldet das Feld lauter Zwischenstände, etwa das Jahr 0002. Getipptes gilt deshalb erst mit Enter oder
// beim Verlassen. Eine Auswahl im Kalender und das Leeren gelten sofort.
function dateInput(value, take, props) {
  let typing = false;
  const input = h("input", { ...props, type: "date", min: "2000-01-01", max: "2100-12-31", value });
  const settle = () => {
    typing = input.unsettled = false;
    // Zweistellig getippt heißt 20xx
    if (/^00\d\d-/.test(input.value)) input.value = `20${input.value.slice(2)}`;
    take?.();
  };
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && input.unsettled) settle();
    typing = !(event.altKey || ["Enter", " ", "F4"].includes(event.key)); // die übrigen öffnen den Kalender
  });
  input.addEventListener("pointerdown", () => { typing = false; });
  input.addEventListener("change", () => {
    if (typing) input.unsettled = true;
    else settle();
  });
  // Das letzte geleerte Teilfeld löst kein change mehr aus
  input.addEventListener("keyup", () => { if (input.unsettled && !input.value && !input.validity.badInput) settle(); });
  input.addEventListener("blur", () => { if (input.unsettled || input.validity.badInput) settle(); });
  return input;
}

// Fehler am Feld: Die Eingabe bleibt stehen, bis sie stimmt, und ist solange als falsch markiert
const faultNote = (id) => h("p", { class: "error small", id, role: "alert", hidden: true });

function setFault(input, note, text) {
  note.textContent = text;
  note.hidden = !text;
  for (const [name, value] of [["aria-invalid", "true"], ["aria-describedby", note.id]]) {
    if (text) input.setAttribute(name, value);
    else input.removeAttribute(name);
  }
}

// sprint_id aus einem Auswahlfeld, leer heißt kein Sprint
const sprintValue = (select) => (select.value ? Number(select.value) : null);

// Ein abgeschlossener Sprint steht nur bei Stories zur Wahl, die schon darin liegen
function sprintOptions(story) {
  const closed = story && state.sprints.find((sprint) => sprint.id === story.sprint_id && sprint.state === "closed");
  return [["", "Kein Sprint"], ...openSprints().map((sprint) => [sprint.id, sprint.state === "active" ? `${sprint.name} (läuft)` : sprint.name]),
    ...(closed ? [[closed.id, `${closed.name} (abgeschlossen)`]] : [])];
}

function statusSelect(story, place) {
  return selectBox(state.columns.map((column) => [column.id, column.name]), story.column_id, {
    class: `lozenge ${story.status}`, id: `${place}-status-${story.id}`, "aria-label": `Status von ${story.title}`,
    onchange: (event) => moveStory(storyOf(story.id), { column_id: Number(event.target.value) }),
  });
}

function priorityIcon(story) {
  const name = PRIORITIES.find(([value]) => value === story.priority)[1];
  return h("span", { class: `prio p${story.priority}`, title: `Priorität: ${name}`, role: "img", "aria-label": `Priorität ${name}` },
    icon(`prio${story.priority}`));
}

function storyFacts(story) {
  const subs = subsOf(story.id);
  return [
    subs.length > 0 && h("span", { class: "fact num", title: "Unteraufgaben" }, icon("subs"), `${subs.filter((sub) => sub.done).length}/${subs.length}`),
    story.due_date && h("span", { class: `fact num ${isOverdue(story) ? "late" : ""}`, title: `Fällig am ${shortDate(story.due_date)}` },
      icon("calendar"), story.status === "done" ? shortDate(story.due_date) : dueText(story.due_date)),
    story.points !== null && h("span", { class: "points num", title: "Story Points" }, String(story.points)),
    priorityIcon(story),
  ];
}

function subCheck(sub) {
  return h("button", {
    class: `check ${sub.done ? "done" : ""}`, type: "button", role: "checkbox",
    "aria-checked": String(Boolean(sub.done)), "aria-label": sub.title,
    onclick: () => send("PATCH", `subtasks/${sub.id}`, { done: !sub.done }),
  }, h("i", null, sub.done ? icon("check") : null));
}

// Klick auf eine freie Stelle der Karte öffnet die Story, Bedienelemente darin behalten ihre Aufgabe
const openOnClick = (id) => (event) => {
  if (!event.target.closest("button, select, a, input")) openStory(id);
};

function storyCard(story) {
  const epic = epicOf(story.epic_id);
  const following = state.columns[state.columns.findIndex((column) => column.id === story.column_id) + 1];
  return h("li", {
    class: `card ${story.status}`, "data-id": story.id, "data-epic": epic.id, "data-color": epic.color, onclick: openOnClick(story.id),
  },
  h("button", { class: "title", type: "button", onclick: () => openStory(story.id) }, story.title),
  h("span", { class: "epic-tag" }, epic.title),
  h("div", { class: "facts" },
    h("span", { class: "key num" }, icon("story"), storyKey(story)),
    storyFacts(story),
    following && h("button", {
      class: "mini", type: "button", title: `Nach „${following.name}“`, "aria-label": `${story.title} nach ${following.name}`,
      onclick: once(() => moveStory(story, { column_id: following.id })),
    }, icon("next"))));
}

function storyRow(story, options = {}) {
  const epic = epicOf(story.epic_id);
  const sprint = sprintOf(story);
  const target = openSprints()[0];
  const goal = target && (target.state === "active" ? "in den Sprint" : `in „${target.name}“`);
  const subs = options.subs ? subsOf(story.id) : [];
  return h("li", {
    class: `issue ${story.status}`, "data-id": story.id, "data-epic": epic.id, "data-color": epic.color, onclick: openOnClick(story.id),
  },
  h("div", { class: "line" },
    h("span", { class: "key num" }, icon("story"), storyKey(story)),
    h("button", { class: "title", type: "button", onclick: () => openStory(story.id) }, story.title),
    h("div", { class: "facts" },
      options.epic && h("span", { class: "epic-tag" }, epic.title),
      options.showSprint && sprint && h("span", { class: "badge" }, sprint.state === "active" ? "Im Sprint" : sprint.name),
      storyFacts(story),
      options.fixed ? h("span", { class: `badge ${story.status}`, title: "Status" }, columnOf(story).name) : statusSelect(story, "row"),
      !options.fixed && (sprint || (target && story.status !== "done")) && h("button", {
        class: "mini", type: "button", title: sprint ? "Aus dem Sprint nehmen" : goal.replace("i", "I"),
        "aria-label": sprint ? `${story.title} aus dem Sprint nehmen` : `${story.title} ${goal}`,
        onclick: once(() => moveStory(story, { sprint_id: sprint ? null : target.id })),
      }, icon(sprint ? "out" : "into")))),
  subs.length > 0 && subList(story.id, subs.map((sub) => h("li", { class: sub.done ? "done" : "", "data-id": sub.id },
    subs.length > 1 && subGrip(sub, `grip-${sub.id}`), subCheck(sub), h("span", null, sub.title)))));
}

// Ein Filter blendet Einträge aus. Damit die ausgeblendeten ihren Platz behalten, wird der gezogene
// Eintrag in die vollständige Liste neben seinen sichtbaren Nachbarn einsortiert.
function mergeOrder(all, visible, moved) {
  const ids = all.filter((id) => id !== moved);
  const at = visible.indexOf(moved);
  let index = ids.length;
  if (at > 0) index = ids.indexOf(visible[at - 1]) + 1;
  else if (at + 1 < visible.length) index = ids.indexOf(visible[at + 1]);
  ids.splice(index, 0, moved);
  return ids;
}

const zones = new WeakMap();
const refreshSheets = new Map();

// zone: kind für /api/order, ids der vollständigen Liste, set mit den Feldern, die das Ablegen hier setzt
function sortable(node, zone, options = {}) {
  zones.set(node, zone);
  Sortable.create(node, {
    animation: 140, delay: 220, delayOnTouchOnly: true, touchStartThreshold: 6,
    forceFallback: true, fallbackOnBody: true, fallbackTolerance: 5,
    filter: "select, input", preventOnFilter: false,
    scrollSensitivity: 120, scrollSpeed: 12, bubbleScroll: true, ...options,
    onStart: () => { dragging = true; },
    onEnd: async (event) => {
      dragging = false;
      if (event.from === event.to && event.oldIndex === event.newIndex) {
        if (pending) render();
        return;
      }
      const target = zones.get(event.to);
      const moved = Number(event.item.dataset.id);
      const visible = [...event.to.children].map((child) => Number(child.dataset.id)).filter(Boolean);
      const story = target.kind === "board" || target.kind === "stories" ? storyOf(moved) : null;
      const before = story && placeOf(story);
      const data = { kind: target.kind, ids: mergeOrder(target.ids, visible, moved), moved, ...target.set };
      if (await send("POST", "order", data) && before) offerUndo(before, target.set || {}, target.kind === "stories");
    },
  });
  return node;
}

// Das gezogene Element bleibt in der Liste (fallbackOnBody), sonst läge es in den Details hinter dem Dialog.
// pull: false, weil die Story-Listen sonst auch Unteraufgaben annehmen.
function subList(storyId, items = []) {
  return sortable(h("ul", { class: "subs" }, items), { kind: "subtasks", get ids() { return idsOf(subsOf(storyId)); } },
    { group: { name: "subs", pull: false }, handle: ".grip", delay: 0, fallbackOnBody: false });
}

let movingSub = false;

// Mit id behält der Griff in #main beim Neuzeichnen den Fokus
function subGrip(sub, id) {
  return h("button", {
    class: "mini grip", type: "button", id, title: "Ziehen oder mit den Pfeiltasten verschieben", "aria-label": `${sub.title} verschieben`,
    onkeydown: async (event) => {
      const step = { ArrowUp: -1, ArrowDown: 1 }[event.key];
      if (!step) return;
      event.preventDefault();
      const ids = idsOf(subsOf(sub.story_id));
      const from = ids.indexOf(sub.id);
      if (movingSub || !(from + step in ids)) return;
      ids.splice(from, 1);
      ids.splice(from + step, 0, sub.id);
      movingSub = true;
      await send("POST", "order", { kind: "subtasks", ids, moved: sub.id });
      movingSub = false;
    },
  }, icon("grip"));
}

// Listen mit data-epic nehmen nur Stories dieses Epics an, alle anderen jede Story
const storyGroup = {
  name: "stories",
  put: (to, from, item) => !to.el.dataset.epic || to.el.dataset.epic === item.dataset.epic,
};

function filterBar(shown, total) {
  const set = (name) => (event) => {
    filters[name] = event.target.value;
    render();
  };
  return h("div", { class: "filters", role: "search" },
    h("label", { class: "search-field" }, icon("search"),
      h("input", { id: "filter-text", type: "search", placeholder: "Filtern", "aria-label": "Stories filtern", value: filters.text, autocomplete: "off", oninput: set("text") })),
    selectBox([["", "Alle Epics"], ...state.epics.map((epic) => [epic.id, epic.title])], filters.epic, { id: "filter-epic", "aria-label": "Epic", onchange: set("epic") }),
    selectBox([["", "Jede Priorität"], ...PRIORITIES], filters.priority, { id: "filter-priority", "aria-label": "Priorität", onchange: set("priority") }),
    h("button", {
      class: "chip", type: "button", id: "filter-overdue", "aria-pressed": String(filters.overdue),
      onclick: () => { filters.overdue = !filters.overdue; render(); },
    }, "Überfällig"),
    filtering() && h("button", { class: "chip plain", type: "button", onclick: resetFilters }, "Zurücksetzen"),
    filtering() && h("span", { class: "muted num small" }, `${shown} von ${total}`));
}

function resetFilters() {
  Object.assign(filters, NO_FILTER);
  render();
  if (byKeyboard) document.getElementById("filter-text")?.focus();
}

function homeView() {
  const column = ([status, label]) => {
    const epics = state.epics.filter((epic) => epic.status === status);
    const list = h("ul", { class: "cards", "aria-label": label }, epics.map((epic) => {
      const stories = storiesOf(epic.id);
      const upcoming = stories.find((story) => story.status === "doing") || stories.find((story) => story.status === "todo");
      return h("li", {
        class: "card epic", "data-id": epic.id, "data-color": epic.color,
        onclick: () => { location.hash = `#/epic/${epic.id}`; },
      },
      h("a", { class: "title", href: `#/epic/${epic.id}`, draggable: "false" }, epic.title),
      track(stories, epic.color),
      h("div", { class: "facts" },
        h("span", { class: "next" }, upcoming && status !== "done" ? `Als Nächstes: ${upcoming.title}` : ""),
        h("span", { class: "num" }, stories.length ? `${doneCount(stories)} von ${stories.length}` : "leer")));
    }));
    return h("section", { class: "col" },
      h("div", { class: "sec" }, h("h2", null, label), h("span", { class: "count num" }, String(epics.length))),
      status === "focus" && epics.length > 2 && h("p", { class: "muted small hint" }, "Mehr als zwei auf einmal wird schnell zäh."),
      sortable(list, { kind: "epics", ids: idsOf(epics), set: { status } }, { group: "epics" }));
  };
  return [
    h("div", { class: "head" }, h("div", null, h("h1", null, "Übersicht")),
      h("button", { class: "btn", type: "button", onclick: () => epicSheet() }, icon("plus"), "Epic")),
    state.epics.length ? h("div", { class: "board epics" }, EPIC_STATUS.map(column)) : h("div", { class: "empty" },
      h("h2", null, "Noch nichts eingetragen"),
      h("p", { class: "muted" }, "Leg für jedes Projekt ein Epic an, auch für die, die gerade warten."),
      h("button", { class: "btn primary", type: "button", onclick: () => epicSheet() }, "Erstes Epic anlegen")),
  ];
}

async function moveEpic(epic, status) {
  const before = epic.status;
  if (!await send("PATCH", `epics/${epic.id}`, { status })) return;
  toast(`Epic liegt in der Übersicht jetzt unter „${Object.fromEntries(EPIC_STATUS)[status]}“.`,
    () => send("PATCH", `epics/${epic.id}`, { status: before }));
}

function epicStatusSelect(epic) {
  const category = { focus: "doing", done: "done" }[epic.status] || "todo";
  return selectBox(EPIC_STATUS, epic.status, {
    class: `lozenge ${category}`, id: "epic-status", "aria-label": "Status des Epics", title: "Status des Epics: Spalte in der Übersicht",
    onchange: (event) => moveEpic(epic, event.target.value),
  });
}

function epicView(id) {
  const epic = epicOf(id);
  if (!epic) {
    // Gerade in einem Dialog gelöscht: Erst muss dessen Eintrag im Verlauf weg, siehe popstate
    if (!guarded()) location.replace("#/");
    return [];
  }
  const stories = storiesOf(id);
  const shown = prefs.hideDone ? stories.filter((story) => story.status !== "done") : stories;
  const list = stories.length > 0 && !shown.length ? h("p", { class: "note" }, "Alle Stories sind fertig und ausgeblendet.")
    : sortable(h("ul", { class: "list" }, shown.map((story) => storyRow(story, { subs: true, showSprint: true }))),
      { kind: "stories", ids: idsOf(stories) });
  const input = quickInput(`quick-story/${id}`, { epic: id }, { placeholder: "Neue Story", "aria-label": "Neue Story", id: "quick-story" });
  return h("div", { "data-color": epic.color },
    h("div", { class: "head" },
      h("a", { class: "icon", href: "#/", "aria-label": "Zur Übersicht" }, icon("back")),
      h("div", null, h("h1", null, epic.title)),
      h("button", { class: "icon", type: "button", "aria-label": "Epic bearbeiten", onclick: () => epicSheet(epic) }, icon("edit"))),
    h("section", { class: "form" },
      track(stories, epic.color),
      h("div", { class: "epic-state" }, epicStatusSelect(epic), h("p", { class: stories.length ? "muted num" : "muted" }, stories.length
        ? `${doneCount(stories)} von ${stories.length} fertig, ${stories.length - doneCount(stories)} offen`
        : "Noch keine Stories. Für Projekte im Backlog reichen drei bis sieben grobe Schritte.")),
      epic.description && h("p", { class: "text" }, epic.description)),
    doneCount(stories) > 0 && h("div", { class: "toolbar" }, h("button", {
      class: "chip", type: "button", id: "hide-done", "aria-pressed": String(prefs.hideDone), onclick: () => setPref("hideDone", !prefs.hideDone),
    }, `Fertige ausblenden (${doneCount(stories)})`)),
    list,
    h("form", {
      class: "quick",
      onsubmit: async (event) => {
        event.preventDefault();
        const title = input.value.trim();
        if (!title) return;
        input.value = "";
        if (!await create(`quick-story/${id}`, { epic: id }, "stories", { epic_id: id, title })) refocus("quick-story");
      },
    }, input, h("button", { class: "btn primary", "aria-label": "Story hinzufügen" }, icon("plus"))));
}

// Hält page passend zur Adresse. Solange sie dieselbe Story nennt, bleibt der Knoten stehen wie in der Leiste.
function turnPage(id) {
  if ((page?.id ?? null) === id) return;
  const left = page;
  page = null;
  // Wie in leaveDetail: Zahl und Datum zählen erst mit dem Verlassen des Feldes
  if (left?.node.contains(document.activeElement)) document.activeElement.blur();
  left?.flush();
  if (!page && storyOf(id)) page = { id, ...storyDetail(id, () => {}) };
}

function storyView(id) {
  const story = storyOf(id);
  if (!story) {
    // Wie in epicView. Nach dem Löschen geht es beim Epic weiter.
    if (!guarded()) location.replace(page && epicOf(page.epic) ? `#/epic/${page.epic}` : "#/");
    return [];
  }
  const epic = epicOf(story.epic_id);
  page.epic = epic.id;
  return [
    h("div", { class: "head", "data-color": epic.color }, h("div", null,
      h("a", { class: "epic-tag", href: `#/epic/${epic.id}`, "aria-label": `Zum Epic ${epic.title}` }, epic.title),
      h("h1", { class: "key num" }, icon("story"), storyKey(story)))),
    page.node,
  ];
}

function boardColumn(column, stories, lane) {
  const all = stories.filter((story) => story.column_id === column.id);
  const shown = all.filter((story) => matches(story) && (!lane || story.epic_id === lane.id));
  const over = column.wip_limit !== null && all.length > column.wip_limit;
  return h("section", { class: `col ${over ? "over" : ""}`, "data-id": column.id },
    columnHead(column, all.length, over, lane),
    sortable(h("ul", { class: "cards", "aria-label": column.name, "data-epic": lane ? lane.id : null }, shown.map(storyCard)),
      { kind: "board", ids: idsOf(all), set: { column_id: column.id } }, { group: storyGroup }),
    !lane && quickAdd(column));
}

function columnHead(column, count, over, lane) {
  return h("div", { class: "sec" },
    h("h2", { class: lane ? "" : "grip", title: lane ? null : "Ziehen, um die Spalte zu verschieben" }, column.name),
    h("span", { class: "count num", title: column.wip_limit === null ? null : `Limit: ${column.wip_limit}` },
      column.wip_limit === null ? String(count) : `${count} / ${column.wip_limit}`),
    over && h("span", { class: "small late" }, "über Limit"),
    h("span", { class: "gap" }),
    h("button", { class: "mini", type: "button", "aria-label": `Spalte ${column.name} bearbeiten`, onclick: () => columnSheet(column) }, icon("dots")));
}

function quickAdd(column) {
  if (!state.epics.length) return null;
  if (addingTo !== column.id) {
    return h("button", {
      class: "quick-open", type: "button",
      onclick: () => {
        addingTo = column.id;
        render();
        document.getElementById("quick-column").focus();
      },
    }, icon("plus"), "Story");
  }
  const title = quickInput("quick-column", {}, { id: "quick-column", placeholder: "Was ist zu tun?", "aria-label": "Titel der neuen Story" });
  const epic = epicSelect(Number(filters.epic) || lastEpic);
  epic.setAttribute("aria-label", "Epic");
  epic.addEventListener("change", () => { lastEpic = Number(epic.value); });
  const close = () => {
    addingTo = null;
    render();
    if (byKeyboard) document.querySelector(`.col[data-id="${column.id}"] .quick-open`)?.focus();
  };
  return h("form", {
    class: "quick-add",
    onkeydown: (event) => {
      if (event.key !== "Escape") return;
      event.stopPropagation();
      close();
    },
    onsubmit: async (event) => {
      event.preventDefault();
      const text = title.value.trim();
      if (!text) return;
      lastEpic = Number(epic.value);
      title.value = "";
      if (!await create("quick-column", {}, "stories", { title: text, epic_id: lastEpic, column_id: column.id, in_sprint: true })) refocus("quick-column");
    },
  }, title, epic, h("div", { class: "row" }, h("button", { class: "btn primary" }, "Anlegen"), h("button", { class: "btn plain", type: "button", onclick: close }, "Fertig")));
}

// Nur wenn der Fokus beim Neuzeichnen verloren ging
function refocus(id) {
  if (document.activeElement === document.body) document.getElementById(id)?.focus();
}

function boardView(stories) {
  if (!prefs.lanes) {
    return sortable(h("div", { class: "board" }, state.columns.map((column) => boardColumn(column, stories))),
      { kind: "columns", ids: idsOf(state.columns) }, {
        handle: ".grip", draggable: ".col", filter: null,
        direction: () => (window.matchMedia("(min-width:900px)").matches ? "horizontal" : "vertical"),
      });
  }
  const lanes = state.epics.filter((epic) => stories.some((story) => story.epic_id === epic.id && matches(story)));
  const heads = state.columns.map((column) => {
    const count = stories.filter((story) => story.column_id === column.id).length;
    const over = column.wip_limit !== null && count > column.wip_limit;
    return h("div", { class: `col ${over ? "over" : ""}` }, columnHead(column, count, over, true));
  });
  const board = h("div", { class: "lanes" }, h("div", { class: "board heads" }, heads), lanes.map((epic) => {
    const own = stories.filter((story) => story.epic_id === epic.id);
    return h("section", { class: "lane", "data-color": epic.color },
      h("div", { class: "sec" }, h("a", { class: "epic-tag", href: `#/epic/${epic.id}` }, epic.title),
        h("span", { class: "muted num small" }, `${doneCount(own)} von ${own.length} fertig`)),
      h("div", { class: "board" }, state.columns.map((column) => boardColumn(column, stories, epic))));
  }));
  board.style.setProperty("--cols", state.columns.length);
  return board;
}

function sprintView() {
  const sprint = activeSprint();
  if (!sprint) {
    const [next] = plannedSprints();
    return [
      h("div", { class: "head" }, h("div", null, h("h1", null, "Sprint"))),
      h("div", { class: "empty" }, h("h2", null, "Gerade läuft kein Sprint"),
        next ? [h("p", null, "Als Nächstes geplant: ", h("b", null, next.name)),
          h("p", { class: "muted" }, `${spanDates(next).join(" bis ")}, ${plural(sprintStories(next).length, "Story", "Stories")}`),
          next.goal && h("p", { class: "goal" }, next.goal),
          h("div", { class: "row" }, startButton(next, "primary"), h("a", { class: "btn", href: "#/backlog" }, "Zum Backlog"))]
          : [h("p", { class: "muted" }, "Leg Zeitraum und Ziel fest. Danach ziehst du Stories aus dem Backlog hinein."),
            h("button", { class: "btn primary", type: "button", onclick: () => sprintSheet(null, true) }, "Sprint starten")]),
    ];
  }
  const stories = sprintStories(sprint);
  return [
    h("div", { class: "head" }, h("div", null, h("h1", null, sprint.name),
      h("p", { class: "muted" }, `${spanDates(sprint).join(" bis ")}, ${timing(sprint)}`),
      sprint.goal && h("p", { class: "goal" }, sprint.goal)),
    h("button", { class: "icon", type: "button", title: "Sprint bearbeiten", "aria-label": "Sprint bearbeiten", onclick: () => sprintSheet(sprint) }, icon("edit")),
    !stories.length && h("a", { class: "btn primary", href: "#/backlog" }, "Stories aussuchen"),
    h("button", { class: "btn", type: "button", onclick: () => closeSheet(sprint) }, "Sprint abschließen")),
    h("div", { class: "toolbar" }, filterBar(stories.filter(matches).length, stories.length),
      h("div", { class: "row" },
        h("button", { class: "chip", type: "button", id: "lanes", "aria-pressed": String(prefs.lanes), onclick: () => setPref("lanes", !prefs.lanes) }, "Nach Epic gruppieren"),
        h("button", { class: "chip", type: "button", onclick: () => columnSheet() }, icon("plus"), "Spalte"))),
    stories.length > 0 && !stories.some(matches) && filterNote(),
    boardView(stories),
  ];
}

// Nur abgeschlossene Sprints, und nur zum Ansehen. Das Ergebnis ist das beim Abschluss gespeicherte, die Liste der heutige Stand.
function closedSprintView(id) {
  const sprint = state.sprints.find((item) => item.id === id);
  if (sprint?.state !== "closed") {
    // Wie in epicView
    if (!guarded()) location.replace({ active: "#/sprint", planned: "#/backlog" }[sprint?.state] || "#/");
    return [];
  }
  const stories = sprintStories(sprint);
  const total = sprint.total_count;
  const gone = total - stories.length;
  return [
    h("div", { class: "head" },
      h("a", { class: "icon", href: "#/sprint", "aria-label": "Zur Sprint-Ansicht" }, icon("back")),
      h("div", null, h("h1", null, sprint.name),
        h("p", { class: "muted" }, `${spanDates(sprint).join(" bis ")}, abgeschlossen am ${shortDate(sprint.closed_at)}`),
        sprint.goal && h("p", { class: "goal" }, sprint.goal),
        h("p", { class: "result" }, total ? `${sprint.done_count} von ${plural(total, "Story", "Stories")} fertig` : "Beim Abschluss lagen keine Stories darin."))),
    gone > 0 && h("p", { class: "note" }, gone === 1
      ? "1 Story steht nicht mehr hier. Sie war beim Abschluss noch offen oder wurde später verschoben oder gelöscht."
      : `${gone} Stories stehen nicht mehr hier. Sie waren beim Abschluss noch offen oder wurden später verschoben oder gelöscht.`),
    stories.length > 0 && h("ul", { class: "list", "aria-label": "Stories" }, stories.map((story) => storyRow(story, { epic: true, fixed: true }))),
  ];
}

// Bleibt anklickbar, solange ein anderer Sprint läuft, und nennt dann den Grund: Ein gesperrter Knopf zeigt ihn weder
// auf dem Handy noch bei Bedienung mit der Tastatur.
function startButton(sprint, look = "") {
  const running = activeSprint();
  const reason = running && `Erst „${running.name}“ abschließen, dann lässt sich dieser Sprint starten.`;
  return h("button", {
    class: `btn ${look}`, type: "button", title: reason, "aria-label": `${sprint.name} starten`, "aria-disabled": reason ? "true" : null,
    onclick: () => (reason ? toast(reason) : sprintSheet(sprint, true)),
  }, "Starten");
}

function deleteSprintSheet(sprint) {
  const count = sprintStories(sprint).length;
  confirmSheet("Sprint löschen?", `„${sprint.name}“ wird gelöscht. ${count
    ? `${count === 1 ? "Die Story darin geht" : `Die ${count} Stories darin gehen`} zurück ins Backlog.` : "Er enthält keine Stories."}`,
  "Sprint löschen", () => send("DELETE", `sprints/${sprint.id}`));
}

function backlogView() {
  const open = state.stories.filter((story) => !sprintOf(story) && story.status !== "done");
  const sprints = openSprints();
  const planned = sprints.flatMap(sprintStories);
  const groups = ["focus", "backlog", "paused", "done"].flatMap((status) => state.epics.filter((epic) => epic.status === status));
  // Ein Filter klappt alles auf, sonst blieben Treffer verborgen. Danach gilt wieder, was vorher auf und zu war.
  if (!filtering()) openWhileFiltering.clear();
  const memory = filtering() ? openWhileFiltering : openGroups;
  const group = (key, props, isOpen, head, list) => {
    const start = memory.get(key) ?? (isOpen || filtering());
    return h("details", {
      class: "group", ...props, open: start,
      ontoggle: (event) => { if (event.currentTarget.open !== start || memory.has(key)) memory.set(key, event.currentTarget.open); },
    }, h("summary", null, head), list);
  };
  const sprintGroup = (sprint) => {
    const stories = sprintStories(sprint);
    const shown = stories.filter(matches);
    const dates = spanDates(sprint).join(" bis ");
    return group(`sprint-${sprint.id}`, { class: "group sprint" }, true,
      [h("b", null, sprint.name), h("span", { class: "muted small when" }, sprint.state === "active" ? `${dates}, ${timing(sprint)}` : dates),
        categoryCounts(shown),
        sprint.state === "planned" && h("span", { class: "tools" }, startButton(sprint),
          h("button", { class: "mini", type: "button", title: "Sprint bearbeiten", "aria-label": `${sprint.name} bearbeiten`, onclick: () => sprintSheet(sprint) }, icon("edit")),
          h("button", { class: "mini", type: "button", title: "Sprint löschen", "aria-label": `${sprint.name} löschen`, onclick: () => deleteSprintSheet(sprint) }, icon("trash")))],
      sortable(h("ul", { class: "list drop", "aria-label": sprint.name, "data-empty": stories.length ? "Hier passt nichts zum Filter" : "Stories hierher ziehen" },
        shown.map((story) => storyRow(story, { epic: true }))),
      { kind: "board", ids: idsOf(stories), set: { sprint_id: sprint.id } }, { group: storyGroup }));
  };
  return h("div", null,
    h("div", { class: "head" }, h("div", null, h("h1", null, "Backlog"),
      h("p", { class: "muted" }, `${plural(open.length, "offene Story", "offene Stories")} ohne Sprint`)),
    h("button", { class: "btn", type: "button", onclick: () => sprintSheet() }, icon("plus"), "Sprint anlegen")),
    h("div", { class: "toolbar" }, filterBar([...planned, ...open].filter(matches).length, planned.length + open.length)),
    planned.length + open.length > 0 && ![...planned, ...open].some(matches) && filterNote(),
    sprints.length ? sprints.map(sprintGroup) : h("p", { class: "note" }, "Es läuft kein Sprint, und es ist keiner geplant."),
    groups.map((epic) => {
      const items = open.filter((story) => story.epic_id === epic.id);
      const shown = items.filter(matches);
      // Ein fertiges Epic steht hier nur, solange es noch offene Arbeit hat
      const inSprint = planned.some((story) => story.epic_id === epic.id && (epic.status !== "done" || story.status !== "done"));
      if (!shown.length && (filtering() || !inSprint)) return null;
      return group(epic.id, { "data-color": epic.color }, epic.status !== "paused",
        [h("b", { class: "dot" }, epic.title),
          epic.status !== "backlog" && h("span", { class: "muted small" }, Object.fromEntries(EPIC_STATUS)[epic.status]),
          h("span", { class: "count num" }, filtering() ? `${shown.length} von ${items.length}` : String(items.length))],
        sortable(h("ul", { class: "list drop", "data-epic": epic.id, "data-empty": sprints.length > 1 ? "Alles eingeplant" : "Alles im Sprint" }, shown.map((story) => storyRow(story))),
          { kind: "stories", ids: idsOf(storiesOf(epic.id)), set: { sprint_id: null } }, { group: storyGroup }));
    }),
    !open.length && !planned.length && h("div", { class: "empty" }, h("h2", null, "Backlog ist leer"),
      h("p", { class: "muted" }, "Neue Stories legst du mit dem Plus an.")));
}

// Liest eine Exportdatei und ersetzt damit nach Rückfrage alles. Genau geprüft wird sie erst auf dem Server.
async function importFile(file) {
  if (file.size > 16 * 1024 * 1024) {
    toast("Die Datei ist zu groß. Höchstens 16 MB.");
    return;
  }
  let data;
  try {
    data = JSON.parse(await file.text());
  } catch {
    toast("Die Datei ist beschädigt oder kein JSON.");
    return;
  }
  if (!["epics", "stories", "sprints"].every((name) => Array.isArray(data?.[name])) || Number.isNaN(parseDate(data.exported).getTime())) {
    toast("Das ist keine Exportdatei von Etappe.");
    return;
  }
  // Was gerade noch gespeichert wird, gilt danach nicht als ungespeichert
  await queue;
  if (!state) return;
  const { epics, stories, sprints } = data;
  confirmSheet("Alles ersetzen?", `Die Datei vom ${dateText(data.exported, true)} enthält ${plural(epics.length, "Epic", "Epics")}, ${
    plural(stories.length, "Story", "Stories")} und ${plural(sprints.length, "Sprint", "Sprints")
  }. Sie ersetzt alle deine Epics, Stories, Unteraufgaben, Sprints und Spalten. Vorher legt der Server ein Backup an.${
    drafts.size ? " Dein ungespeicherter Text geht dabei verloren." : ""}`, "Alles ersetzen", async () => {
    const result = await send("POST", "import", data, (error) => {
      if (error) return;
      // Alles Gemerkte hängt an IDs, unter denen jetzt etwas anderes stehen kann
      forget();
      owner = state.user;
    });
    if (result) toast(`Daten importiert${result.renumbered ? `. ${plural(result.renumbered, "Story hat eine neue ET-Nummer", "Stories haben neue ET-Nummern")}` : ""}`);
    return result;
  }, "Abbrechen");
}

function settingsView() {
  const current = h("input", { type: "password", autocomplete: "current-password", required: true });
  const fresh = h("input", { type: "password", autocomplete: "new-password", required: true, minlength: "12", maxlength: "256" });
  const show = h("button", { class: "btn", type: "button", "aria-label": "Passwort anzeigen", "aria-pressed": "false", onclick: () => reveal(fresh.type === "password") }, "Anzeigen");
  const reveal = (visible) => {
    fresh.type = visible ? "text" : "password";
    show.setAttribute("aria-pressed", String(visible));
  };
  const file = h("input", {
    type: "file", accept: ".json,application/json", hidden: true, "aria-label": "Exportdatei",
    onchange: () => {
      const [chosen] = file.files;
      file.value = ""; // sonst löst dieselbe Datei beim nächsten Mal nichts aus
      if (chosen) importFile(chosen);
    },
  });
  return h("div", { class: "narrow" },
    h("div", { class: "head" }, h("div", null, h("h1", null, "Einstellungen"), h("p", { class: "muted" }, `Angemeldet als ${state.user}`))),
    h("section", { class: "form" }, h("h2", null, "Daten"),
      h("p", { class: "muted" }, "Alle Epics, Stories, Unteraufgaben, Sprints und Spalten als JSON-Datei. Ein Import ersetzt alles, was du hier hast."),
      h("div", { class: "row" }, h("a", { class: "btn linkbtn", href: "/api/export", download: true }, "Daten exportieren"),
        h("button", { class: "btn", type: "button", onclick: () => file.click() }, "Daten importieren"), file)),
    h("section", { class: "form" }, h("h2", null, "Board-Spalten"),
      h("ul", { class: "history" }, state.columns.map((column) => h("li", { "data-id": column.id },
        h("div", null, column.name, h("div", { class: "muted small" },
          `${Object.fromEntries(CATEGORIES)[column.category]}${column.wip_limit === null ? "" : `, Limit ${column.wip_limit}`}`)),
        h("button", { class: "mini", type: "button", "aria-label": `Spalte ${column.name} bearbeiten`, onclick: () => columnSheet(column) }, icon("edit"))))),
      h("div", null, h("button", { class: "btn", type: "button", onclick: () => columnSheet() }, icon("plus"), "Spalte"))),
    h("section", null, lockingForm(async () => {
      // Verdeckt absenden, sonst merkt sich der Browser das Passwort als gewöhnliche Texteingabe
      reveal(false);
      try {
        await api("POST", "password", { current: current.value, new: fresh.value });
        current.value = fresh.value = "";
        toast("Passwort geändert. Andere Geräte sind abgemeldet.");
      } catch (error) {
        toast(error.message);
      }
    }, h("h2", null, "Passwort ändern"),
    h("input", { type: "text", autocomplete: "username", value: state.user, hidden: true }),
    h("label", null, "Aktuelles Passwort", current),
    h("div", { class: "reveal" }, h("label", null, "Neues Passwort, mindestens 12 Zeichen", fresh), show),
    h("div", null, h("button", { class: "btn" }, "Passwort ändern")))),
    h("button", {
      class: "btn danger", type: "button",
      onclick: async () => {
        try {
          // Was beim Verlassen eines Feldes gerade gespeichert wird, soll noch ankommen
          await queue;
          await api("POST", "logout", {});
        } catch (error) {
          if (error.status !== 401) {
            toast(error.message);
            return;
          }
        }
        forget();
        showLogin();
      },
    }, "Abmelden"));
}

function segment(options, selected, onpick) {
  const node = h("div", { class: "seg", role: "group" });
  options.forEach(([value, label]) => node.append(h("button", {
    type: "button", "aria-pressed": String(value === selected),
    onclick: (event) => {
      node.querySelectorAll("button").forEach((button) => button.setAttribute("aria-pressed", String(button === event.currentTarget)));
      onpick(value);
    },
  }, label)));
  return node;
}

// Browser-Zurück schließt zuerst den offenen Dialog. Solange einer offen ist, liegt dafür ein eigener Eintrag im
// Verlauf, egal wie viele übereinander stehen. moving: Der laufende Wechsel im Verlauf kommt von uns.
let moving = false;
let guardedHash = "";
let visitNext = null;
const guarded = () => Boolean(history.state?.dialog);

// Gleicht den Verlauf an: ein Eintrag, wenn ein Dialog offen ist, sonst keiner. So verschluckt kein toter Eintrag ein Zurück.
function tieHistory() {
  if (moving) return;
  if (topDialog() && !guarded()) {
    guardedHash = location.hash;
    history.pushState({ dialog: true }, "");
  } else if (!topDialog() && guarded()) {
    moving = true;
    history.back();
  }
}

// Wechselt die Ansicht. Aus einem Dialog heraus ersetzt sie dessen Eintrag.
function visit(hash) {
  if (moving) visitNext = hash;
  else if (guarded()) location.replace(hash);
  else location.hash = hash;
}

window.addEventListener("popstate", () => {
  if (!moving && topDialog() && !guarded()) {
    moving = true;
    dismiss(topDialog());
    // Noch einer offen, etwa die Rückfrage: wieder vor auf den Eintrag des Dialogs
    if (topDialog() && location.hash === guardedHash) {
      history.forward();
      return;
    }
  }
  moving = false;
  tieHistory();
  if (state && !document.querySelector("#main h1")) render();
  if (visitNext === null || moving) return;
  visit(visitNext);
  visitNext = null;
});

const inputsOf = (dialog) => JSON.stringify([...dialog.querySelectorAll("input, select, textarea, [aria-pressed]")]
  .map((node) => (node.type === "checkbox" ? node.checked : node.getAttribute("aria-pressed") ?? node.value)));

// ask: false für Dialoge, deren Eingaben das Schließen überstehen oder nichts wert sind
function sheet(title, content, { onclose, ask = true } = {}) {
  const dialog = h("dialog", { "aria-label": title },
    h("div", { class: "top" }, h("h2", null, title),
      h("button", { class: "icon", type: "button", "aria-label": "Schließen", onclick: () => dismiss(dialog) }, icon("close"))),
    content);
  const opener = document.activeElement;
  const area = lastArea;
  const beside = (event) => {
    const box = dialog.getBoundingClientRect();
    return event.target === dialog
      && (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom);
  };
  dialog.settled = () => { dialog.before = inputsOf(dialog); };
  dialog.touched = () => ask && inputsOf(dialog) !== dialog.before;
  dialog.settled();
  dialog.addEventListener("pointerdown", (event) => { dialog.pressed = beside(event); });
  dialog.addEventListener("click", (event) => { if (dialog.pressed && beside(event)) dismiss(dialog); });
  // Esc behandelt der Tastenhandler unten, hier geht es um die Zurück-Geste.
  // Beim zweiten Mal in Folge lässt Chrome sich nicht aufhalten, dann geht der Dialog gleich wieder auf.
  dialog.addEventListener("cancel", (event) => {
    if (event.target !== dialog || !dialog.touched()) return;
    event.preventDefault();
    if (event.defaultPrevented) dismiss(dialog);
    else dialog.forced = true;
  });
  dialog.addEventListener("close", () => {
    if (dialog.forced) {
      dialog.forced = false;
      dialog.question?.close();
      dialog.showModal();
      dismiss(dialog);
      return;
    }
    dialog.question?.close();
    hostToast();
    dialog.remove();
    if (onclose) onclose();
    tieHistory();
    if (opener !== document.body) recoverFocus(area);
  });
  document.body.append(dialog);
  dialog.showModal();
  hostToast();
  tieHistory();
  return dialog;
}

// Schließt einen Dialog auf Wunsch des Benutzers und fragt vorher, wenn dabei Eingaben verloren gingen.
// Nach dem Speichern dagegen direkt dialog.close().
function dismiss(dialog) {
  if (!dialog.touched()) dialog.close();
  else if (!dialog.question?.open) {
    dialog.question = confirmSheet("Eingaben verwerfen?", "Was du hier eingegeben hast, ist noch nicht gespeichert.", "Verwerfen",
      () => { dialog.question.close(); dialog.close(); }, "Weiter bearbeiten");
  }
}

// Bleibt offen, bis action etwas liefert. Nach einem Fehler geht es also gleich noch einmal.
function confirmSheet(title, message, label, action, stay) {
  const dialog = sheet(title, lockingForm(async () => { if (await action()) dialog.close(); }, h("p", null, message),
    stay && h("button", { class: "btn primary", type: "button", onclick: () => dialog.close() }, stay),
    h("button", { class: "btn danger" }, label)));
  return dialog;
}

function epicSheet(epic) {
  let color = epic ? epic.color : state.epics.length % 8;
  let status = "backlog";
  const title = h("input", { value: epic?.title || "", maxlength: "200", required: true, autocomplete: "off" });
  const description = h("textarea", { value: epic?.description || "", maxlength: "10000", placeholder: "Wann ist das Projekt fertig?" });
  const colors = h("div", { class: "colors", role: "group", "aria-label": "Farbe" }, COLOR_NAMES.map((name, index) => h("button", {
    type: "button", "data-color": index, "aria-label": name, "aria-pressed": String(index === color),
    onclick: (event) => {
      color = index;
      colors.querySelectorAll("button").forEach((button) => button.setAttribute("aria-pressed", String(button === event.currentTarget)));
    },
  })));
  const dialog = sheet(epic ? "Epic bearbeiten" : "Neues Epic", lockingForm(async () => {
    const data = { title: title.value, description: description.value, color };
    if (!epic) data.status = status;
    const result = await send(epic ? "PATCH" : "POST", epic ? `epics/${epic.id}` : "epics", data);
    if (!result) return;
    dialog.close();
    if (!epic) visit(`#/epic/${result.id}`);
  },
  h("label", null, "Titel", title),
  h("label", null, "Beschreibung", description),
  colors,
  !epic && segment(EPIC_STATUS.slice(0, 3), status, (value) => { status = value; }),
  h("button", { class: "btn primary" }, epic ? "Speichern" : "Epic anlegen"),
  epic && h("button", {
    class: "btn danger", type: "button",
    onclick: () => {
      dialog.close();
      confirmSheet("Epic löschen?", `„${epic.title}“ und ${plural(storiesOf(epic.id).length, "Story", "Stories")} werden endgültig gelöscht.`, "Epic löschen", () => {
        const stories = idsOf(storiesOf(epic.id));
        return send("DELETE", `epics/${epic.id}`, undefined, (error) => {
          if (!error) dropDrafts((draft) => draft.epic === epic.id || stories.includes(draft.story));
        });
      });
    },
  }, "Epic löschen")));
  if (!epic) title.focus();
}

function epicSelect(selected) {
  const select = h("select", null, EPIC_STATUS.map(([status, label]) => {
    const epics = state.epics.filter((epic) => epic.status === status);
    return epics.length && h("optgroup", { label }, epics.map((epic) => h("option", { value: epic.id }, epic.title)));
  }));
  if (selected && epicOf(selected)) select.value = String(selected);
  return select;
}

function captureSheet() {
  if (!state.epics.length) {
    epicSheet();
    return;
  }
  const route = location.hash.match(/^#\/epic\/(\d+)$/);
  const title = h("input", { maxlength: "300", required: true, autocomplete: "off" });
  const epic = epicSelect(route ? Number(route[1]) : Number(filters.epic) || lastEpic);
  const priority = selectBox(PRIORITIES, 3);
  const points = h("input", { type: "number", min: "0", max: "100", inputmode: "numeric" });
  const due = dateInput();
  const notes = h("textarea", { maxlength: "10000" });
  const sprint = selectBox(sprintOptions(), (location.hash === "#/sprint" && activeSprint()?.id) || "");
  const more = h("input", { type: "checkbox" });
  const dialog = sheet("Neue Story", lockingForm(async () => {
    lastEpic = Number(epic.value);
    const data = {
      title: title.value, epic_id: lastEpic, sprint_id: sprintValue(sprint), notes: notes.value,
      priority: Number(priority.value), points: points.value === "" ? null : Number(points.value), due_date: due.value || null,
    };
    const result = await send("POST", "stories", data);
    if (!result) return null;
    if (!tellIfFiltered(result.id)) toast(`ET-${result.id} angelegt`);
    if (!more.checked) {
      dialog.close();
      return null;
    }
    title.value = notes.value = points.value = due.value = "";
    dialog.settled();
    return title;
  },
  h("label", null, "Titel", title),
  h("label", null, "Epic", epic),
  h("div", { class: "three" }, h("label", null, "Priorität", priority), h("label", null, "Story Points", points), h("label", null, "Fällig am", due)),
  h("label", null, "Beschreibung", notes),
  openSprints().length > 0 && h("label", null, "Sprint", sprint),
  h("label", { class: "switch" }, "Danach gleich die nächste anlegen", more),
  h("button", { class: "btn primary" }, "Story anlegen")));
  title.focus();
}

// Breite Fenster zeigen die Story rechts neben dem Inhalt, schmale als Dialog
function openStory(id) {
  if (page?.id === id) return;
  if (!docked.matches) {
    const view = storyDetail(id, () => dialog.close());
    refreshSheets.set(id, view.refresh);
    const dialog = sheet(storyKey(storyOf(id)), view.node, {
      ask: false,
      onclose: () => {
        refreshSheets.delete(id);
        view.flush();
        render();
      },
    });
    return;
  }
  if (detail?.id === id) return;
  closeDetail();
  detail = { id, route: currentRoute(), ...storyDetail(id, closeDetail) };
  render();
  document.getElementById("aside").scrollTop = 0;
}

function closeDetail() {
  if (!detail) return;
  const { flush } = detail;
  detail = null;
  flush();
  render();
  recoverFocus(document.getElementById("main"));
}

// Eine Story in der Leiste gehört zu der Ansicht, in der sie geöffnet wurde. Läuft in render(), zeichnet also nicht selbst.
function leaveDetail(route) {
  if (!detail || detail.route === route) return;
  const { flush } = detail;
  const aside = document.getElementById("aside");
  detail = null;
  // Bei Browser-Zurück steht der Cursor noch im Feld. Erst das Verlassen prüft und speichert Zahl und Datum.
  if (aside.contains(document.activeElement)) document.activeElement.blur();
  flush();
  aside.scrollTop = 0;
}

// Hinter die letzte der früheren Vorgängerinnen, die es noch gibt. Scheitert es, bleibt der Text als Hinweis stehen.
async function restoreSub(storyId, title, sub, earlier) {
  await queue;
  if (!state) return;
  const left = idsOf(subsOf(storyId));
  const after = earlier.filter((id) => left.includes(id)).at(-1) ?? null;
  create(Symbol(title), { story: storyId }, "subtasks", {
    story_id: storyId, title, after, ...(sub.done ? { done: true, done_at: sub.done_at } : {}),
  });
}

// Wie replaceChildren, aber an der Stelle at bleibt node im Dokument und behält so Fokus und Cursor
function replaceAround(node, nodes, at) {
  [...node.parentNode.children].forEach((other) => { if (other !== node) other.remove(); });
  node.before(...nodes.slice(0, at));
  node.after(...nodes.slice(at + 1));
}

// Liefert die Ansicht, flush zum Speichern offener Eingaben und refresh zum Nachziehen von Änderungen
function storyDetail(id, close) {
  const story = storyOf(id);
  let deleted = false;
  let failed = null;
  const save = (data, input) => send("PATCH", `stories/${id}`, data, (error) => { if (error) failed = input; });
  const title = h("textarea", { class: "big", rows: "1", value: story.title, maxlength: "300", "aria-label": "Titel" });
  title.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    title.blur();
  });
  const notes = h("textarea", { value: story.notes, maxlength: "10000", placeholder: "Beschreibung hinzufügen" });
  const flush = () => { if (!deleted) saveDrafts(id); };
  // Ein leerer Titel wird nie gespeichert, der letzte gültige kommt zurück
  const flushTitle = (input, table, item) => {
    const empty = !input.value.trim();
    flush();
    if (!empty || !state) return;
    input.value = drafts.get(`${table}/${item}/title`)?.value ?? state[table].find((saved) => saved.id === item)?.title ?? "";
    if (input.value.trim()) toast("Der Titel darf nicht leer sein. Der alte steht wieder da.");
  };
  title.addEventListener("input", () => keepDraft("stories", id, "title", id, title.value));
  title.addEventListener("change", () => flushTitle(title, "stories", id));
  notes.addEventListener("input", () => keepDraft("stories", id, "notes", id, notes.value));
  notes.addEventListener("change", flush);
  const unsaved = h("div", { class: "form" });
  const drawUnsaved = () => {
    const focused = unsaved.contains(document.activeElement);
    unsaved.replaceChildren(...draftsOf(id)
      .filter((draft) => typeof draft.key === "symbol" || (draft.table && (draft.problem || !savedItem(draft) || contested(draft))))
      .map((draft) => draftNote(draft, draft.table && !savedItem(draft))));
    unsaved.hidden = !unsaved.children.length;
    if (focused) unsaved.querySelector("button")?.focus();
  };
  const status = h("div");
  const epic = epicSelect(story.epic_id);
  epic.addEventListener("change", () => save({ epic_id: Number(epic.value) }, epic));
  const priority = selectBox(PRIORITIES, story.priority, { onchange: () => save({ priority: Number(priority.value) }, priority) });
  const points = h("input", { type: "number", min: "0", max: "100", inputmode: "numeric", placeholder: "Keine" });
  const pointsFault = faultNote(`fault-points-${id}`);
  const checkPoints = () => setFault(points, pointsFault, points.validity.valid ? "" : "Nur ganze Zahlen von 0 bis 100.");
  points.addEventListener("change", () => {
    checkPoints();
    if (points.validity.valid) save({ points: points.value === "" ? null : Number(points.value) }, points);
  });
  // Ein einzelnes „e“ ergibt keinen Wert und deshalb auch kein change
  points.addEventListener("blur", () => { if (points.validity.badInput) checkPoints(); });
  const dueFault = faultNote(`fault-due-${id}`);
  const due = dateInput(story.due_date, () => {
    const { valid, badInput } = due.validity;
    setFault(due, dueFault, valid ? "" : badInput ? "Das Datum ist unvollständig." : "Nur Jahre von 2000 bis 2100.");
    if (valid && state && !deleted) save({ due_date: due.value || null }, due);
  });
  const sprint = h("select", { onchange: () => moveStory(storyOf(id), { sprint_id: sprintValue(sprint) }) });
  const sprintRow = h("label", { class: "field" }, h("span", null, "Sprint"), sprint);
  const dates = h("p", { class: "muted small" });
  const subs = subList(id);
  const subCount = h("span", { class: "muted num small" });
  const removeSub = async (sub) => {
    await queue; // Titel und Haken können noch unterwegs sein
    const items = state ? subsOf(id) : [];
    const at = items.findIndex((item) => item.id === sub.id);
    if (at < 0) return null;
    const title = drafts.get(`subtasks/${sub.id}/title`)?.value.trim() || items[at].title;
    const result = await send("DELETE", `subtasks/${sub.id}`, undefined, (error) => {
      if (!error) dropDrafts((draft) => draft.table === "subtasks" && draft.id === sub.id);
    });
    if (result) toast(`„${title}“ gelöscht`, () => restoreSub(id, title, items[at], idsOf(items.slice(0, at))));
    return result;
  };
  const drawSubs = () => {
    const items = subsOf(id);
    subCount.textContent = items.length ? `${items.filter((sub) => sub.done).length} von ${items.length}` : "";
    const rows = items.map((sub) => h("li", { class: sub.done ? "done" : "", "data-id": sub.id },
      items.length > 1 && subGrip(sub),
      subCheck(sub),
      h("input", {
        value: drafts.get(`subtasks/${sub.id}/title`)?.value ?? sub.title, maxlength: "300", "aria-label": "Unteraufgabe",
        oninput: (event) => keepDraft("subtasks", sub.id, "title", id, event.target.value),
        onchange: (event) => flushTitle(event.target, "subtasks", sub.id),
      }),
      h("button", { class: "mini", type: "button", "aria-label": `${sub.title} löschen`, onclick: once(() => removeSub(sub)) }, icon("trash"))));
    // Das Feld unter dem Cursor bleibt stehen, nur drumherum entsteht alles neu
    const input = subs.contains(document.activeElement) && document.activeElement.tagName === "INPUT" ? document.activeElement : null;
    const row = input?.closest("li");
    const at = items.findIndex((sub) => String(sub.id) === row?.dataset.id);
    if (at < 0) {
      subs.replaceChildren(...rows);
      return;
    }
    const parts = [...rows[at].children];
    const twinAt = parts.findIndex((part) => part.tagName === "INPUT");
    if (input.value !== parts[twinAt].value) input.value = parts[twinAt].value;
    row.className = rows[at].className;
    replaceAround(input, parts, twinAt);
    replaceAround(row, rows, at);
  };
  const newKey = `stories/${id}/new`;
  const newSub = quickInput(newKey, { story: id }, { placeholder: "Neue Unteraufgabe", "aria-label": "Neue Unteraufgabe" });
  const refresh = () => {
    const now = state && storyOf(id);
    if (state) drawUnsaved();
    if (!now) return;
    // Was gerade getippt wird oder als falsch markiert ist, bleibt stehen. Was nicht ankam, springt zurück.
    const sync = (input, value) => {
      if ((input !== document.activeElement || input === failed) && !input.hasAttribute("aria-invalid")) input.value = value;
    };
    // Nur bei Abweichung zuweisen, sonst springt der Cursor. Textfelder kennen kein \r.
    const show = (input, value) => { if (input.value !== value.replace(/\r\n?/g, "\n")) input.value = value; };
    show(title, drafts.get(`stories/${id}/title`)?.value ?? now.title);
    show(notes, drafts.get(`stories/${id}/notes`)?.value ?? now.notes);
    show(newSub, drafts.get(newKey)?.value ?? "");
    sync(epic, String(now.epic_id));
    sync(priority, String(now.priority));
    sync(points, now.points === null ? "" : String(now.points));
    sync(due, now.due_date || "");
    failed = null;
    const focused = status.contains(document.activeElement);
    status.replaceChildren(statusSelect(now, "detail"));
    if (focused) status.firstChild.focus();
    const sprints = sprintOptions(now);
    // Nur bei Abweichung neu, sonst klappt eine offene Auswahl zu
    if (JSON.stringify(sprints) !== sprint.dataset.options) {
      sprint.dataset.options = JSON.stringify(sprints);
      sprint.replaceChildren(...sprints.map(([value, label]) => h("option", { value }, label)));
    }
    sprint.value = String(now.sprint_id ?? "");
    sprintRow.hidden = sprints.length === 1;
    dates.textContent = `Angelegt am ${shortDate(localDay(now.created_at))}${now.done_at ? `, fertig seit ${shortDate(now.done_at)}` : ""}`;
    drawSubs();
  };
  const field = (label, input) => h("label", { class: "field" }, h("span", null, label), input);
  const node = h("div", { class: "detail" }, h("div", { class: "part" }, title, status, unsaved,
    h("label", null, "Beschreibung", notes),
    h("div", null, h("div", { class: "sec" }, h("h2", null, "Unteraufgaben"), subCount), subs, h("form", {
      class: "quick",
      onsubmit: async (event) => {
        event.preventDefault();
        const text = newSub.value.trim();
        if (!text) return;
        newSub.value = "";
        await create(newKey, { story: id }, "subtasks", { story_id: id, title: text });
      },
    }, newSub, h("button", { class: "btn", "aria-label": "Unteraufgabe hinzufügen" }, icon("plus"))))),
  h("div", { class: "part" },
    h("div", { class: "fields" }, h("h2", null, "Details"),
      field("Epic", epic), field("Priorität", priority), field("Story Points", points), pointsFault, field("Fällig am", due), dueFault, sprintRow),
    dates,
    h("div", null, h("button", {
      class: "btn danger", type: "button",
      onclick: () => confirmSheet("Story löschen?", `„${storyOf(id).title}“ wird mit allen Unteraufgaben endgültig gelöscht.`, "Story löschen", async () => {
        deleted = true;
        const result = await send("DELETE", `stories/${id}`, undefined, (error) => { if (!error) dropDrafts((draft) => draft.story === id); });
        if (result) close();
        else deleted = false;
        return result;
      }),
    }, "Story löschen"))));
  refresh();
  const leave = () => {
    const wrong = [["Story Points", pointsFault], ["Fälligkeit", dueFault]].filter(([, note]) => !note.hidden);
    if (wrong.length && !deleted) {
      toast(`${wrong.map(([name]) => name).join(" und ")} nicht gespeichert.${wrong.length > 1 ? "" : ` ${wrong[0][1].textContent}`}`);
    }
    flush();
  };
  return { node, flush: leave, refresh };
}

// Führt save aus und schließt den Dialog. Fragt vorher nach, wenn Stories der Spalte dabei ihr Fertig-Datum verlören,
// weil sie danach zu category zählen. Die letzte fertige Spalte lehnt der Server ab, dort geht nichts verloren.
function guardDoneDates(dialog, column, category, label, save) {
  const finish = async () => {
    if (!await save()) return;
    dialog.question?.close();
    dialog.close();
  };
  const lost = state.stories.filter((story) => story.column_id === column?.id && story.done_at);
  const allowed = state.columns.some((item) => item.category === "done" && item.id !== column?.id);
  if (category === "done" || !lost.length || !allowed) return finish();
  const one = lost.length === 1;
  const closed = lost.some((story) => state.sprints.some((sprint) => sprint.id === story.sprint_id && sprint.state === "closed"));
  const past = one ? " Sie stammt aus einem abgeschlossenen Sprint." : " Das betrifft auch Stories aus abgeschlossenen Sprints.";
  dialog.question = confirmSheet("Fertig-Datum löschen?", `${plural(lost.length, "Story verliert", "Stories verlieren")} ihr Fertig-Datum und ${
    one ? "zählt" : "zählen"} wieder als ${category === "todo" ? "offen" : "in Arbeit"}.${closed ? past : ""}`, label, finish, "Abbrechen");
}

function columnSheet(column) {
  let category = column?.category || "doing";
  const name = h("input", { value: column?.name || "", maxlength: "40", required: true, autocomplete: "off" });
  const limit = h("input", { type: "number", min: "1", max: "99", inputmode: "numeric", placeholder: "Kein Limit", value: column?.wip_limit ?? "" });
  const place = column && state.columns.findIndex((item) => item.id === column.id) + 1;
  const position = column && selectBox(state.columns.map((_, index) => [index + 1, `${index + 1}. von links`]), place);
  const save = async () => {
    const data = { name: name.value, category, wip_limit: limit.value === "" ? null : Number(limit.value) };
    if (!await send(column ? "PATCH" : "POST", column ? `columns/${column.id}` : "columns", data)) return;
    if (column && Number(position.value) !== place) {
      const ids = idsOf(state.columns).filter((id) => id !== column.id);
      ids.splice(Number(position.value) - 1, 0, column.id);
      if (!await send("POST", "order", { kind: "columns", ids })) return;
    }
    return true;
  };
  const dialog = sheet(column ? "Spalte bearbeiten" : "Neue Spalte", lockingForm(
    () => guardDoneDates(dialog, column, category, "Trotzdem speichern", save),
  h("label", null, "Name", name),
  h("div", { class: "form tight" }, segment(CATEGORIES, category, (value) => { category = value; }),
    h("p", { class: "muted small" }, "Bestimmt, ob Stories in dieser Spalte als offen, in Arbeit oder fertig zählen.")),
  h("div", { class: column ? "two" : "" }, h("label", null, "Limit für Stories", limit), column && h("label", null, "Position", position)),
  h("button", { class: "btn primary" }, column ? "Speichern" : "Spalte anlegen"),
  column && h("button", { class: "btn danger", type: "button", onclick: () => { dialog.close(); deleteColumnSheet(column); } }, "Spalte löschen")));
  if (!column) name.focus();
}

function deleteColumnSheet(column) {
  const count = state.stories.filter((story) => story.column_id === column.id).length;
  const others = state.columns.filter((item) => item.id !== column.id);
  const target = selectBox(others.map((item) => [item.id, item.name]), (others.find((item) => item.category === column.category) || others[0]).id);
  const dialog = sheet("Spalte löschen?", lockingForm(() => {
    const goal = others.find((item) => item.id === Number(target.value));
    return guardDoneDates(dialog, column, goal.category, "Spalte löschen", () => send("DELETE", `columns/${column.id}`, { move_to: goal.id }));
  },
  h("p", null, count ? `In „${column.name}“ ${count === 1 ? "liegt eine Story" : `liegen ${count} Stories`}, auch außerhalb des Sprints.` : `„${column.name}“ ist leer.`),
  count > 0 && h("label", null, "Stories verschieben nach", target),
  h("button", { class: "btn danger" }, "Spalte löschen")));
}

function searchSheet() {
  let hits = [];
  let current = 0;
  const input = h("input", { type: "search", placeholder: "Epic, Story oder ET-Nummer", "aria-label": "Suchen", autocomplete: "off" });
  const list = h("ul", { class: "hits" });
  const open = (hit) => {
    dialog.close();
    if (hit.epic) visit(`#/epic/${hit.epic.id}`);
    else openStory(hit.story.id);
  };
  const draw = () => list.replaceChildren(...hits.map((hit, index) => h("li", { "data-color": (hit.epic || epicOf(hit.story.epic_id)).color },
    h("button", { type: "button", class: index === current ? "current" : "", onclick: () => open(hit) },
      hit.epic ? [h("span", { class: "epic-tag" }, "Epic"), h("span", { class: "name" }, hit.epic.title)]
        : [h("span", { class: "key num" }, storyKey(hit.story)), h("span", { class: "name" }, hit.story.title,
          hit.sub && h("span", { class: "via muted small" }, `Unteraufgabe: ${hit.sub.title}`)), h("span", { class: "muted small" }, columnOf(hit.story).name)]))));
  const find = () => {
    const words = input.value.trim().toLowerCase();
    const exact = (story) => storyKey(story).toLowerCase() === words || String(story.id) === words;
    const openFirst = (a, b) => (a.status === "done") - (b.status === "done");
    const others = words ? state.stories.filter((story) => !exact(story)).sort(openFirst) : [];
    current = 0;
    hits = !words ? [] : [
      ...state.stories.filter(exact).map((story) => ({ story })),
      ...state.epics.filter((epic) => epic.title.toLowerCase().includes(words)).map((epic) => ({ epic })),
      ...others.filter((story) => inStory(story, words)).map((story) => ({ story })),
      // Danach, damit sie in der kurzen Liste keine direkten Treffer verdrängen
      ...others.filter((story) => !inStory(story, words)).map((story) => ({ story, sub: inSubs(story, words) })).filter((hit) => hit.sub),
    ].slice(0, 12);
    draw();
    if (words && !hits.length) list.append(h("li", { class: "muted" }, "Nichts gefunden"));
  };
  input.addEventListener("input", find);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && hits[current]) {
      event.preventDefault();
      open(hits[current]);
    } else if ((event.key === "ArrowDown" || event.key === "ArrowUp") && hits.length) {
      event.preventDefault();
      current = (current + (event.key === "ArrowDown" ? 1 : hits.length - 1)) % hits.length;
      draw();
    }
  });
  const dialog = sheet("Suchen", h("div", { class: "form" }, input, list), { ask: false });
  input.focus();
}

const SHORTCUTS = [["C", "Neue Story"], ["/", "Suchen, auch mit Strg K oder ⌘ K"], ["F", "Stories filtern"], ["1 bis 4", "Übersicht, Sprint, Backlog, Mehr"],
  ["I", "Infoleiste ein- und ausblenden"], ["Esc", "Story in der Seitenleiste schließen"], ["?", "Diese Hilfe"]];

function helpSheet() {
  sheet("Tastenkürzel", h("ul", { class: "shortcuts" }, SHORTCUTS.map(([key, label]) => h("li", null, h("kbd", null, key), label))));
}

function sprintInputs(values) {
  const name = h("input", { value: values.name, maxlength: "100", required: true, autocomplete: "off" });
  const goal = h("textarea", { value: values.goal, maxlength: "1000", placeholder: "Was soll am Ende fertig sein?" });
  // Solange der Sprint nicht läuft, zieht der Start das Ende mit und die Länge bleibt
  let length = daysBetween(values.start_date, values.end_date);
  const end = dateInput(values.end_date, () => {
    if (start.value && end.value >= start.value) length = daysBetween(start.value, end.value);
  }, { required: true });
  const start = dateInput(values.start_date, () => {
    if ((!values.id || values.state === "planned") && start.value && start.validity.valid) end.value = isoDate(length, parseDate(start.value));
  }, { required: true });
  return {
    nodes: [h("label", null, "Name", name), h("label", null, "Ziel", goal),
      h("div", { class: "two" }, h("label", null, "Start", start), h("label", null, "Ende", end))],
    read: () => ({ name: name.value, goal: goal.value, start_date: start.value, end_date: end.value }),
  };
}

// Schließt an den Sprint last an und wird genauso lang. Ist der schon vorbei, geht es heute los.
function newSprintValues(last = openSprints().sort((a, b) => b.end_date.localeCompare(a.end_date))[0]) {
  const start = last && daysUntil(last.end_date) >= 0 ? isoDate(1, parseDate(last.end_date)) : isoDate();
  let number = state.sprints.length + 1;
  while (state.sprints.some((sprint) => sprint.name === `Sprint ${number}`)) number += 1;
  const length = last ? daysBetween(last.start_date, last.end_date) : 13;
  return { name: `Sprint ${number}`, goal: "", start_date: start, end_date: isoDate(length, parseDate(start)) };
}

// Ohne sprint entsteht ein neuer. start: Er läuft danach, sonst bleibt es bei der Planung.
function sprintSheet(sprint, start = false) {
  const inputs = sprintInputs(sprint || newSprintValues());
  const label = start ? "Sprint starten" : sprint ? "Speichern" : "Sprint anlegen";
  const dialog = sheet(sprint && !start ? "Sprint bearbeiten" : label, lockingForm(async () => {
    const data = sprint ? inputs.read() : { ...inputs.read(), planned: !start };
    if (!await send(sprint && !start ? "PATCH" : "POST", !sprint ? "sprints" : `sprints/${sprint.id}${start ? "/start" : ""}`, data)) return;
    dialog.close();
    if (start) toast(`„${data.name.trim()}“ läuft`);
  }, inputs.nodes, h("button", { class: "btn primary" }, label)));
}

function closeSheet(sprint) {
  const stories = sprintStories(sprint);
  const open = stories.length - doneCount(stories);
  const planned = plannedSprints();
  const inputs = sprintInputs(newSprintValues(sprint));
  const next = h("fieldset", { class: "form plain", hidden: true, disabled: true }, inputs.nodes);
  const target = selectBox([...planned.map((item) => [item.id, `In „${item.name}“`]), ["backlog", "Ins Backlog"], ["next", "In einen neuen Sprint, der sofort startet"]],
    planned[0]?.id ?? "backlog", { onchange: () => { next.hidden = next.disabled = target.value !== "next"; } });
  const dialog = sheet("Sprint abschließen", lockingForm(async () => {
    const data = !open || target.value === "backlog" ? {} : target.value === "next" ? { carry: true, next: inputs.read() } : { move_to: Number(target.value) };
    if (await send("POST", `sprints/${sprint.id}/close`, data)) {
      dialog.close();
      toast("Sprint abgeschlossen");
    }
  },
  h("p", null, stories.length ? `${doneCount(stories)} von ${stories.length} Stories sind fertig.`
    : `In diesem Sprint liegen keine Stories. Danach kannst du ${planned.length ? "den nächsten starten" : "einen neuen planen"}.`),
  open > 0 && h("label", null, `Wohin mit ${open === 1 ? "der offenen Story" : `den ${open} offenen Stories`}?`, target),
  next,
  h("button", { class: "btn primary" }, "Sprint abschließen")));
}

function navigation(route) {
  const link = (href, label, name, active) => h("a", { href, "aria-current": active ? "page" : null }, icon(name), label);
  const epics = ["focus", "backlog"].flatMap((status) => state.epics.filter((epic) => epic.status === status));
  return [
    link("#/", "Übersicht", "home", route === ""),
    link("#/sprint", "Sprint", "sprint", /^sprint(\/\d+)?$/.test(route)),
    h("button", { class: "add", type: "button", "aria-label": "Neue Story", onclick: captureSheet }, icon("plus")),
    link("#/backlog", "Backlog", "backlog", route === "backlog"),
    link("#/settings", "Mehr", "settings", route === "settings"),
    epics.length > 0 && h("div", { class: "nav-epics" }, h("h2", null, "Epics"), epics.map((epic) => h("a", {
      href: `#/epic/${epic.id}`, "data-color": epic.color, "aria-current": route === `epic/${epic.id}` ? "page" : page?.epic === epic.id && "true",
    }, h("span", { class: "dot" }, epic.title), h("span", { class: "num small" }, String(storiesOf(epic.id).filter((story) => story.status !== "done").length))))),
  ].filter(Boolean);
}

function topbar() {
  return h("header", { class: "topbar" },
    h("a", { class: "brand", href: "#/" }, "Etappe"),
    h("button", { class: "search-open", type: "button", onclick: searchSheet }, icon("search"), h("span", null, "Suchen"), h("kbd", null, "/")),
    h("button", { class: "btn primary create", type: "button", onclick: captureSheet }, icon("plus"), "Erstellen"),
    h("span", { class: "gap" }),
    h("button", { class: "icon wide", type: "button", title: "Infoleiste (I)", "aria-label": "Infoleiste ein- und ausblenden", onclick: togglePanel }, icon("panel")),
    h("button", { class: "icon wide", type: "button", title: "Tastenkürzel (?)", "aria-label": "Tastenkürzel", onclick: helpSheet }, icon("help")));
}

function togglePanel() {
  setPref("panel", !prefs.panel);
}

const currentRoute = () => location.hash.replace(/^#\/?/, "");

// Hauptteil und Navigation entstehen bei jeder Änderung neu. Eine offene Story bleibt stehen, bis die Ansicht wechselt,
// rechts wie in ihrer eigenen Ansicht. So gehen Eingaben darin nicht verloren.
function render() {
  if (!state) return;
  if (dragging || pressed) {
    pending = true;
    return;
  }
  pending = false;
  if (filters.epic && !epicOf(Number(filters.epic))) filters.epic = "";
  const route = currentRoute();
  leaveDetail(route);
  const epic = route.match(/^epic\/(\d+)$/);
  const story = route.match(/^story\/(\d+)$/);
  const closed = route.match(/^sprint\/(\d+)$/);
  turnPage(story && Number(story[1]));
  const views = { sprint: sprintView, backlog: backlogView, settings: settingsView };
  const content = epic ? epicView(Number(epic[1])) : story ? storyView(Number(story[1]))
    : closed ? closedSprintView(Number(closed[1])) : (views[route] || homeView)();
  // Eine neue Ansicht braucht auch hier einen Namen, sonst heißt ihr Tab Übersicht
  const opened = story && storyOf(Number(story[1]));
  const names = { sprint: activeSprint()?.name || "Sprint", backlog: "Backlog", settings: "Einstellungen" };
  const name = epic ? epicOf(Number(epic[1]))?.title : opened ? `${storyKey(opened)} ${opened.title}`
    : closed ? state.sprints.find((sprint) => sprint.id === Number(closed[1]))?.name : names[route];
  document.title = `${name || "Übersicht"} – Etappe`;
  if (!document.getElementById("main")) {
    root.replaceChildren(h("div", { class: "shell", id: "shell" }, topbar(),
      h("nav", { class: "nav", id: "nav", "aria-label": "Hauptmenü" }), h("main", { id: "main" }), h("aside", { id: "aside", "aria-label": "Infoleiste" })));
  }
  const main = document.getElementById("main");
  const same = route === lastRoute;
  const held = document.activeElement === document.body ? null : areaOf(document.activeElement);
  if (!same) trail.delete(main);
  rememberFocus();
  const top = same ? window.scrollY : 0;
  const left = same ? [...main.querySelectorAll(".board")].map((board) => board.scrollLeft) : [];
  const active = main.contains(document.activeElement) && document.activeElement.id ? document.activeElement : null;
  const kept = active && { id: active.id, start: active.tagName === "INPUT" ? active.selectionStart : null };
  const nodes = [...unsavedNotes(), ...[content].flat().filter(Boolean)];
  if (page && main.contains(page.node) && nodes.includes(page.node)) replaceAround(page.node, nodes, nodes.indexOf(page.node));
  else main.replaceChildren(...nodes);
  page?.refresh();
  document.getElementById("nav").replaceChildren(...navigation(route));
  renderAside(route);
  main.querySelectorAll(".board").forEach((board, index) => { board.scrollLeft = left[index] || 0; });
  const again = kept && document.getElementById(kept.id);
  if (again) {
    again.focus({ preventScroll: true });
    if (kept.start !== null) again.setSelectionRange(kept.start, kept.start);
  }
  window.scrollTo(0, top);
  if (held && (same || held !== main)) recoverFocus(held);
  // In einer neuen Ansicht geht es bei der Überschrift weiter
  const title = main.querySelector("h1");
  if (!same && title && byKeyboard && document.activeElement === document.body) {
    title.tabIndex = -1;
    title.focus({ preventScroll: true });
  }
  lastRoute = route;
  drawn = performance.now();
  dodge();
}

const storyLink = (story) => h("a", {
  href: `#/story/${story.id}`, title: "Als eigene Ansicht öffnen", "aria-label": `${storyKey(story)} als eigene Ansicht öffnen`,
}, icon("story"), storyKey(story));

function renderAside(route) {
  const aside = document.getElementById("aside");
  if (detail && !storyOf(detail.id)) detail = null;
  if (detail) {
    detail.refresh();
    if (!aside.contains(detail.node)) {
      aside.replaceChildren(h("div", { class: "top" }, h("h2", { class: "key num" }, storyLink(storyOf(detail.id))),
        h("button", { class: "icon", type: "button", title: "Schließen (Esc)", "aria-label": "Story schließen", onclick: closeDetail }, icon("close"))), detail.node);
    }
    document.querySelectorAll(`#main .card[data-id="${detail.id}"]:not(.epic), #main .issue[data-id="${detail.id}"]`).forEach((node) => node.classList.add("selected"));
  } else {
    const top = aside.scrollTop;
    aside.replaceChildren(...insights(route));
    aside.scrollTop = top;
  }
  const empty = !aside.children.length;
  aside.hidden = empty;
  document.getElementById("shell").classList.toggle("no-panel", empty || (!detail && !prefs.panel));
  refreshSheets.forEach((refresh) => refresh());
}

function showLogin() {
  session += 1;
  queue = Promise.resolve();
  state = detail = page = null;
  document.title = "Etappe";
  refreshSheets.clear();
  document.querySelectorAll("dialog").forEach((dialog) => dialog.remove());
  tieHistory();
  const username = h("input", { autocomplete: "username", autocapitalize: "none", required: true, maxlength: "64" });
  const password = h("input", { type: "password", autocomplete: "current-password", required: true, maxlength: "256" });
  const error = h("p", { class: "error", role: "alert" });
  const button = h("button", { class: "btn primary" }, "Anmelden");
  root.replaceChildren(h("div", { class: "login" }, h("h1", null, "Etappe"), h("form", {
    onsubmit: async (event) => {
      event.preventDefault();
      button.disabled = true;
      error.textContent = "";
      try {
        await api("POST", "login", { username: username.value, password: password.value });
        await load();
        resume();
      } catch (problem) {
        error.textContent = problem.message;
        button.disabled = false;
      }
    },
  }, (drafts.size > 0 || parked.length > 0) && h("p", { class: "note" }, "Dein ungespeicherter Text ist nach der Anmeldung wieder da."),
  h("label", null, "Benutzername", username), h("label", null, "Passwort", password), error, button)));
  username.focus();
}

async function load() {
  await exchange("GET", "state");
  render();
}

window.addEventListener("hashchange", render);
window.addEventListener("scroll", dodge, { passive: true });
window.addEventListener("resize", dodge);
// Wer per Tastatur bei der Meldung ist, dem verschwindet sie nicht
toastBox.addEventListener("focusin", () => clearTimeout(toastTimer));
toastBox.addEventListener("focusout", () => {
  clearTimeout(toastTimer);
  toastTimer = setTimeout(hideToast, 7000);
});
docked.addEventListener("change", () => (detail ? closeDetail() : render()));

// Solange die Maustaste gedrückt ist, wartet das Neuzeichnen. Sonst verschwindet das Ziel unter dem Klick,
// wenn beim Verlassen eines Feldes gerade gespeichert wird.
// Auswahlfelder und Kontextmenüs verschlucken das Loslassen, deshalb die Ausnahme und die Prüfung bei Bewegung.
let touch = false;
const release = () => {
  pressed = false;
  if (pending) render();
};
document.addEventListener("pointerdown", (event) => {
  touch = event.pointerType !== "mouse";
  pressed = event.button === 0 && !event.target.closest("input, select, textarea");
}, true);
for (const name of ["pointerup", "pointercancel", "contextmenu"]) document.addEventListener(name, () => setTimeout(release), true);
document.addEventListener("pointermove", (event) => { if (pressed && !event.buttons) release(); }, true);
document.addEventListener("click", (event) => {
  pressed = false;
  if (!misclick(event)) return;
  event.preventDefault();
  event.stopImmediatePropagation();
}, true);

// Nach einem Klick rückt oft etwas anderes unter den Zeiger: die nächste Karte, der nächste Papierkorb, der Knopf
// einer Rückfrage. Der zweite Klick eines Doppelklicks galt nicht ihm. Touch zählt Doppelklicks nicht mit (detail),
// dort entscheidet die Zeit. late: Jemand klickt aus Ungeduld noch einmal, als die späte Antwort gerade eintrifft.
let lastClick = { time: -Infinity, x: 0, y: 0, target: null };
function misclick(event) {
  if (!event.detail) return false; // Tastatur
  const { target } = event;
  const node = target.closest("label")?.control || target.closest("button, a, input, select, textarea, summary") || target;
  const since = event.timeStamp - lastClick.time;
  const near = Math.hypot(event.clientX - lastClick.x, event.clientY - lastClick.y) < 24;
  const late = since > 400 && since < 10000 && event.timeStamp - drawn < 300;
  const missed = near && node !== lastClick.target && (event.detail > 1 || (touch && since < 400) || late);
  lastClick = { time: event.timeStamp, x: event.clientX, y: event.clientY, target: missed ? lastClick.target : node };
  return missed;
}

document.addEventListener("keydown", (event) => {
  if (!state) return;
  const key = event.key?.toLowerCase();
  if (document.querySelector("dialog")) {
    // Selbst schließen: Ein zweites Esc könnte sonst mehrere Dialoge auf einmal schließen, auch ungefragt
    if (key !== "escape" || event.isComposing) return;
    event.preventDefault();
    const dialog = topDialog();
    if (dialog && !event.repeat) dismiss(dialog);
    return;
  }
  if ((event.ctrlKey || event.metaKey) && !event.shiftKey && !event.altKey && key === "k") {
    event.preventDefault();
    searchSheet();
    return;
  }
  const typing = event.target.closest?.("input, textarea, select");
  if (key === "escape") {
    if (typing) typing.blur();
    else closeDetail();
    return;
  }
  if (typing || event.ctrlKey || event.metaKey || event.altKey) return;
  const go = (hash) => () => visit(hash);
  const action = {
    c: captureSheet, "/": searchSheet, f: () => document.getElementById("filter-text")?.focus(), i: togglePanel, "?": helpSheet,
    1: go("#/"), 2: go("#/sprint"), 3: go("#/backlog"), 4: go("#/settings"),
  }[key];
  if (!action) return;
  event.preventDefault();
  action();
});
document.addEventListener("visibilitychange", () => {
  const editing = document.querySelector("dialog") || ["INPUT", "SELECT"].includes(document.activeElement?.tagName);
  if (document.visibilityState === "visible" && state && !editing && !dragging) load().catch(() => {});
});
window.addEventListener("beforeunload", (event) => {
  if (drafts.size || parked.length || document.activeElement?.unsettled || [...document.querySelectorAll("dialog")].some((dialog) => dialog.touched())) event.preventDefault();
});
tieHistory(); // Nach dem Neuladen bei offenem Dialog
load().catch((error) => {
  if (!root.children.length) {
    root.replaceChildren(h("div", { class: "login" }, h("h1", null, "Etappe"), h("p", null, error.message),
      h("button", { class: "btn primary", type: "button", onclick: () => location.reload() }, "Neu laden")));
  }
});
