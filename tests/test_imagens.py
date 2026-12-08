import io
from pathlib import Path

import pytest
from PIL import Image
from werkzeug.datastructures import FileStorage

from loja import images
from loja.validation import ValidationError


@pytest.mark.parametrize(
    ("filename", "size", "animated", "message"),
    [
        pytest.param("foto.jpg", (12, 12), False, "deve corresponder ao formato", id="formato-incompativel"),
        pytest.param("foto.png", (4097, 1), False, "até 4096", id="dimensao-excessiva"),
        pytest.param("foto.png", (12, 12), True, "ter uma só imagem", id="imagem-animada"),
    ],
)
def test_upload_recusa_imagem_invalida_sem_criar_ficheiro(empty_app, filename, size, animated, message):
    with io.BytesIO() as data, Image.new("RGB", size, "red") as image:
        if animated:
            with Image.new("RGB", size, "blue") as second_frame:
                image.save(data, format="PNG", save_all=True, append_images=[second_frame])
        else:
            image.save(data, format="PNG")
        data.seek(0)

        with empty_app.app_context(), pytest.raises(ValidationError, match=message) as error:
            images.save_upload(FileStorage(stream=data, filename=filename))

    assert error.value.field == "imagem"
    assert list(Path(empty_app.config["UPLOAD_FOLDER"]).glob("*")) == []
