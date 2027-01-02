"use strict";

// Infoleiste rechts: je Ansicht eine Liste von Kästen. Hilfsfunktionen und state kommen aus app.js.

function insights(route) {
  const sprint = activeSprint();
  const planned = sprint ? sprintStories(sprint) : [];
  const work = workItems(planned);
  const epic = route.match(/^epic\/(\d+)$/);
  if (route === "settings" || /^story\/\d+$/.test(route)) return [];
  if (/^sprint\/\d+$/.test(route)) return [historyBox()].filter(Boolean);
  if (epic) {
    const stories = storiesOf(Number(epic[1]));
    return [progressBox("Fortschritt", stories), dueBox(stories), recentBox(stories)].filter(Boolean);
  }
  if (route === "sprint") {
    return [sprint && progressBox("Fortschritt", planned, work), sprint && burndownBox(sprint, work),
      planned.length > 0 && epicBox(planned), sprint && dueBox(planned), historyBox()].filter(Boolean);
  }
  if (route === "backlog") return [sprint && loadBox(planned), dueBox(state.stories), historyBox()].filter(Boolean);
  return [totalsBox(), sprint && sprintBox(sprint, planned), dueBox(state.stories), recentBox(state.stories)].filter(Boolean);
}

function box(title, ...content) {
  return h("section", { class: "box" }, h("h2", null, title), content);
}

// Was im Sprint als Arbeit zählt: jede Unteraufgabe einzeln, eine Story ohne Unteraufgaben als eine Aufgabe.
// Mit der Story ist auch fertig, was in ihr noch offen war. Es gilt der frühere der beiden Tage.
const workItems = (stories) => stories.flatMap((story) => {
  const subs = subsOf(story.id);
  if (!subs.length) return [{ status: story.status, done_at: story.done_at }];
  return subs.map((sub) => ({
    status: sub.done ? "done" : story.status,
    done_at: [sub.done_at, story.done_at].filter(Boolean).sort()[0] ?? null,
  }));
});

const inCategory = (items, category) => items.filter((item) => item.status === category);

function categoryCounts(stories) {
  return h("span", { class: "counts" }, CATEGORIES.map(([category, label]) => {
    const found = inCategory(stories, category);
    return h("span", { class: `count num ${category}`, title: `${label}: ${plural(found.length, "Story", "Stories")}, ${pointSum(found)} Punkte` }, String(found.length));
  }));
}

function progressBar(items) {
  const parts = [...CATEGORIES].reverse().map(([category, label]) => [category, label, inCategory(items, category).length]);
  const text = parts.map(([, label, count]) => `${label} ${count}`).join(", ");
  return [
    h("div", { class: "stack", role: "img", "aria-label": text }, parts.filter(([, , count]) => count).map(([category, label, count]) => {
      const part = h("span", { class: category, title: `${label}: ${count}` });
      part.style.flexGrow = count;
      return part;
    })),
    h("ul", { class: "legend small" }, parts.map(([category, label, count]) =>
      h("li", { class: category }, label, h("b", { class: "num" }, String(count))))),
  ];
}

function progressBox(title, stories, items = stories) {
  if (!stories.length) return box(title, h("p", { class: "muted small" }, "Noch keine Stories."));
  const points = pointSum(stories);
  return box(title, progressBar(items),
    items !== stories && stories.some((story) => subsOf(story.id).length) && h("p", { class: "muted small" }, "Unteraufgaben zählen einzeln."),
    points > 0 && h("p", { class: "muted small num" }, `${pointSum(inCategory(stories, "done"))} von ${plural(points, "Story Point", "Story Points")} fertig`));
}

function totalsBox() {
  const weekAgo = isoDate(-6);
  const tile = (value, label, late) => h("div", { class: late ? "tile late" : "tile" }, h("b", null, String(value)), h("span", null, label));
  return box("Auf einen Blick", h("div", { class: "tiles" },
    tile(inCategory(state.stories, "todo").length, "offen"),
    tile(inCategory(state.stories, "doing").length, "in Arbeit"),
    tile(state.stories.filter(isOverdue).length, "überfällig", state.stories.some(isOverdue)),
    tile(state.stories.filter((story) => story.done_at && story.done_at >= weekAgo).length, "fertig in 7 Tagen")));
}

function sprintBox(sprint, stories) {
  return h("section", { class: "box" },
    h("h2", null, h("a", { href: "#/sprint" }, sprint.name), h("span", { class: "muted small" }, timing(sprint))),
    sprint.goal && h("p", null, sprint.goal),
    stories.length ? progressBar(workItems(stories)) : h("p", { class: "muted small" }, "Noch keine Stories."));
}

function storyLinks(stories, note) {
  return h("ul", { class: "links" }, stories.map((story) => h("li", { "data-color": epicOf(story.epic_id).color },
    h("button", { type: "button", onclick: () => openStory(story.id) },
      h("span", { class: "dot" }, story.title), h("span", { class: `num small ${isOverdue(story) ? "late" : "muted"}` }, note(story))))));
}

function dueBox(stories) {
  const due = stories.filter((story) => story.status !== "done" && story.due_date && daysUntil(story.due_date) <= 14)
    .sort((a, b) => a.due_date.localeCompare(b.due_date));
  return box("Fällig", due.length ? storyLinks(due.slice(0, 6), (story) => dueText(story.due_date))
    : h("p", { class: "muted small" }, "Keine Termine in den nächsten 14 Tagen."),
  due.length > 6 && h("p", { class: "muted small" }, `und ${due.length - 6} weitere`));
}

function recentBox(stories) {
  const done = stories.filter((story) => story.done_at).sort((a, b) => b.done_at.localeCompare(a.done_at) || b.id - a.id).slice(0, 5);
  return done.length ? box("Zuletzt fertig", storyLinks(done, (story) => shortDate(story.done_at))) : null;
}

function shareRow(label, done, total, props) {
  const fill = h("i");
  fill.style.width = `${total ? (done / total) * 100 : 0}%`;
  return h("li", props, h("div", { class: "share" }, h("span", null, label), h("span", { class: "num small muted" }, `${done} von ${total}`)),
    h("div", { class: "bar" }, fill));
}

function epicBox(stories) {
  const epics = state.epics.filter((epic) => stories.some((story) => story.epic_id === epic.id));
  return box("Nach Epic", h("ul", { class: "shares" }, epics.map((epic) => {
    const own = stories.filter((story) => story.epic_id === epic.id);
    return shareRow(h("a", { href: `#/epic/${epic.id}` }, epic.title), doneCount(own), own.length, { "data-color": epic.color });
  })));
}

// Zuletzt abgeschlossene zuerst. Geplante Sprints laufen nicht unbedingt in der Reihenfolge, in der sie angelegt wurden.
const closedSprints = () => state.sprints.filter((sprint) => sprint.state === "closed")
  .sort((a, b) => b.closed_at.localeCompare(a.closed_at) || b.start_date.localeCompare(a.start_date) || b.id - a.id);

const sprintLink = (sprint) => h("a", { href: `#/sprint/${sprint.id}` }, sprint.name);

function historyBox() {
  const past = closedSprints();
  if (!past.length) return null;
  return box("Frühere Sprints", h("ul", { class: "shares" }, past.slice(0, 8).map((sprint) =>
    shareRow([sprintLink(sprint), h("span", { class: "muted small" }, ` ${spanDates(sprint).join(" bis ")}`)],
      sprint.done_count, sprint.total_count, { title: sprint.goal || null }))),
  past.length > 8 && h("details", null, h("summary", { class: "small" }, `${past.length - 8} ältere`),
    h("ul", { class: "shares" }, past.slice(8).map((sprint) => shareRow(sprintLink(sprint), sprint.done_count, sprint.total_count)))));
}

function loadBox(stories) {
  const recent = closedSprints().slice(0, 3);
  const average = recent.reduce((sum, sprint) => sum + sprint.done_count, 0) / recent.length;
  const missing = stories.filter((story) => story.points === null).length;
  return box("Sprint-Umfang",
    h("p", { class: "figure" }, h("b", null, String(stories.length)), stories.length === 1 ? " Story im laufenden Sprint" : " Stories im laufenden Sprint"),
    recent.length > 0 && h("p", { class: "muted small" }, recent.length === 1
      ? `Im letzten Sprint wurden ${recent[0].done_count} fertig.`
      : `In den letzten ${recent.length} Sprints wurden im Schnitt ${average.toLocaleString("de-DE", { maximumFractionDigits: 1 })} fertig.`),
    pointSum(stories) > 0 && h("p", { class: "muted small num" }, `${plural(pointSum(stories), "Story Point", "Story Points")}${missing ? `, ${missing} ohne Schätzung` : ""}`));
}

function svg(tag, attributes, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  node.append(...children);
  return node;
}

// Offene Aufgaben (workItems) am Ende jedes Tages. Grundlage ist done_at der Aufgaben, die jetzt im Sprint liegen:
// später hinzugefügte oder entfernte verändern also auch die Vergangenheit.
function burndownPoints(sprint, items, today = isoDate()) {
  const left = (day) => items.filter((item) => !item.done_at || item.done_at > day).length;
  const start = parseDate(sprint.start_date);
  const points = [{ day: null, left: left(isoDate(-1, start)) }];
  for (let offset = 0; ; offset += 1) {
    const day = isoDate(offset, start);
    if (day > sprint.end_date || day > today) return points;
    points.push({ day, left: left(day) });
  }
}

function burndownBox(sprint, items) {
  if (!items.length || daysUntil(sprint.start_date) > 0) return null;
  const points = burndownPoints(sprint, items);
  const days = Math.round((parseDate(sprint.end_date) - parseDate(sprint.start_date)) / 86400000) + 1;
  const total = items.length;
  const [from, to] = spanDates(sprint);
  const area = { left: 24, right: 308, top: 12, bottom: 118 };
  const x = (index) => area.left + (index / days) * (area.right - area.left);
  const y = (value) => area.bottom - (value / total) * (area.bottom - area.top);
  const last = points.length - 1;
  const text = (left, top, anchor, value) => svg("text", { x: left, y: top, "text-anchor": anchor }, value);
  const readout = h("p", { class: "small muted num" });
  const cross = svg("line", { class: "cross", y1: area.top, y2: area.bottom });
  const dot = svg("circle", { class: "dot-mark", r: 4.5 });
  const show = (index) => {
    const point = points[index];
    readout.textContent = `${point.day ? shortDate(point.day) : "Zum Start"}: ${point.left} von ${total} offen`;
    dot.setAttribute("cx", x(index));
    dot.setAttribute("cy", y(point.left));
    cross.setAttribute("x1", x(index));
    cross.setAttribute("x2", x(index));
    cross.classList.toggle("on", index !== last);
  };
  const ticks = [...new Set([0, Math.round(total / 2), total])];
  const chart = svg("svg", { viewBox: "0 0 316 138", class: "burndown", role: "img", "aria-label": `Burndown: ${points[last].left} von ${total} Aufgaben offen, ${timing(sprint)}` },
    ...ticks.flatMap((tick) => [svg("line", { class: "grid-line", x1: area.left, x2: area.right, y1: y(tick), y2: y(tick) }), text(area.left - 6, y(tick) + 4, "end", String(tick))]),
    text(area.left, 134, "start", from), text(area.right, 134, "end", to),
    // Was schon vor dem Start erledigt war, etwa in übernommenen Stories, gehört nicht zum Tempo dieses Sprints
    svg("line", { class: "ideal", x1: x(0), y1: y(points[0].left), x2: x(days), y2: y(0) }),
    cross, svg("polyline", { class: "series", points: points.map((point, index) => `${x(index)},${y(point.left)}`).join(" ") }), dot);
  chart.addEventListener("pointermove", (event) => {
    const box = chart.getBoundingClientRect();
    const position = ((event.clientX - box.left) / box.width) * 316;
    show(Math.max(0, Math.min(last, Math.round(((position - area.left) / (area.right - area.left)) * days))));
  });
  chart.addEventListener("pointerleave", () => show(last));
  show(last);
  return box("Burndown", chart, h("div", { class: "share" }, readout, h("span", { class: "small muted ideal-key" }, "gleichmäßiges Tempo")));
}
