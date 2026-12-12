"""LAN pairing and a local HTTPS certificate for browser camera access."""

import base64
from datetime import datetime, timedelta, timezone
from io import BytesIO
from ipaddress import IPv4Address
import ssl

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
import qrcode

from .paths import VAR


def name(common_name):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])


def key_bytes(key):
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def certificate(subject, issuer, key, days):
    now = datetime.now(timezone.utc)
    return (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=days)))


def configure_tls(address, http_port):
    address = IPv4Address(address)
    ca_pem = VAR / "ca.pem"
    ca_key_file = VAR / "ca-key.pem"
    if ca_pem.exists() and ca_key_file.exists():
        ca = x509.load_pem_x509_certificate(ca_pem.read_bytes())
        ca_key = serialization.load_pem_private_key(ca_key_file.read_bytes(), password=None)
    else:
        ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = name("PumpInspect Local CA")
        ca = (certificate(subject, subject, ca_key, 365)
              .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
              .add_extension(x509.KeyUsage(True, False, False, False, False, True, True, False, False), critical=True)
              .sign(ca_key, hashes.SHA256()))
        ca_key_file.write_bytes(key_bytes(ca_key))
        ca_pem.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    (VAR / "pumpinspect-ca.cer").write_bytes(ca.public_bytes(serialization.Encoding.DER))

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    cert = (certificate(name("PumpInspect LAN"), ca.subject, key, 90)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(address)]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(ca_key, hashes.SHA256()))
    (VAR / "lan.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (VAR / "lan-key.pem").write_bytes(key_bytes(key))
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(VAR / "lan.pem", VAR / "lan-key.pem")

    url = f"https://{address}:8443/login"
    image = BytesIO()
    qrcode.make(url).save(image, format="PNG")
    qr = base64.b64encode(image.getvalue()).decode("ascii")
    phone_page = f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>PumpInspect — подключение телефона</title><link rel="stylesheet" href="/dashboard.css"></head>
<body><main class="shell dashboard"><a class="wordmark" href="/">PumpInspect</a>
<h1>Подключение телефона</h1>
<p>Подключите телефон к той же Wi-Fi сети, что и компьютер.</p>
<ol><li><a href="/pumpinspect-ca.cer" download>Скачайте сертификат стенда</a> и перенесите его на телефон.</li>
<li>Установите сертификат как доверенный для локального стенда.</li>
<li>Отсканируйте QR-код и войдите в кабинет.</li></ol>
<img width="200" height="200" alt="QR-ссылка для входа" src="data:image/png;base64,{qr}">
<p><a class="link-button" href="{url}">{url}</a></p>
<p>HTTP на 127.0.0.1:{http_port} доступен на компьютере. Мобильное подключение использует HTTPS на порту 8443.</p>
</main></body></html>"""
    (VAR / "phone.html").write_text(phone_page, encoding="utf-8")
    return tls
