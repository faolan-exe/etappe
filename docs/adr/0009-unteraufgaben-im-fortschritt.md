# 0009: Unteraufgaben zählen im Fortschritt des Sprints

- Status: vorgeschlagen
- Datum: 2027-01-02

## Kontext

Fortschritt und Burndown haben nur ganze Stories gezählt. Wer in einer großen Story Unteraufgaben abhakt, sah davon bis zur fertigen Story nichts.

## Entscheidung

- Im laufenden Sprint zählen Fortschritt und Burndown Aufgaben: jede Unteraufgabe einzeln, eine Story ohne Unteraufgaben als eine. Das gilt auch für den Sprint-Kasten in der Übersicht.
- Eine erledigte Unteraufgabe ist fertig, egal in welcher Spalte die Story liegt. Eine offene zählt zur Kategorie der Spalte.
- Liegt die Story in einer fertigen Spalte, sind alle ihre Unteraufgaben fertig, auch nicht abgehakte. Für den Burndown gilt der frühere der beiden Tage.
- `subtasks.done_at` hält den Tag des Abhakens fest. Zurücknehmen löscht ihn. Beim Anlegen darf er nur zusammen mit `done` mitkommen und nicht in der Zukunft liegen, damit „Rückgängig“ nach dem Löschen das alte Datum behält.
- Für schon abgehakte Unteraufgaben ist der Tag nicht bekannt. Die Migration nimmt das Fertig-Datum der Story, sonst den Tag der Migration.
- Das gleichmäßige Tempo im Burndown beginnt bei dem, was zum Start offen war. Unteraufgaben aus übernommenen Stories sind oft schon vorher erledigt.

## Verworfene Alternativen

- Anteil der Story (2 von 4 erledigt zählt als halbe Story): Stories wiegen gleich viel, aber es entstehen krumme Zahlen.
- Nur eines der beiden Diagramme umstellen: Balken und Kurve würden sich widersprechen.

## Folgen

- Stories mit vielen Unteraufgaben wiegen mehr. Eine neue Unteraufgabe erhöht den Umfang, auch rückwirkend in der Kurve, wie bei neuen Stories ([ADR 1](0001-eigene-board-spalten.md)).
- Sind alle Unteraufgaben abgehakt, steht die Story im Diagramm auf fertig, auch wenn sie noch in einer offenen Spalte liegt.
- Epics, „Nach Epic“, Story Points, frühere Sprints und der Sprint-Abschluss zählen weiter ganze Stories.
