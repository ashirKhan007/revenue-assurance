"""Fetch the Olist files from Kaggle. They are not stored in this repository (CC BY-NC-SA 4.0)."""

import logging
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from revenue_assurance.contracts import CONTRACTS

URL = "https://www.kaggle.com/api/v1/datasets/download/olistbr/brazilian-ecommerce"
log = logging.getLogger(__name__)


def download(data_dir: Path) -> None:
    wanted = {c.file_name for c in CONTRACTS}
    if all((data_dir / name).is_file() for name in wanted):
        log.info("all source files are already in %s", data_dir)
        return
    data_dir.mkdir(parents=True, exist_ok=True)
    # Same filesystem as data_dir, so each finished file appears in one step.
    with tempfile.TemporaryDirectory(dir=data_dir) as tmp:
        archive = Path(tmp) / "olist.zip"
        log.info("downloading %s", URL)
        with urllib.request.urlopen(URL, timeout=120) as response, archive.open("wb") as out:
            shutil.copyfileobj(response, out)
        with zipfile.ZipFile(archive) as bundle:
            # Only the names we expect, so nothing else in the archive is written.
            for name in sorted(wanted):
                part = Path(tmp) / name
                with bundle.open(name) as src, part.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                part.replace(data_dir / name)
    log.info("saved %d files to %s", len(wanted), data_dir)
