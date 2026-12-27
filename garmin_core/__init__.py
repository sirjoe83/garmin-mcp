"""Gemeinsamer Kern des Garmin-MCP-Servers (nur lesend)."""

# Systemzertifikate nutzen (Windows-Zertifikatsspeicher / macOS-Schlüsselbund).
# Nötig, wenn Antivirus oder Firmen-Proxy TLS-Verbindungen inspizieren: deren Root-Zertifikat
# kennt das Betriebssystem, aber nicht das von `requests` mitgelieferte certifi-Paket.
# Muss vor dem Import des Garmin-Clients (und damit von requests/urllib3) passieren.
try:
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass  # ohne truststore gilt das certifi-Paket von requests

from .tools import mcp  # noqa: E402

__all__ = ["mcp"]
