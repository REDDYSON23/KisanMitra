from app.providers.http_json import HttpJsonProvider


class NWPProvider(HttpJsonProvider):
    """Adapter slot for gridded NWP data after explicit canonical mapping."""

