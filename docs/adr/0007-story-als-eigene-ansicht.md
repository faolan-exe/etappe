# 0007: Story als eigene Ansicht

- Status: vorgeschlagen
- Datum: 2026-12-29

## Kontext

Die rechte Leiste ist schmal, und eine Story hatte keine eigene Adresse. Wie in Jira soll der Schlüssel (ET-17) zur vollen Ansicht der Story führen. [ADR 6](0006-zurueck-und-dialoge.md) hat `#/story/5` nur als Adresse für Dialoge verworfen.

## Entscheidung

- `#/story/<id>` ist eine Ansicht wie Sprint oder Epic, kein Dialog. Zurück wechselt also die Ansicht. Leiste und Dialog bleiben ohne eigene Adresse.
- Ansicht, Leiste und Dialog benutzen dieselben Felder (`storyDetail`). Der Knoten bleibt beim Neuzeichnen im Dokument stehen, damit Fokus, Cursor und Eingaben erhalten bleiben.
- Eine Story ist nie zweimal offen: Beim Wechsel in die Ansicht schließt die Leiste, und dort öffnet sich dieselbe Story nicht noch einmal. Eine andere darf daneben in der Leiste stehen.
- Beim Verlassen wird gespeichert, was angefangen ist, auch bei Browser-Zurück.
- Wird die Story gelöscht, geht es bei ihrem Epic weiter. Unbekannte Adressen führen zur Übersicht.

## Verworfene Alternativen

- Eigenes Formular für die Ansicht: doppelte Felder und doppelte Regeln gegen Textverlust.
- Auch schmale Fenster öffnen statt des Dialogs die Ansicht: Nach dem Schließen wäre die Stelle in der Liste verloren.

## Folgen

- Stories lassen sich verlinken und in einem neuen Tab öffnen.
- Neue Felder in `storyDetail` erscheinen an allen drei Stellen und müssen in ein und zwei Spalten passen.
