import json
import ipaddress
import socket
import os
import logging
from urllib.parse import urlsplit, urlunsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler
from typing import Any

from .base import ProviderAdapter, ProviderConnectionError, ProviderMetadata

logger = logging.getLogger(__name__)



class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        raise ProviderConnectionError("Provider redirects are not permitted.")


def validate_provider_url(url: str, *, allow_private: bool = False) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != "https" and not (allow_private and parsed.scheme == "http"):
        raise ValueError("Provider URL must use HTTPS.")
    if not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
        raise ValueError("Provider URL requires a host without credentials or fragments.")
    if parsed.port not in (None, 443) and not allow_private:
        raise ValueError("Provider URL must use the default HTTPS port.")
    if not allow_private:
        try:
            answers = socket.getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise ValueError("Provider hostname could not be resolved.") from exc
        if not answers:
            raise ValueError("Provider hostname could not be resolved.")
        for answer in answers:
            address = ipaddress.ip_address(answer[4][0].split("%")[0])
            if not address.is_global:
                raise ValueError("Provider URL resolves to a private or unsafe network address.")
    return url


class HttpJsonProvider(ProviderAdapter):
    """Generic adapter for endpoints already mapped to KisanMitra's canonical JSON schema.

    Vendor payloads require a provider-specific subclass/mapper; this class never
    guesses field meanings or units.
    """

    def __init__(self, source_type: str, provider_name: str, data_source: str, url: str, api_key: str = "", geographic_coverage: dict[str, Any] | None = None):
        self.allow_private = os.getenv('KISANMITRA_ALLOW_PRIVATE_PROVIDER_URLS', '').lower() == 'true'
        validate_provider_url(url, allow_private=self.allow_private)
        parsed_url = urlsplit(url)
        if parsed_url.scheme not in {"http", "https"} or not parsed_url.hostname:
            raise ValueError("Provider URL must use HTTP or HTTPS and include a hostname.")
        host = parsed_url.hostname
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        if parsed_url.port:
            host = f"{host}:{parsed_url.port}"
        safe_data_source = urlunsplit((parsed_url.scheme, host, parsed_url.path, "", ""))
        self.metadata = ProviderMetadata(
            source_type=source_type,
            provider_name=provider_name,
            data_source=safe_data_source,
            geographic_coverage=geographic_coverage,
        )
        self.url = url
        self.api_key = api_key

    def fetch_records(self, **query) -> list[dict[str, Any]]:
        payload = self._get_payload()
        if isinstance(payload, list):
            records = payload
        elif isinstance(payload, dict):
            records = next((payload[key] for key in ("observations", "items", "data") if isinstance(payload.get(key), list)), None)
        else:
            records = None
        if records is None or not all(isinstance(record, dict) for record in records):
            raise ProviderConnectionError("Provider JSON must be a list of observation objects or contain an observations/items/data list.")
        return records

    def test_connection(self) -> None:
        # Validate both reachability and the response envelope; this is a real GET,
        # but does not claim observation quality or persist any records.
        self.fetch_records()

    def _get_payload(self) -> Any:
        headers = {"Accept": "application/json", "User-Agent": "KisanMitra-AI/0.1"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        try:
            validate_provider_url(self.url, allow_private=self.allow_private)
        except ValueError as exc:
            raise ProviderConnectionError('Provider URL failed the network safety check.') from exc
        headers['Accept-Encoding'] = 'identity'
        request = Request(self.url, headers=headers)
        try:
            with build_opener(_NoRedirect).open(request, timeout=10) as response:
                raw_body = response.read(10 * 1024 * 1024 + 1)
                if len(raw_body) > 10 * 1024 * 1024:
                    raise ProviderConnectionError("Provider response exceeded the 10 MB limit.")
                payload = json.loads(raw_body)
        except ProviderConnectionError:
            raise
        except HTTPError as exc:
            logger.warning("Provider %s returned HTTP %s", self.metadata.provider_name, exc.code)
            raise ProviderConnectionError(f"Provider returned HTTP {exc.code}.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            logger.warning("Provider %s could not be reached (%s)", self.metadata.provider_name, type(exc).__name__)
            raise ProviderConnectionError("Provider could not be reached or timed out.") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            logger.warning("Provider %s returned invalid JSON", self.metadata.provider_name)
            raise ProviderConnectionError("Provider response was not valid JSON.") from exc

        return payload
