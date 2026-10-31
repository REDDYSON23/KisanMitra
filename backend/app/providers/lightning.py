from app.providers.http_json import HttpJsonProvider


class LightningProvider(HttpJsonProvider):
    """Adapter slot for observed lightning events; never represents risk as a flash."""

