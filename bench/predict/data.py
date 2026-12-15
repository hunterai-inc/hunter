"""The public dataset the prediction benchmark uses: downloaded once, checked, cached outside the checkout.

A developer runs this by hand through run.py. Tests and CI never download. The file's SHA-256 is
pinned below: a file whose checksum differs is refused, and nothing falls back to an unchecked file.
The download is read in memory and never unpacked to disk.
"""

from __future__ import annotations

import csv
import hashlib
import io
import os
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

from hunter import predict

BANK_URL = "https://archive.ics.uci.edu/static/public/222/bank+marketing.zip"
BANK_FILE = "bank+marketing.zip"
BANK_SHA256 = "e0bf5f5de5b846e2f18e9d90606637267d46dfa260e0f17bb12e605db5efbeb4"  # pinned by hand from the first download: see README.md
USER_AGENT = "hunter-bench/0.1 (+https://github.com/hunterai-inc/hunter/tree/main/bench/predict)"
CATEGORIES = ("job", "marital", "education", "default", "housing", "loan", "contact", "poutcome")
NUMBERS = ("age", "balance", "campaign", "pdays", "previous")
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
FIRST_YEAR = 2008  # the calls run from May 2008 to November 2010


class Refused(Exception):
    """The dataset cannot be used: no pinned checksum, a failed download, or a checksum that differs."""


def cache() -> Path:
    return Path(os.environ.get("HUNTER_BENCH_CACHE") or Path.home() / ".cache" / "hunter-bench")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch(url: str, name: str, pinned: str, opener=urllib.request.urlopen) -> Path:
    """The cached file, downloaded first if it is missing. Refused unless its SHA-256 equals the pinned value."""
    if not pinned:
        raise Refused(f"No SHA-256 is pinned for {name}, so it is not downloaded. See bench/predict/README.md.")
    path = cache() / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with opener(request, timeout=60) as response:
                body = response.read()
        except OSError as error:
            raise Refused(f"Could not download {url}: {error}.") from error
        if hashlib.sha256(body).hexdigest() != pinned:
            raise Refused(f"{name} from {url} does not match its pinned SHA-256. Nothing was saved or used.")
        path.write_bytes(body)
    if sha256(path) != pinned:
        raise Refused(f"The cached {path} does not match its pinned SHA-256. Delete it to download it again.")
    return path


def fetch_bank() -> Path:
    return fetch(BANK_URL, BANK_FILE, BANK_SHA256)


def _find(archive: zipfile.ZipFile, name: str) -> bytes | None:
    """A member called `name`, here or inside a zip within the zip."""
    for member in archive.namelist():
        if member.rsplit("/", 1)[-1] == name:
            return archive.read(member)
    for member in archive.namelist():
        if member.endswith(".zip"):
            found = _find(zipfile.ZipFile(io.BytesIO(archive.read(member))), name)
            if found is not None:
                return found
    return None


def bank_rows(path: Path) -> list[dict]:
    """The rows of bank-full.csv, read from the downloaded zip in memory."""
    body = _find(zipfile.ZipFile(path), "bank-full.csv")
    if body is None:
        raise Refused(f"{path.name} holds no bank-full.csv.")
    return list(csv.DictReader(io.StringIO(body.decode("utf-8")), delimiter=";"))


def bank_units(rows: list[dict]) -> list[predict.Unit]:
    """Each call as a prospect, decided on the day of the call. duration is dropped: it is known only afterwards.

    The file has no year: it starts in 2008, and the year goes up by one each time the month goes backwards.
    """
    year, last_month, out = FIRST_YEAR, 0, []
    for i, row in enumerate(rows):
        month = MONTHS.index(row["month"].strip().lower()) + 1
        if month < last_month:
            year += 1
        last_month = month
        day = date(year, month, int(row["day"])).isoformat()
        features = [predict.Feature(k, row[k], None, "record_snapshot") for k in CATEGORIES]
        features += [predict.Feature(k, float(row[k]), None, "record_snapshot", "band") for k in NUMBERS]
        out.append(predict.Unit(str(i), f"call {i}", day, day, int(row["y"].strip().lower() == "yes"), features))
    return out
