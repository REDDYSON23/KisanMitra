from app.providers.http_json import HttpJsonProvider


class WeatherProvider(HttpJsonProvider):
    """Adapter slot for surface weather; concrete vendor mapping is configured separately."""

