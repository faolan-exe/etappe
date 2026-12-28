# 0002: Fertiges Image über die GitHub Container Registry

- Status: vorgeschlagen
- Datum: 2026-12-28

## Kontext

Bisher wurde das Image auf dem Server aus dem Quellcode gebaut. Aktualisieren soll mit `docker compose pull` gehen.

## Entscheidung

- Die CI baut bei jedem Merge nach `main` ein Image für amd64 und arm64 und veröffentlicht es unter `ghcr.io/faolan-exe/etappe`.
- Tags: `latest` für den Stand von `main`, `sha-<commit>` für einen festen Stand.
- Veröffentlicht wird nur, wenn Tests, Lint und ein Probestart des Containers erfolgreich sind.
- Die compose.yaml nutzt das fertige Image. `ETAPPE_VERSION` wählt einen anderen Tag.

## Verworfene Alternativen

- Weiter auf dem Server bauen: braucht den Quellcode dort, `docker compose pull` geht nicht.
- Docker Hub: braucht ein weiteres Konto und ein Secret in der CI.

## Folgen

- Auf dem Server genügen compose.yaml und .env.
- `latest` kann eine neue Migration enthalten. Vor dem Aktualisieren gehört deshalb ein Backup dazu, zurück geht es nur mit altem Tag und Backup.
