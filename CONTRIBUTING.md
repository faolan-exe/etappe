# Mitarbeit an Etappe

Etappe ist ein persönlicher Sprint-Planer zum Selbsthosten: Flask und SQLite, Oberfläche in reinem JavaScript ohne Build-Schritt. Sprache in Code-Kommentaren, Doku und Oberfläche ist Deutsch.

## Einrichten nach dem Klonen

```sh
git config core.hooksPath .githooks
chmod +x .githooks/pre-push
uv venv .venv && uv pip install -r requirements-dev.txt
.venv/bin/playwright install --only-shell chromium
```

Der Hook blockt direkte Pushes auf `main` lokal. Der letzte Befehl lädt den Browser für die Tests, nach einer neuen Playwright-Version einmal wiederholen. Unter Linux ergänzt `--with-deps` fehlende Systembibliotheken.

## Harte Regeln

- Jede Abfrage filtert nach `user_id`. Fremde IDs laufen über `owned()` und ergeben 404.
- `stories.status` ist immer die Kategorie der Spalte. Nie direkt setzen, immer über `column_fields()` ([ADR 1](docs/adr/0001-eigene-board-spalten.md)).
- Migrationen in `app/db.py` nur hinten anhängen, bestehende nie ändern.
- Die Content Security Policy bleibt streng: keine style-Attribute, kein Inline-JavaScript, keine fremden Quellen.
- Schreibende Anfragen brauchen den Header `X-Etappe: 1`.

## Stack und Befehle

Python 3.13, Flask, SQLite, gunicorn. Tests mit pytest, die Oberfläche über Playwright ([ADR 3](docs/adr/0003-browser-tests-mit-playwright.md)), Lint mit Ruff.

```sh
.venv/bin/python -m pytest
.venv/bin/ruff check .
```

Lokal starten, `DATA_DIR` muss dabei gesetzt sein:

```sh
cd app
DATA_DIR=/tmp/etappe ../.venv/bin/python manage.py create-user test
DATA_DIR=/tmp/etappe ../.venv/bin/gunicorn -b 127.0.0.1:8092 --threads 4 --no-control-socket main:app
```

Eigenes Image bauen und mit der compose.yaml starten:

```sh
docker build -t ghcr.io/faolan-exe/etappe:dev .
ETAPPE_VERSION=dev docker compose up -d
```

Nach jedem Merge nach `main` baut die CI das Image und veröffentlicht es als `latest` und `sha-<commit>` ([ADR 2](docs/adr/0002-image-ueber-ghcr.md)).

## Code-Regeln

- Kleine, fokussierte Änderungen. Kein Refactoring nebenbei, das nicht zur Aufgabe gehört.
- Jede Fachregel bekommt einen Test, der ihre Grenzfälle abdeckt.
- Keine Secrets im Code. Konfiguration über Umgebungsvariablen, `.env` ist in `.gitignore`.

## Git

- Nie direkt auf `main` pushen, nie force-pushen auf geteilte Branches.
- Branch pro Aufgabe: `feat/<nr>-<kurz>`, `fix/<nr>-<kurz>`, `docs/<kurz>`, `chore/<kurz>`.
- Commits nach Conventional Commits: `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`.
- PR nach `main`, Squash-Merge, sobald die CI (Tests + Lint) grün ist. Review bei Bedarf auch nachträglich.
- Vor dem PR: Tests und Lint lokal grün.

## Arbeitsweise

- Zu Beginn: `git pull`, zugehöriges Issue lesen. Offene Arbeit steht in GitHub-Issues.
- Eine Architektur- oder Fachentscheidung getroffen → ADR in `docs/adr/` anlegen (Vorlage `0000-vorlage.md`, Status `vorgeschlagen`, bis alle Beteiligten zugestimmt haben).
