from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import hmac
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

try:
    import zxingcpp
    from PIL import Image, ImageOps, UnidentifiedImageError
except ImportError as exc:  # pragma: no cover - installation guidance
    missing_package = exc.name or "uma dependência"
    print(
        f"Dependência ausente ({missing_package}). Instale com: python -m pip install .",
        file=sys.stderr,
    )
    raise SystemExit(2) from exc


class AuthQRError(Exception):
    """Erro que pode ser mostrado diretamente na linha de comando."""


def _one_parameter(query: dict[str, list[str]], name: str) -> str | None:
    values = query.get(name)
    if not values:
        return None
    if len(values) != 1:
        raise AuthQRError(f"O QR code contém o parâmetro '{name}' mais de uma vez.")
    return values[0]


def parse_totp_uri(uri: str) -> tuple[bytes, str, int, int]:
    """Retorna (segredo, algoritmo, período) de uma URI otpauth TOTP."""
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

    # Segredos Base32 podem vir em maiúsculas ou minúsculas e sem '=' final.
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

    digits_text = _one_parameter(query, "digits") or "6"
    try:
        digits = int(digits_text)
    except ValueError as exc:
        raise AuthQRError("A quantidade de dígitos do código é inválida.") from exc
    if digits not in {6, 8}:
        raise AuthQRError("A quantidade de dígitos precisa ser 6 ou 8.")

    period_text = _one_parameter(query, "period") or "30"
    try:
        period = int(period_text)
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


def _decode_qr_codes(image_path: Path) -> list[str]:
    try:
        with Image.open(image_path) as source:
            image = ImageOps.exif_transpose(source).copy()
    except FileNotFoundError as exc:
        raise AuthQRError(f"Arquivo não encontrado: {image_path}") from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise AuthQRError("Não consegui abrir a imagem. Use um arquivo PNG ou JPEG válido.") from exc

    try:
        barcodes = zxingcpp.read_barcodes(
            image,
            formats=zxingcpp.BarcodeFormat.QRCode,
        )
    except Exception as exc:
        raise AuthQRError("Não consegui ler o QR code desta imagem.") from exc
    return [barcode.text for barcode in barcodes if barcode.text]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="authqr",
        description="Lê um QR code otpauth TOTP de uma imagem e mostra o código atual.",
    )
    parser.add_argument("imagem", type=Path, help="arquivo PNG/JPEG com o QR code")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        qr_codes = _decode_qr_codes(args.imagem)
        if not qr_codes:
            raise AuthQRError("Nenhum QR code foi encontrado na imagem.")
        if len(qr_codes) > 1:
            raise AuthQRError(
                f"Encontrei {len(qr_codes)} QR codes; recorte a imagem para deixar apenas um."
            )
        uri = qr_codes[0]

        secret, algorithm, period, digits = parse_totp_uri(uri)
        code, remaining = generate_totp(secret, algorithm, period, digits)
        print(code)
        print(f"Válido por mais {remaining} s", file=sys.stderr)
        return 0
    except AuthQRError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
