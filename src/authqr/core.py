from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import time
from urllib.parse import parse_qs, urlsplit

import zxingcpp
from PIL import Image, ImageOps, UnidentifiedImageError


class AuthQRError(Exception):
    """Erro que pode ser mostrado diretamente ao usuário."""


def _one_parameter(query: dict[str, list[str]], name: str) -> str | None:
    values = query.get(name)
    if not values:
        return None
    if len(values) != 1:
        raise AuthQRError(f"O QR code contém o parâmetro '{name}' mais de uma vez.")
    return values[0]


def parse_totp_uri(uri: str) -> tuple[bytes, str, int, int]:
    """Retorna (segredo, algoritmo, período, dígitos) de uma URI TOTP."""
    parsed = urlsplit(uri.strip())
    if parsed.scheme.lower() != "otpauth":
        raise AuthQRError("O QR code não contém uma URI otpauth compatível.")
    if parsed.netloc.lower() != "totp":
        if parsed.netloc.lower() == "hotp":
            raise AuthQRError("Este QR code é HOTP; esta versão aceita códigos TOTP.")
        raise AuthQRError("Tipo de URI otpauth desconhecido; esperado 'totp'.")

    query = parse_qs(parsed.query, keep_blank_values=True)
    secret_text = _one_parameter(query, "secret")
    if not secret_text:
        raise AuthQRError("Não encontrei o segredo 'secret' no QR code.")

    normalized_secret = "".join(secret_text.split()).upper().rstrip("=")
    normalized_secret += "=" * ((-len(normalized_secret)) % 8)
    try:
        secret = base64.b32decode(normalized_secret, casefold=True)
    except (binascii.Error, ValueError) as exc:
        raise AuthQRError("O segredo do QR code não é um valor Base32 válido.") from exc
    if not secret:
        raise AuthQRError("O segredo do QR code está vazio.")

    algorithm = (_one_parameter(query, "algorithm") or "SHA1").upper()
    if algorithm not in {"SHA1", "SHA256", "SHA512"}:
        raise AuthQRError("O algoritmo precisa ser SHA1, SHA256 ou SHA512.")

    try:
        digits = int(_one_parameter(query, "digits") or "6")
    except ValueError as exc:
        raise AuthQRError("A quantidade de dígitos do código é inválida.") from exc
    if digits not in {6, 8}:
        raise AuthQRError("A quantidade de dígitos precisa ser 6 ou 8.")

    try:
        period = int(_one_parameter(query, "period") or "30")
    except ValueError as exc:
        raise AuthQRError("O período TOTP é inválido.") from exc
    if period <= 0:
        raise AuthQRError("O período TOTP precisa ser maior que zero.")

    return secret, algorithm, period, digits


def generate_totp(
    secret: bytes,
    algorithm: str = "SHA1",
    period: int = 30,
    digits: int = 6,
    timestamp: float | None = None,
) -> tuple[str, int]:
    """Gera o TOTP e retorna (código, segundos restantes)."""
    now = time.time() if timestamp is None else timestamp
    counter = int(now // period)
    message = counter.to_bytes(8, byteorder="big", signed=False)
    digest = hmac.new(secret, message, getattr(hashlib, algorithm.lower())).digest()
    offset = digest[-1] & 0x0F
    truncated = int.from_bytes(digest[offset : offset + 4], byteorder="big") & 0x7FFFFFFF
    code = str(truncated % (10**digits)).zfill(digits)
    remaining = period - (int(now) % period)
    return code, remaining


def decode_qr_image(image: Image.Image) -> list[str]:
    """Decodifica QR codes de uma imagem já aberta."""
    try:
        barcodes = zxingcpp.read_barcodes(
            ImageOps.exif_transpose(image),
            formats=zxingcpp.BarcodeFormat.QRCode,
        )
    except Exception as exc:
        raise AuthQRError("Não consegui ler o QR code desta imagem.") from exc
    return [barcode.text for barcode in barcodes if barcode.text]


def decode_qr_bytes(data: bytes) -> list[str]:
    """Abre e decodifica uma imagem PNG/JPEG em memória."""
    import io

    try:
        with Image.open(io.BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source).copy()
    except (UnidentifiedImageError, OSError) as exc:
        raise AuthQRError("Não consegui abrir a imagem capturada.") from exc
    return decode_qr_image(image)
