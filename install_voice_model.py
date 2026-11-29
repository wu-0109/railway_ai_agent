"""下载 Windows 离线中文转写所需的 Vosk 模型。"""
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile
import shutil

from app.local_audio import MODEL


def main():
    if (MODEL / "am" / "final.mdl").is_file():
        return
    MODEL.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=MODEL.parent) as directory:
        archive = Path(directory) / "model.zip"
        url = f"https://alphacephei.com/vosk/models/{MODEL.name}.zip"
        with urlopen(url, timeout=90) as source, archive.open("wb") as target:
            shutil.copyfileobj(source, target)
        with ZipFile(archive) as files:
            files.extractall(directory)
        source = Path(directory) / MODEL.name
        if not (source / "am" / "final.mdl").is_file():
            raise RuntimeError("下载的 Vosk 模型缺少声学模型文件。")
        shutil.copytree(source, MODEL, dirs_exist_ok=True)


if __name__ == "__main__":
    main()
