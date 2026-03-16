import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from ingestion.signer import (
    ACCESS_KEY_HEADER,
    ACCESS_SIG_HEADER,
    ACCESS_TS_HEADER,
    KalshiRSASigner,
    build_message_to_sign,
)


def test_kalshi_rsa_signer(tmp_path) -> None:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pem_path = tmp_path / "key.pem"
    pem_path.write_bytes(pem)

    signer = KalshiRSASigner(api_key="test", private_key_pem_path=str(pem_path), clock=lambda: 1700000000)
    headers = signer.sign_headers("GET", "/trade-api/v2/markets", b"")

    assert ACCESS_KEY_HEADER in headers
    assert ACCESS_TS_HEADER in headers
    assert ACCESS_SIG_HEADER in headers

    signature = headers[ACCESS_SIG_HEADER]
    assert signature
    base64.b64decode(signature)

    msg = build_message_to_sign("1700000000", "GET", "/trade-api/v2/markets", b"")
    assert msg == b"1700000000GET/trade-api/v2/markets"
