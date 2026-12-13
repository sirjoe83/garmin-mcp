"""MCP-Server für die Garmin Connect Personal API (nur lesend).

Nutzt den offiziellen Client `garmin-connect-personal-api-python` von Garmin.
Der Personal-API-Key wird aus GARMIN_PERSONAL_API_KEY oder der Datei
~/.config/garmin/connect-personal-api-key gelesen.
"""

from __future__ import annotations

import json
import logging
import sys
import threading
from datetime import date, timedelta
from typing import Any

# Systemzertifikate nutzen (Windows-Zertifikatsspeicher / macOS-Schlüsselbund).
# Nötig, wenn Antivirus oder Firmen-Proxy TLS-Verbindungen inspizieren: deren Root-Zertifikat
# kennt das Betriebssystem, aber nicht das von `requests` mitgelieferte certifi-Paket.
# Muss vor dem Import des Garmin-Clients (und damit von requests/urllib3) passieren.
try:
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass  # ohne truststore gilt das certifi-Paket von requests

from garmin_personal_api import (
    GarminPersonalApiClient,
    GarminPersonalApiError,
    HttpError,
    PersonalApiAuthenticator,
    resolve_api_key,
)
try:  # mcp >= 2.0: FastMCP wurde in MCPServer umbenannt
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

# stdio-Server: stdout gehört dem MCP-Protokoll, Logs müssen nach stderr.
logging.basicConfig(stream=sys.stderr, level=logging.WARNING)

mcp = _Server("garmin")

MAX_CHARS = 20_000  # grobe Obergrenze pro Antwort, damit der Kontext nicht explodiert
MAX_LIST_ITEMS = 60  # längere Listen (z. B. Herzfrequenz im Minutentakt) werden ausgedünnt


# --------------------------------------------------------------------------- #
# Authentifizierung: API-Key -> Bearer-Token (24 h gültig, kein Refresh-Token)
# --------------------------------------------------------------------------- #
_lock = threading.Lock()
_auth = PersonalApiAuthenticator()
_client: GarminPersonalApiClient | None = None


def _get_client(force_refresh: bool = False) -> GarminPersonalApiClient:
    """Liefert einen Client mit gültigem Token. Der Authenticator cached das Token
    auf Disk und holt ein neues, wenn weniger als 1 h Restlaufzeit bleibt."""
    global _client
    with _lock:
        token = _auth.obtain_token(resolve_api_key(), force_refresh=force_refresh)
        if _client is None:
            _client = GarminPersonalApiClient(token.access_token)
        else:
            _client.update_bearer_token(token.access_token)
        return _client


def _call(fn_name: str, *args: Any, **kwargs: Any) -> Any:
    """Ruft eine Client-Methode auf; bei 401 einmal Token erneuern und wiederholen."""
    try:
        return getattr(_get_client(), fn_name)(*args, **kwargs)
    except HttpError as e:
        if e.status_code == 401:
            return getattr(_get_client(force_refresh=True), fn_name)(*args, **kwargs)
        raise


# --------------------------------------------------------------------------- #
# Hilfsfunktionen
# --------------------------------------------------------------------------- #
def _d(value: str) -> str:
    """Akzeptiert YYYY-MM-DD sowie 'today' / 'yesterday' und validiert das Format."""
    v = value.strip().lower()
    if v == "today":
        return date.today().isoformat()
    if v == "yesterday":
        return (date.today() - timedelta(days=1)).isoformat()
    try:
        return date.fromisoformat(v).isoformat()
    except ValueError:
        raise ValueError(f"Ungültiges Datum '{value}'. Erwartet: YYYY-MM-DD, 'today' oder 'yesterday'.")


def _thin(obj: Any) -> Any:
    """Dünnt lange Listen gleichmässig aus, damit Rohdaten den Kontext nicht sprengen."""
    if isinstance(obj, list):
        if len(obj) > MAX_LIST_ITEMS:
            step = len(obj) / MAX_LIST_ITEMS
            sample = [_thin(obj[int(i * step)]) for i in range(MAX_LIST_ITEMS)]
            return {
                "_hinweis": f"Liste von {len(obj)} auf {MAX_LIST_ITEMS} Einträge ausgedünnt. "
                "Für alle Werte full=true verwenden.",
                "eintraege": sample,
            }
        return [_thin(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _thin(v) for k, v in obj.items()}
    return obj


def _out(data: Any, full: bool) -> str:
    """Serialisiert das Ergebnis; ohne full=true wird ausgedünnt und begrenzt."""
    if data is None:
        return "Keine Daten für diese Anfrage."
    if not full:
        data = _thin(data)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if not full and len(text) > MAX_CHARS:
        text = (
            text[:MAX_CHARS]
            + f"\n…[gekürzt: {len(text)} Zeichen insgesamt. Kleineren Zeitraum wählen oder full=true.]"
        )
    return text


def _run(fn_name: str, full: bool, *args: Any, **kwargs: Any) -> str:
    try:
        return _out(_call(fn_name, *args, **kwargs), full)
    except HttpError as e:
        return f"Garmin-API-Fehler {e.status_code} bei {e.method} {e.url}: {e.response_text[:500]}"
    except (GarminPersonalApiError, ValueError, OSError) as e:
        return f"Fehler: {e}"


# --------------------------------------------------------------------------- #
# Tools – alle nur lesend. Datumsangaben: YYYY-MM-DD, 'today' oder 'yesterday'.
# --------------------------------------------------------------------------- #
@mcp.tool()
def get_profile_settings(full: bool = False) -> str:
    """Profil-Einstellungen des Garmin-Kontos (Einheiten, Zeitzone usw.)."""
    return _run("get_user_profile_settings", full)


@mcp.tool()
def get_daily_summaries(start_date: str, end_date: str, full: bool = False) -> str:
    """Tagesübersichten (Schritte, Kalorien, Distanz, Intensitätsminuten u. a.) für einen Zeitraum.
    Guter Startpunkt für 'Wie war meine Woche?'."""
    return _run("get_daily_summaries", full, _d(start_date), _d(end_date))


@mcp.tool()
def get_sleep(date: str = "today", full: bool = False) -> str:
    """Detaillierte Schlafdaten für einen Tag (Phasen, Score, Dauer)."""
    return _run("get_daily_sleep", full, _d(date))


@mcp.tool()
def get_sleep_summaries(start_date: str, end_date: str, full: bool = False) -> str:
    """Schlaf-Kurzübersicht für einen Zeitraum (für Trends besser als get_sleep)."""
    return _run("get_daily_sleep_summaries", full, _d(start_date), _d(end_date))


@mcp.tool()
def get_heart_rate(date: str = "today", full: bool = False) -> str:
    """Herzfrequenz eines Tages (Ruhepuls, Min/Max, Verlauf). Der Verlauf wird ohne full=true ausgedünnt."""
    return _run("get_daily_heart_rate", full, _d(date))


@mcp.tool()
def get_heart_rate_zones(full: bool = False) -> str:
    """Persönliche Herzfrequenz-Zonen."""
    return _run("get_heart_rate_zones", full)


@mcp.tool()
def get_hrv(date: str = "today", full: bool = False) -> str:
    """Herzfrequenzvariabilität (HRV) für einen Tag."""
    return _run("get_daily_hrv", full, _d(date))


@mcp.tool()
def get_hrv_summaries(start_date: str, end_date: str, full: bool = False) -> str:
    """HRV-Tageswerte für einen Zeitraum (Trend)."""
    return _run("get_daily_hrv_summaries", full, _d(start_date), _d(end_date))


@mcp.tool()
def get_body_battery(start_date: str, end_date: str, full: bool = False) -> str:
    """Body Battery für einen Zeitraum."""
    return _run("get_daily_body_battery", full, _d(start_date), _d(end_date))


@mcp.tool()
def get_stress(start_date: str, end_date: str, full: bool = False) -> str:
    """Tägliche Stresswerte für einen Zeitraum."""
    return _run("get_daily_stress", full, _d(start_date), _d(end_date))


@mcp.tool()
def get_steps(start_date: str, end_date: str, full: bool = False) -> str:
    """Tägliche Schritte für einen Zeitraum."""
    return _run("get_daily_steps", full, _d(start_date), _d(end_date))


@mcp.tool()
def get_hydration(start_date: str, end_date: str, full: bool = False) -> str:
    """Tägliche Flüssigkeitsaufnahme für einen Zeitraum."""
    return _run("get_daily_hydration", full, _d(start_date), _d(end_date))


@mcp.tool()
def get_spo2(date: str = "today", full: bool = False) -> str:
    """Blutsauerstoff (SpO2) / Höhenakklimatisierung für einen Tag."""
    return _run("get_daily_spo2", full, _d(date))


@mcp.tool()
def get_fitness_age(date: str = "today", full: bool = False) -> str:
    """Fitnessalter für einen Tag."""
    return _run("get_fitness_age", full, _d(date))


@mcp.tool()
def get_weight(start_date: str, end_date: str, full: bool = False) -> str:
    """Gewichtsmessungen (inkl. Körperzusammensetzung, falls vorhanden) für einen Zeitraum."""
    return _run("get_weight_measurements", full, _d(start_date), _d(end_date))


@mcp.tool()
def get_weight_goals(start_date: str, end_date: str, full: bool = False) -> str:
    """Effektive Gewichtsziele für einen Zeitraum."""
    return _run("get_effective_weight_goals", full, _d(start_date), _d(end_date))


@mcp.tool()
def get_food_logs(date: str = "today", full: bool = False) -> str:
    """Ernährungs-Logbuch eines Tages."""
    return _run("get_daily_food_logs", full, _d(date))


@mcp.tool()
def search_activities(
    start_date: str | None = None,
    end_date: str | None = None,
    activity_type: str | None = None,
    start: int = 0,
    limit: int = 20,
    full: bool = False,
) -> str:
    """Aktivitäten suchen (Läufe, Rad, Krafttraining …), neueste zuerst.
    Optional nach Zeitraum und Aktivitätstyp filtern; start/limit dienen der Seitenweiterschaltung."""
    return _run(
        "search_activities",
        full,
        start=start,
        limit=max(1, min(limit, 100)),
        start_date=_d(start_date) if start_date else None,
        end_date=_d(end_date) if end_date else None,
        activity_type=activity_type,
    )


@mcp.tool()
def get_activity(activity_id: int, full: bool = False) -> str:
    """Details einer einzelnen Aktivität (ID aus search_activities)."""
    return _run("get_activity", full, activity_id)


@mcp.tool()
def get_activity_workouts(activity_id: int, full: bool = False) -> str:
    """Workout-Struktur einer Aktivität (z. B. Intervalle, Sätze)."""
    return _run("get_activity_workouts", full, activity_id)


@mcp.tool()
def get_wellness_activity_summaries(start_date: str, end_date: str, full: bool = False) -> str:
    """Zusammenfassung der Wellness-Aktivitäten (z. B. Gehen, Alltagsbewegung) für einen Zeitraum."""
    return _run("get_wellness_activity_summaries", full, _d(start_date), _d(end_date))


@mcp.tool()
def get_menstrual_cycle_summary(date: str = "today", full: bool = False) -> str:
    """Zyklus-Zusammenfassung für ein Datum (Women's Health)."""
    return _run("get_menstrual_cycle_summary", full, _d(date))


if __name__ == "__main__":
    mcp.run()  # stdio
