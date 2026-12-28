# 0004: Datumsangaben nur von 2000 bis 2100

- Status: vorgeschlagen
- Datum: 2026-12-28

## Kontext

Beim Tippen eines Datums entstehen Jahre wie 0027 oder 0202. Der Server nahm jedes gültige Datum an, solche Stories galten als seit Jahrhunderten überfällig.

## Entscheidung

- Fälligkeit, Sprint-Start und Sprint-Ende müssen in den Jahren 2000 bis 2100 liegen, beide einschließlich. Alles andere lehnt der Server mit 400 ab.
- Geprüft wird nur, was eine Anfrage mitschickt. Eine Story mit einem älteren Datum außerhalb des Bereichs lässt sich weiter bearbeiten, das Datum korrigieren oder entfernen.
- Beim Bearbeiten eines Sprints gehören Start und Ende immer dazu. Liegt eines außerhalb, muss es dabei korrigiert werden. Abschließen geht auch ohne Korrektur.

## Verworfene Alternativen

- Bereich relativ zum heutigen Tag: Dieselbe Eingabe wäre je nach Tag gültig oder nicht.
- Vorhandene Daten per Migration korrigieren: Das gemeinte Jahr lässt sich nicht sicher erraten.

## Folgen

- Vertippte Jahre fallen sofort auf.
- Vorhandene Daten außerhalb des Bereichs bleiben stehen, bis sie jemand korrigiert.
