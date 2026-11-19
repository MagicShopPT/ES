import re
from pathlib import Path
from uuid import uuid4

from flask import current_app
from PIL import Image, ImageOps

from .validation import ValidationError

FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}


def is_upload(name):
    return isinstance(name, str) and re.fullmatch(r"[0-9a-f]{32}\.webp", name) is not None


def save_upload(upload):
    suffix = Path(upload.filename).suffix.lower()
    if suffix not in FORMATS:
        raise ValidationError("Escolha uma imagem JPEG, PNG ou WebP.", "imagem")

    filename = f"{uuid4().hex}.webp"
    folder = Path(current_app.config["UPLOAD_FOLDER"])
    target = folder / filename
    try:
        with Image.open(upload.stream, formats=tuple(set(FORMATS.values()))) as original:
            if original.format != FORMATS[suffix] or getattr(original, "n_frames", 1) != 1:
                raise ValidationError("O conteúdo deve corresponder ao formato e ter uma só imagem.", "imagem")
            if max(original.size) > 4096:
                raise ValidationError("A imagem pode ter até 4096 píxeis de largura e altura.", "imagem")
            mode = "RGBA" if "A" in original.getbands() or "transparency" in original.info else "RGB"
            prepared = ImageOps.exif_transpose(original).convert(mode)
            prepared.info.clear()
            prepared.thumbnail((1200, 1200))
            folder.mkdir(parents=True, exist_ok=True)
            prepared.save(target, format="WEBP", quality=85)
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        discard_upload(filename)
        if isinstance(error, ValidationError):
            raise
        raise ValidationError("Não foi possível processar a imagem. Verifique o ficheiro.", "imagem") from error
    return filename


def discard_upload(name):
    if is_upload(name):
        try:
            (Path(current_app.config["UPLOAD_FOLDER"]) / name).unlink(missing_ok=True)
        except OSError:
            current_app.logger.exception("Erro ao remover uma imagem local.")
