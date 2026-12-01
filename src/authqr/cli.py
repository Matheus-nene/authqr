from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from .core import AuthQRError, decode_qr_image, generate_totp, parse_totp_uri


def _decode_qr_codes(image_path: Path) -> list[str]:
    try:
        with Image.open(image_path) as source:
            image = ImageOps.exif_transpose(source).copy()
    except FileNotFoundError as exc:
        raise AuthQRError(f"Arquivo não encontrado: {image_path}") from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise AuthQRError("Não consegui abrir a imagem. Use um arquivo PNG ou JPEG válido.") from exc
    return decode_qr_image(image)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="authqr-cli",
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
        secret, algorithm, period, digits = parse_totp_uri(qr_codes[0])
        code, remaining = generate_totp(secret, algorithm, period, digits)
        print(code)
        print(f"Válido por mais {remaining} s", file=sys.stderr)
        return 0
    except AuthQRError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
