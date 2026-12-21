"""Linux server credentials using ScreenWeave's four-line pairing format.

Calling these helpers does not start a network listener. The private key and
pairing secret are stored in a user-only directory.
"""
import base64
import datetime
import ipaddress
import os
import secrets
import ssl
import tempfile
from pathlib import Path


def _write_once(path, data):
    fd, temporary = tempfile.mkstemp(prefix=".screenweave-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            pass
    finally:
        os.unlink(temporary)


def ensure_identity(directory):
    """Create stable TLS credentials if absent and return their paths."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Sunucu kimlik klasörü geçersiz")
    if os.name == "posix":
        os.chmod(directory, 0o700)
    bundle, token = directory / "server.pem", directory / "token.bin"
    if not bundle.exists():
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "ScreenWeave")])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - datetime.timedelta(days=1))
                .not_valid_after(now + datetime.timedelta(days=365 * 5))
                .sign(key, hashes.SHA256()))
        raw = cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption())
        _write_once(bundle, raw)
    if not token.exists():
        _write_once(token, secrets.token_bytes(32))
    if bundle.is_symlink() or token.is_symlink():
        raise ValueError("Sunucu kimlik dosyası sembolik bağlantı olamaz")
    if os.name == "posix":
        os.chmod(bundle, 0o600)
        os.chmod(token, 0o600)
    if len(token.read_bytes()) != 32:
        raise ValueError("Sunucu eşleştirme anahtarı geçersiz")
    return bundle, token


def pairing_text(directory, address, port=47831):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    ip = ipaddress.ip_address(address)
    if ip.version != 4 or ip.is_unspecified or not 1 <= int(port) <= 65535:
        raise ValueError("Sunucu adresi veya portu geçersiz")
    bundle, token = ensure_identity(directory)
    cert = x509.load_pem_x509_certificate(bundle.read_bytes())
    pin = cert.fingerprint(hashes.SHA256())
    return "{}\n{}\n{}\n{}\n".format(ip, int(port), base64.b64encode(pin).decode("ascii"),
                                        base64.b64encode(token.read_bytes()).decode("ascii"))


def server_context(directory):
    bundle, _ = ensure_identity(directory)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(str(bundle))
    return context
