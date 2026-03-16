from typing import Any, Dict, List

from kalshi_tools.public_client import KalshiPublicClient


class DummyResponse:
    def __init__(self, payload: Dict[str, Any], status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code
        self.headers = {}
        self.text = ""

    def json(self) -> Dict[str, Any]:
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError("HTTP error")


class DummySession:
    def __init__(self, responses: List[Dict[str, Any]]) -> None:
        self._responses = responses
        self.headers = {}
        self.calls = 0

    def request(self, method: str, url: str, params: Dict[str, Any], timeout: float) -> DummyResponse:
        payload = self._responses[self.calls]
        self.calls += 1
        return DummyResponse(payload)


def test_iter_markets_pagination() -> None:
    responses = [
        {"markets": [{"ticker": "A"}, {"ticker": "B"}], "cursor": "next"},
        {"markets": [{"ticker": "C"}], "cursor": None},
    ]
    session = DummySession(responses)
    client = KalshiPublicClient(session=session)
    tickers = [m["ticker"] for m in client.iter_markets()]
    assert tickers == ["A", "B", "C"]
