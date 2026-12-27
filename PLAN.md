# Umsetzungsplan: Remote-MCP auf Vercel

## Ziel

Derselbe nur lesende Garmin-MCP-Server, zusätzlich per HTTPS erreichbar, nur mit geheimem Token nutzbar.
Der lokale Server funktioniert unverändert weiter.

## Entscheidungen

- **Ein Repo**, gemeinsamer Kern, zwei Einstiegspunkte.
- **Authentisierung:** statisches Bearer-Token (`Authorization: Bearer <token>`), kein OAuth.
- **Secrets** nur als Vercel-Environment-Variablen, nie im Repo oder in der URL.

## Zielstruktur

```
garmin-mcp/
├── garmin_core/
│   ├── __init__.py        # truststore, exportiert mcp
│   ├── client.py          # Token, API-Aufrufe
│   └── tools.py           # MCP-Instanz und alle Tools
├── garmin_mcp_server.py   # lokal (stdio), Pfad bleibt gleich
├── asgi.py                # remote (HTTP + Token-Prüfung), von Vercel automatisch erkannt
├── tests/
│   └── test_remote.py
├── .python-version
├── vercel.json
└── requirements.txt
```

## Schritte

Jeder Schritt endet mit einer Prüfung und einem Commit. Arbeit auf einem Branch `feature/remote-mcp`.

### [x] 1. Kern auslagern

- Code aus `garmin_mcp_server.py` nach `garmin_core/` verschieben, ohne Verhaltensänderung.
- `garmin_mcp_server.py` importiert nur noch `mcp` und ruft `mcp.run()` auf.

**Prüfung:** Lokaler Server listet dieselben Tools wie vorher; ein echter Aufruf in Claude funktioniert.

### [x] 2. Kern für den Serverbetrieb vorbereiten

- Pfad des Token-Caches per `GARMIN_TOKEN_CACHE_FILE` einstellbar (`PersonalApiAuthenticator` hat dafür
  den Parameter `bearer_token_cache_file`). Ohne Variable bleibt der bisherige Pfad.
- Zeitzone für `today` / `yesterday` per `GARMIN_TIMEZONE`. Ohne Variable gilt wie bisher die Systemzeit.
- `requirements.txt`: `mcp>=2,<3`, zusätzlich `tzdata`.

**Prüfung:** Lokal unverändert; Datumslogik mit gesetzter Zeitzone getestet.

### [x] 3. Remote-Einstieg mit Token-Prüfung

- `asgi.py`: `mcp.streamable_http_app(stateless_http=True, json_response=True, ...)`, Endpunkt `/mcp`.
- Host-Prüfung des SDK passend einstellen. Der Standard (`host="127.0.0.1"`) ist für lokalen Betrieb gedacht
  und kann Anfragen an die Vercel-Domain ablehnen.
- ASGI-Middleware: Token mit `hmac.compare_digest` vergleichen, sonst 401.
  Fehlt `MCP_AUTH_TOKEN` oder ist es kürzer als 32 Zeichen, wird jede Anfrage abgelehnt.
- Weder Token noch API-Key werden geloggt.

**Prüfung:** Tests für: kein Header → 401, falsches Token → 401, Variable fehlt → 401, richtiges Token → Tool-Liste.

### [x] 4. Lokal als HTTP-Server testen

- App mit `uvicorn asgi:app` starten.
- Mit MCP Inspector oder Claude Code (`--transport http`, `--header`) verbinden.

**Prüfung:** Ein echter Tool-Aufruf liefert Garmin-Daten.

**Ergebnis:** Echte Garmin-Aufrufe über die Remote-App funktionieren (MCP-Client direkt an der App, ohne Netzwerk).
Über `http://127.0.0.1` klappt es auf dem Windows-Rechner nicht: Etwas Lokales, vermutlich der Webschutz des
Virenscanners, verfälscht die Antworten unterwegs. Der Server selbst sendet sie korrekt.
Der Test über das Netzwerk folgt deshalb in Schritt 6 per HTTPS.

### [x] 5. Vercel konfigurieren

- Einstieg ist `asgi.py` im Projektstamm statt `api/index.py`: Das `api/`-Verzeichnis empfiehlt Vercel nur noch
  für Bestandsprojekte. Eine Pfad-Umleitung ist so nicht nötig.
- `vercel.json`: Framework `python`, Region Frankfurt (`fra1`), Tests und Doku nicht im Bundle.
- `.python-version`: `3.12`.
- `.gitignore`: `.vercel`.

**Prüfung:** `vercel build` läuft durch (unter Linux/WSL; unter Windows fehlt der CLI das Recht für Symlinks).

### [ ] 6. Deployen (teilweise durch dich)

- Du: Vercel-Projekt anlegen und mit dem Repo verbinden.
- Du: Token erzeugen:
  `python -c "import secrets; print(secrets.token_urlsafe(32))"`
- Du: Environment-Variablen für **Production** setzen:

| Variable | Wert | Sensitive |
| --- | --- | --- |
| `GARMIN_PERSONAL_API_KEY` | dein Garmin-Key | ja |
| `MCP_AUTH_TOKEN` | das erzeugte Token | ja |
| `GARMIN_TOKEN_CACHE_FILE` | `/tmp/garmin-token.json` | nein |
| `GARMIN_TIMEZONE` | `Europe/Zurich` | nein |

- Deployen.

**Prüfung:** Auf der Production-URL ohne Token 401, mit Token Tool-Liste und ein echter Aufruf.
Preview-URLs sind bei Vercel meist zusätzlich geschützt, deshalb gegen Production testen.

### [ ] 7. In Claude einbinden (durch dich)

- claude.ai → Connectors → Custom Connector, URL `https://<projekt>.vercel.app/mcp`.
- Request-Header `Authorization`, Wert `Bearer <token>` (inklusive `Bearer `).
- Für Claude Code:
  `claude mcp add --transport http garmin-remote https://<projekt>.vercel.app/mcp --header "Authorization: Bearer <token>"`

**Prüfung:** Abfrage aus claude.ai und vom Handy.

### [ ] 8. Dokumentieren

- README: Abschnitt "Remote-Server" mit Einrichtung und Wartung.

## Wartung

- **Garmin-Key läuft ab:** neuen Key in Vercel eintragen, neu deployen.
- **MCP-Token wechseln:** neu erzeugen, in Vercel ersetzen, neu deployen, Connector in Claude neu anlegen.

## Offene Risiken

- **Bearer-Token je Instanz:** `/tmp` ist flüchtig, nach jedem Kaltstart wird ein neues Token geholt.
  Ob Garmin das begrenzt, ist nicht bekannt. Falls ja, braucht es einen externen Speicher.
- **Start der App auf Vercel:** Der MCP-Server braucht die ASGI-Lifespan-Ereignisse. Zeigt sich in Schritt 6.
