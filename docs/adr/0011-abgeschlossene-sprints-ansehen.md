# 0011: Abgeschlossene Sprints ansehen

- Status: vorgeschlagen
- Datum: 2027-01-02

## Kontext

Von früheren Sprints war nur „x von y“ zu sehen, nicht, welche Stories darin fertig wurden. Gespeichert sind beim Abschluss nur die beiden Zahlen. Offene Stories wandern dabei in einen anderen Sprint oder ins Backlog ([ADR 8](0008-geplante-sprints.md)).

## Entscheidung

- `#/sprint/<id>` zeigt einen abgeschlossenen Sprint: Zeitraum, Abschlussdatum, Ziel, Ergebnis und Stories. `#/sprint` bleibt der laufende.
- Die Adresse des laufenden Sprints führt zu `#/sprint`, die eines geplanten ins Backlog, eine unbekannte zur Übersicht.
- Das Ergebnis ist das beim Abschluss gespeicherte und wird nie neu berechnet.
- Die Liste zeigt die Stories, die heute noch zum Sprint gehören, mit ihrem jetzigen Status. Sind es weniger als beim Abschluss, sagt ein Satz, warum.
- Die Ansicht ist nur zum Ansehen: kein Ziehen, keine Auswahl des Status in der Zeile, kein Bearbeiten, Löschen oder Wiedereröffnen des Sprints. Die Story selbst öffnet sich wie überall und lässt sich dort ändern.
- Der Weg dorthin sind die Namen unter „Frühere Sprints“. Der Kasten steht auch in schmalen Fenstern, dort unter dem Inhalt, und auch, wenn kein Sprint läuft.

## Verworfene Alternativen

- Beim Abschluss festhalten, welche Stories im Sprint lagen: Die Liste wäre vollständig, braucht aber eine neue Tabelle und hilft für schon abgeschlossene Sprints nicht.
- Ergebnis aus der Liste berechnen: Es würde sich nachträglich ändern, sobald eine Story gelöscht, verschoben oder wieder geöffnet wird.
- Burndown und Story Points je Sprint: nicht gewünscht.

## Folgen

- Frühere Sprints lassen sich verlinken.
- Ergebnis und Liste können voneinander abweichen. Welche Stories beim Abschluss offen waren, ist nicht mehr zu sehen.
