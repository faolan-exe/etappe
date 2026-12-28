# 0003: Browser-Tests mit Playwright

- Status: vorgeschlagen
- Datum: 2026-12-28

## Kontext

Ein großer Teil der Logik steckt in app.js und insights.js: Ziehen, Dialoge, Filter, Burndown. Die Tests gegen die API sehen davon nichts. Die Oberfläche hat keinen Build-Schritt und soll auch keinen bekommen.

## Entscheidung

- Die Oberfläche wird mit Playwright für Python in derselben pytest-Suite geprüft, gegen einen echten Server im Testprozess mit eigener Datenbank.
- Playwright steht mit fester Version in requirements-dev.txt. Jede Version bringt genau einen Chromium-Build mit, lokal und in der CI läuft also derselbe Browser.
- Installiert wird nur die Headless-Variante: `playwright install --only-shell chromium`.
- Server und Browser rechnen in den Tests in der Zeitzone Europe/Berlin.
- Fachregeln werden weiter über die API geprüft. Browser-Tests gibt es für Verhalten, das nur in der Oberfläche steckt.

## Verworfene Alternativen

- Installiertes Chrome verwenden: spart den Download, die Version hängt aber vom Rechner ab.
- Tests in Node mit jsdom: braucht eine zweite Werkzeugkette, und Layout, Ziehen und modale Dialoge fehlen dort.
- Selenium: Browser und Treiber sind getrennt zu pflegen, Warten auf Elemente ist umständlicher.

## Folgen

- Nach dem Klonen und nach jeder neuen Playwright-Version muss der Browser einmal geladen werden.
- Die CI lädt den Browser bei jedem Lauf und dauert dadurch etwas länger.
- Geprüft wird nur Chromium. Fehler, die nur in Firefox oder Safari auftreten, bleiben unbemerkt.
- Das Image ändert sich nicht, Playwright ist nur für die Entwicklung nötig.
