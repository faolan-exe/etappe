# 1. Eigene Board-Spalten mit fester Kategorie

Datum: 2026-12-28. Status: angenommen

## Ausgangslage

Das Board hatte die festen Spalten To do, In Arbeit und Fertig. Eigene Spalten sollen möglich sein. Fortschritt, Burndown und Sprint-Abschluss müssen trotzdem wissen, wann eine Story fertig ist.

## Entscheidung

- Spalten liegen je Benutzer in `board_columns` und gelten für alle Sprints.
- Jede Spalte hat eine Kategorie: `todo`, `doing` oder `done`. `stories.status` ist immer die Kategorie der Spalte und wird nur vom Server gesetzt.
- Es bleibt mindestens eine offene und eine fertige Spalte. Neue Stories landen in der ersten offenen, der Sprint-Abschluss braucht eine fertige.
- `done_at` wird beim Wechsel in die Kategorie fertig gesetzt und beim Verlassen gelöscht. Zwischen zwei fertigen Spalten bleibt es stehen.
- Beim Löschen einer Spalte wandern ihre Stories in eine andere.
- Das Limit einer Spalte warnt nur, es sperrt nicht. Gezählt werden die Stories im laufenden Sprint.

## Folgen

- Auswertungen fragen `status` ab und funktionieren mit beliebig vielen Spalten.
- Der Burndown rechnet mit den Stories, die jetzt im Sprint liegen. Wer eine Story nachträglich hinzufügt, verändert damit auch die Kurve der vergangenen Tage. Ein Verlauf des Sprint-Umfangs wird nicht gespeichert.

## Offene Fragen

- Die Übersicht der Epics behält ihre vier festen Spalten. Sollen auch sie anpassbar werden?
- Fällig zeigt die nächsten 14 Tage. Passt der Zeitraum?
