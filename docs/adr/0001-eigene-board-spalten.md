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

## Ergänzung vom 2026-12-28: Fertig-Datum beim Zurücknehmen

„Rückgängig“ hat `done_at` auf heute gesetzt und damit Burndown und „Zuletzt fertig“ verfälscht.

- Eine Anfrage darf `done_at` mitschicken, aber nur zusammen mit dem Wechsel aus einer nicht fertigen in eine fertige Spalte, über `PATCH /api/stories/<id>` oder `/api/order`. Ohne Angabe gilt wie bisher heute.
- Das Datum muss gültig sein, in den Jahren 2000 bis 2100 liegen ([ADR 4](0004-datumsbereich.md)) und darf nicht in der Zukunft liegen. Heute ist erlaubt.
- Alles andere lehnt der Server mit 400 ab: ohne Spaltenwechsel, mit offener Zielspalte, beim Anlegen und beim Wechsel zwischen zwei fertigen Spalten, bei dem das Datum ohnehin stehen bleibt.

## Ergänzung vom 2027-01-02: Rückfrage vor dem Verlust des Fertig-Datums

Wer eine fertige Spalte auf offen oder in Arbeit umstellte oder sie löschte und ihre Stories in eine nicht fertige Spalte schob, verlor ohne Hinweis das `done_at` aller Stories darin. Zurückstellen trägt das heutige Datum ein, das alte ist weg.

- Vorher kommt eine Rückfrage, sobald mindestens eine Story ihr Fertig-Datum verlöre. Sie nennt die Zahl der Stories und sagt, wenn welche aus abgeschlossenen Sprints dabei sind. Abbrechen ändert nichts und behält die Eingaben.
- Keine Rückfrage kommt bei einer Spalte ohne fertige Stories, beim Wechsel von fertig nach fertig und bei allen anderen Wechseln. Auch nicht bei der letzten fertigen Spalte: Der Server lehnt das ab, es geht also nichts verloren.
- Gefragt wird nur in der Oberfläche. Die Routen und die Regel für `done_at` bleiben, wie sie sind.
