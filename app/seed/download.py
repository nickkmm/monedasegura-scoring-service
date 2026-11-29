"""Download the Sparkov CSVs from Kaggle once into the data dir and reuse them afterwards."""

import base64
import shutil
import urllib.request
import zipfile
from pathlib import Path

DATASET_URL = "https://www.kaggle.com/api/v1/datasets/download/kartik2112/fraud-detection"
CSV_NAMES = ("fraudTrain.csv", "fraudTest.csv")


class DatasetUnavailableError(Exception):
    pass


def ensure_dataset(
    data_dir: Path,
    username: str | None,
    key: str | None,
    opener=urllib.request.urlopen,
) -> tuple[Path, Path]:
    """Return the paths of fraudTrain.csv and fraudTest.csv, downloading them if missing."""
    train, test = (data_dir / name for name in CSV_NAMES)
    if train.exists() and test.exists():
        return train, test
    if not username or not key:
        raise DatasetUnavailableError(
            "the Sparkov dataset is missing: set KAGGLE_USERNAME and KAGGLE_KEY, "
            f"or place {CSV_NAMES[0]} and {CSV_NAMES[1]} in {data_dir}"
        )

    data_dir.mkdir(parents=True, exist_ok=True)
    part = data_dir / "fraud-detection.zip.part"
    archive = data_dir / "fraud-detection.zip"
    request = urllib.request.Request(DATASET_URL)
    token = base64.b64encode(f"{username}:{key}".encode()).decode("ascii")
    request.add_unredirected_header("Authorization", f"Basic {token}")
    try:
        with opener(request, timeout=60) as response, part.open("wb") as out:
            shutil.copyfileobj(response, out)
        part.replace(archive)
        _extract(archive, data_dir)
    except BaseException:
        part.unlink(missing_ok=True)
        archive.unlink(missing_ok=True)
        raise
    archive.unlink()
    return train, test


def _extract(archive: Path, data_dir: Path) -> None:
    """Stream only the two known CSV members to data_dir; never trust paths in the archive."""
    with zipfile.ZipFile(archive) as zf:
        members = set(zf.namelist())
        for name in CSV_NAMES:
            if name not in members:
                raise DatasetUnavailableError(f"the downloaded archive has no {name}")
        for name in CSV_NAMES:
            with zf.open(name) as src, (data_dir / name).open("wb") as dst:
                shutil.copyfileobj(src, dst)
