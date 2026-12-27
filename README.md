# Garmin MCP-Server

**Nur lesender** MCP-Server für die [Garmin Connect Personal API](https://developer.garmin.com/gc-developer-program/personal/personal-faq/).
Er nutzt den offiziellen Garmin-Client (`garmin-connect-personal-api-python`) und stellt deine Daten als Tools für Claude bereit.

Es gibt zwei Varianten mit denselben Tools:

| Variante | Einstieg | Wofür |
| --- | --- | --- |
| Lokal (stdio) | `garmin_mcp_server.py` | Claude Desktop und Claude Code auf deinem Rechner |
| Remote (HTTPS, Vercel) | `asgi.py` | zusätzlich claude.ai und Handy, ohne laufenden Rechner |

Die gemeinsame Logik liegt in `garmin_core/`.

## Lokaler Server

### Einrichtung

1. **Python 3.12+** und eine virtuelle Umgebung:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate        # macOS/Linux
   .\.venv\Scripts\Activate.ps1     # Windows (PowerShell)
   pip install -r requirements.txt
   ```

2. **Personal API Key** erstellen: <https://connect.garmin.com/app/settings/personalApiToken>
   Der Key wird nur einmal angezeigt und läuft je nach Wahl nach 30/90/180 Tagen oder 1 Jahr ab.
   Ca. eine Woche vorher schickt Garmin eine E-Mail. Danach einen neuen Key erstellen und ersetzen.

3. **Key ablegen** (eine der beiden Varianten):

   - Datei `~/.config/garmin/connect-personal-api-key` (nur der Key, Rechte `chmod 600`), oder
   - Umgebungsvariable `GARMIN_PERSONAL_API_KEY` in der MCP-Konfiguration (siehe unten).

   Den Key nie in Code oder Git-Repo ablegen.

### In Claude Desktop einbinden

In `claude_desktop_config.json` (Einstellungen → Entwickler → Konfiguration bearbeiten):

```json
{
  "mcpServers": {
    "garmin": {
      "command": "/ABSOLUTER/PFAD/.venv/bin/python",
      "args": ["/ABSOLUTER/PFAD/garmin_mcp_server.py"],
      "env": { "GARMIN_PERSONAL_API_KEY": "dein-key" }
    }
  }
}
```

Die `env`-Zeile kannst du weglassen, wenn du die Key-Datei benutzt. Danach Claude Desktop neu starten.

Für Claude Code:

```bash
claude mcp add garmin -- /ABSOLUTER/PFAD/.venv/bin/python /ABSOLUTER/PFAD/garmin_mcp_server.py
```

## Remote-Server auf Vercel

Nur für den eigenen Gebrauch: Jede Anfrage braucht den Header `Authorization: Bearer <MCP_AUTH_TOKEN>`,
sonst antwortet der Server mit 401. Wer das Token kennt, kann alle deine Garmin-Daten lesen.

### Deployen

1. Ein Token erzeugen und im Passwortmanager speichern:

   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

2. Auf vercel.com das GitHub-Repo importieren. Framework und Region stehen in `vercel.json`.
3. Vor dem ersten Deploy diese Environment-Variablen für **Production** setzen:

   | Variable | Wert | Sensitive |
   | --- | --- | --- |
   | `GARMIN_PERSONAL_API_KEY` | dein Garmin-Key | ja |
   | `MCP_AUTH_TOKEN` | das Token aus Schritt 1 (mind. 32 Zeichen) | ja |
   | `GARMIN_TOKEN_CACHE_FILE` | `/tmp/garmin-token.json` (auf Vercel ist nur `/tmp` beschreibbar) | nein |
   | `GARMIN_TIMEZONE` | z. B. `Europe/Zurich` (Vercel läuft in UTC) | nein |

4. Deployen. Danach deployt jeder Push auf `main` automatisch.

### In Claude einbinden

- **claude.ai** (gilt auch für Desktop- und Handy-App): Einstellungen → Connectors → Custom Connector,
  URL `https://<projekt>.vercel.app/mcp`, ohne OAuth, Request-Header `Authorization` mit dem Wert `Bearer <token>`.
  Die Anmeldung lässt sich nachträglich nicht ändern; dafür den Connector neu anlegen.
- **Claude Code:**

  ```bash
  claude mcp add --transport http garmin-remote https://<projekt>.vercel.app/mcp --header "Authorization: Bearer <token>"
  ```

### Wartung und Sicherheit

- **Garmin-Key läuft ab:** neuen Key in Vercel eintragen und neu deployen.
- **MCP-Token wechseln:** neu erzeugen, in Vercel ersetzen, neu deployen, Connector in Claude neu anlegen.
- **Konten schützen:** Wer auf `main` pushen oder in Vercel deployen kann, kommt an die Secrets.
  Deshalb bei GitHub und Vercel die Zwei-Faktor-Authentisierung aktivieren.
- **Token-Cache:** Jede neue Instanz holt ein eigenes Garmin-Token. Ob Garmin das begrenzt, ist nicht bekannt.

## Tools

| Bereich | Tools |
| --- | --- |
| Überblick | `get_daily_summaries`, `get_profile_settings` |
| Schlaf | `get_sleep`, `get_sleep_summaries` |
| Herz | `get_heart_rate`, `get_heart_rate_zones`, `get_hrv`, `get_hrv_summaries`, `get_spo2` |
| Belastung/Erholung | `get_body_battery`, `get_stress` |
| Bewegung | `get_steps`, `get_wellness_activity_summaries`, `get_fitness_age` |
| Aktivitäten | `search_activities`, `get_activity`, `get_activity_workouts` |
| Körper/Ernährung | `get_weight`, `get_weight_goals`, `get_food_logs`, `get_hydration` |
| Women's Health | `get_menstrual_cycle_summary` |

Datumsangaben: `YYYY-MM-DD`, `today` oder `yesterday`.

## Verhalten

- **Token:** Der Key wird gegen ein 24 h gültiges Bearer-Token getauscht. Der Client cached es unter
  `~/.config/garmin/connect-personal-api-bearer-token.json` und erneuert es automatisch. Bei einem 401
  wird einmal ein neues Token geholt und der Aufruf wiederholt.
- **Antwortgrösse:** Lange Listen (z. B. Herzfrequenz im Minutentakt) werden auf 60 Einträge ausgedünnt und
  Antworten auf ca. 20 000 Zeichen begrenzt. Mit `full=true` bekommt Claude die Rohdaten.
- **Fehler** (abgelaufener Key, ungültiges Datum, API-Fehler) kommen als lesbarer Text zurück, nicht als Absturz.

## Tests

```bash
python -m unittest discover -s tests -t .
```

## Fehlerbehebung

- **`unable to get local issuer certificate` / SSL-Fehler:** Meist inspiziert ein Antivirenprogramm oder
  Firmen-Proxy die TLS-Verbindung. Der Server nutzt deshalb über `truststore` den Zertifikatsspeicher des
  Betriebssystems (`pip install -r requirements.txt` installiert ihn). Hilft das nicht, exportiere das
  Root-Zertifikat der Inspektion als `.pem` und setze in der `env`-Sektion der Claude-Konfiguration
  `"REQUESTS_CA_BUNDLE": "C:/Pfad/zum/zertifikat.pem"`.
- **Änderungen am Server:** Nach jeder Änderung an `garmin_mcp_server.py` oder `garmin_core/` Claude Desktop über das Symbol im
  Infobereich vollständig beenden und neu starten.
- **Remote-Server antwortet mit 401:** Token in Claude und `MCP_AUTH_TOKEN` in Vercel stimmen nicht überein,
  oder die Variable fehlt bzw. ist zu kurz (siehe Vercel-Logs).
- **Log:** Windows `%APPDATA%\Claude\logs\mcp-server-garmin.log`, macOS `~/Library/Logs/Claude/mcp-server-garmin.log`.

## Nicht enthalten

- `download_activity` (ZIP-Datei mit FIT-Daten) – passt nicht gut in eine Textantwort.
- `get_menstrual_cycle_day_view` und `get_daily_body_battery` mit `chunks` – bei Bedarf leicht ergänzbar.
- Die Endpoints `/usersummary-service/usersummary/daily` und `/weight-service/weight/all/...` aus der Swagger-Liste
  haben im offiziellen Client keinen Wrapper. Sie liessen sich über `client.get(path, params=...)` ergänzen,
  sobald ihre Parameter bekannt sind.
