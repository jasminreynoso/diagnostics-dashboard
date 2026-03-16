from typing import Dict

import requests

from ingestion.kalshi_client import KalshiClient
from ingestion.signer import ACCESS_KEY_HEADER, ACCESS_SIG_HEADER, ACCESS_TS_HEADER


class DummySigner:
    def sign_headers(self, method: str, path_with_query: str, body_bytes: bytes) -> Dict[str, str]:
        return {
            ACCESS_KEY_HEADER: "key",
            ACCESS_TS_HEADER: "123",
            ACCESS_SIG_HEADER: "sig",
        }


def test_kalshi_client_uses_signer(monkeypatch) -> None:
    client = KalshiClient(
        base_url="https://api.example.com",
        api_key="key",
        private_key_path="/tmp/unused",
        signer=DummySigner(),
    )

    captured = {}

    def fake_send(prepared: requests.PreparedRequest, timeout=None):
        captured["headers"] = prepared.headers
        response = requests.Response()
        response.status_code = 200
        response._content = b"{}"
        return response

    monkeypatch.setattr(client.session, "send", fake_send)

    result = client.get_markets(status="open")
    assert result == {}
    headers = captured["headers"]
    assert ACCESS_KEY_HEADER in headers
    assert ACCESS_TS_HEADER in headers
    assert ACCESS_SIG_HEADER in headers
