"""Provider URL safety regression tests; no outbound internet required."""
import socket
from unittest.mock import patch

import pytest

from app.providers.http_json import validate_provider_url


def _result(ip):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))]


@pytest.mark.parametrize("url", [
    "http://example.org/data", "https://user:password@example.org/data",
    "file:///etc/passwd", "https://example.org/feed#fragment",
    "https://example.org:8443/feed",
])
def test_rejects_unsafe_url_formats(url):
    with pytest.raises(ValueError):
        validate_provider_url(url)


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.5", "169.254.169.254", "192.168.0.1", "0.0.0.0"])
def test_rejects_private_dns_answers(ip):
    with patch("socket.getaddrinfo", return_value=_result(ip)):
        with pytest.raises(ValueError, match="unsafe"):
            validate_provider_url("https://weather.example.org/feed")


def test_accepts_public_https_endpoint():
    with patch("socket.getaddrinfo", return_value=_result("8.8.8.8")):
        assert validate_provider_url("https://weather.example.org/feed") == "https://weather.example.org/feed"


def test_development_override_is_explicit():
    assert validate_provider_url("http://127.0.0.1:9000/feed", allow_private=True)
