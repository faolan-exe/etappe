# 0008: Sprints im Voraus planen

- Status: vorgeschlagen
- Datum: 2026-12-30

## Kontext

Ein neuer Sprint lief bisher sofort. Der nächste und übernächste ließen sich erst anlegen, wenn der laufende abgeschlossen war. Vorbild für die Planung ist Jira.

## Entscheidung

- Neben höchstens einem laufenden gibt es beliebig viele geplante Sprints (`state = 'planned'`). Ihre Zeiträume dürfen sich überlappen. Für die Daten gilt [ADR 4](0004-datumsbereich.md).
- Geplante Sprints sind nach Startdatum sortiert, bei gleichem Start nach dem Anlegen. „Der nächste“ ist der erste in dieser Reihenfolge.
- Gestartet wird nur von Hand und nur, wenn kein anderer Sprint läuft. Name, Ziel und Zeitraum lassen sich dabei anpassen, vorgeschlagen wird der geplante Zeitraum.
- Eine Story liegt in höchstens einem Sprint. Beim Einplanen behält sie ihre Spalte. Abgeschlossene Sprints nehmen keine Stories an.
- Löschen lassen sich nur geplante Sprints. Ihre Stories gehen zurück ins Backlog.
- Beim Abschließen gehen offene Stories in einen geplanten Sprint, in einen neuen oder ins Backlog. Vorausgewählt ist der nächste geplante, ohne geplante das Backlog. Übernommene Stories stehen hinter den schon eingeplanten.
- Ein neuer Sprint beim Abschließen startet wie bisher sofort, die Auswahl sagt das dazu. Dasselbe gilt für „Sprint starten“ in der Sprint-Ansicht, wenn nichts geplant ist. Im Backlog angelegte Sprints sind immer erst geplant.
- Board, Limits, Burndown und Fortschritt zeigen nur den laufenden Sprint.
- Die Schnittstelle nimmt `sprint_id` entgegen, `null` heißt Backlog. `in_sprint` bleibt als Kurzform für den laufenden Sprint.
- Die Migration baut die Tabelle `sprints` neu auf, weil SQLite eine CHECK-Bedingung nicht ändern kann. Migrationen laufen deshalb ohne Prüfung der Fremdschlüssel, sonst gingen beim Löschen der alten Tabelle alle Zuordnungen verloren.

## Verworfene Alternativen

- Geplante Sprints am Startdatum automatisch starten: Der laufende ist dann oft noch nicht abgeschlossen, und was mit seinen offenen Stories passiert, muss jemand entscheiden.
- Eigene Spalte für „geplant“ neben dem alten Status: spart den Neuaufbau der Tabelle, ergibt aber zwei Felder, die sich widersprechen können.
- Knopf „Starten“ ausblenden, solange ein Sprint läuft: Dann bleibt unklar, warum es nicht geht.

## Folgen

- Eine neue Migration, die eine Tabelle neu aufbaut, muss selbst prüfen, dass keine Verweise ins Leere zeigen. Der Test dazu steht in tests/test_migration.py.
- Zurück zu einer älteren Version geht es nur mit einem Backup.

## Offene Fragen

- Reicht die Reihenfolge nach Startdatum, oder sollen sich geplante Sprints wie in Jira von Hand umsortieren lassen?
- Soll das Starten den Zeitraum auf heute verschieben, wenn der geplante Start nicht heute ist?
- Soll ein neuer Sprint beim Abschließen wie in Jira nur geplant werden, statt sofort zu starten?
- Gehören übernommene Stories im nächsten Sprint nach oben statt ans Ende?
- „Rückgängig“ kann eine Story nicht in einen abgeschlossenen Sprint zurücklegen, sie landet dann im Backlog. Betrifft Stories, die nach dem Abschluss noch einmal verschoben werden. Soll es dafür eine Ausnahme geben?
- Soll die Infoleiste im Backlog auch den Umfang der geplanten Sprints zeigen, etwa ihre Story Points?
