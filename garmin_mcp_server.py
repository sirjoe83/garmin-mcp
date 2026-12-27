"""MCP-Server für die Garmin Connect Personal API (nur lesend), lokale Variante über stdio.

Nutzt den offiziellen Client `garmin-connect-personal-api-python` von Garmin.
Der Personal-API-Key wird aus GARMIN_PERSONAL_API_KEY oder der Datei
~/.config/garmin/connect-personal-api-key gelesen.
"""

from garmin_core import mcp

if __name__ == "__main__":
    mcp.run()  # stdio
