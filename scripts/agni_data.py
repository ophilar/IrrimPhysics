"""Acquire only reviewed AGNI datasets from their version-specific Zenodo records."""
from pathlib import Path, PurePosixPath
import argparse
import hashlib
import json
import re
import shutil
import stat
import tempfile
from urllib.parse import quote, urlparse
from urllib.request import Request, HTTPRedirectHandler, build_opener
import zipfile

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "locks/agni-data.json"
# Upstream AGNI basic data plus the Dayspring/16 spectrum actually used by IrrimPhysics.
RECORDS = (
    (15743843, "spectral_files/Oak/318", ("Oak.sf", "Oak.sf_k")),
    (23837929, "spectral_files/Proudspire/32", ("Proudspire.sf", "Proudspire.sf_k")),
    (23838157, "spectral_files/Proudspire/64", ("Proudspire.sf", "Proudspire.sf_k")),
    (15799318, "spectral_files/Dayspring/16", ("Dayspring.sf", "Dayspring.sf_k")),
    (17981836, "stellar_spectra", ("sun.txt",)),
    (23419000, "thermodynamics", ("gases.zip",)),
    (19294180, "scattering", None),
    (23000222, "refractive", None),
    (15806626, "parfiles", ("h2o-co2_4000-5000.par",)),
)
MAX_FILE = 8 * 1024**3
MAX_TOTAL = 24 * 1024**3
MAX_METADATA = 16 * 1024**2


def safe_relative(value):
    if not isinstance(value, str) or "\\" in value or ":" in value:
        raise ValueError("Unsafe dataset path")
    parts = value.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise ValueError("Unsafe dataset path")
    return PurePosixPath(value)


def validate_url(url):
    parsed = urlparse(url)
    if (parsed.scheme != "https" or parsed.hostname != "zenodo.org"
            or parsed.username or parsed.password or parsed.port not in (None, 443)):
        raise ValueError("Only HTTPS Zenodo downloads are permitted")


class ZenodoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_zenodo(url):
    validate_url(url)
    opener = build_opener(ZenodoRedirect())
    return opener.open(Request(url, headers={"User-Agent": "IrrimPhysics/0.1 scientific-data"}), timeout=60)


def catalog():
    rows = []
    for record, directory, names in RECORDS:
        with open_zenodo(f"https://zenodo.org/api/records/{record}") as response:
            raw = response.read(MAX_METADATA + 1)
        if len(raw) > MAX_METADATA:
            raise ValueError("Dataset metadata exceeds limit")
        data = json.loads(raw)
        if data["id"] != record:
            raise ValueError("Unexpected Zenodo record")
        files = {entry["key"]: entry for entry in data["files"]}
        selected = names if names is not None else sorted(set(files) - {"_readme.txt"})
        if not selected:
            raise ValueError("Empty dataset selection")
        for name in selected:
            if len(safe_relative(name).parts) != 1:
                raise ValueError("Unexpected dataset filename")
            entry = files[name]
            md5 = entry["checksum"]
            size = entry["size"]
            if not re.fullmatch(r"md5:[0-9a-f]{32}", md5) or not 0 < size <= MAX_FILE:
                raise ValueError("Invalid publisher checksum or file size")
            rows.append({"record": record, "directory": directory, "name": name, "size": size, "publisher_md5": md5[4:]})
    if sum(r["size"] for r in rows) > MAX_TOTAL:
        raise ValueError("Dataset download exceeds total limit")
    return rows


def download(row, target):
    name = row["name"]
    if len(safe_relative(name).parts) != 1:
        raise ValueError("Unexpected filename")
    size = row["size"]
    if not 0 < size <= MAX_FILE:
        raise ValueError("Invalid file size")
    sha = hashlib.sha256()
    # MD5 is a publisher transfer checksum, not the security lock.
    md5 = hashlib.md5(usedforsecurity=False)
    count = 0
    url = f"https://zenodo.org/records/{int(row['record'])}/files/{quote(name, safe='')}"
    with open_zenodo(url) as response, target.open("xb") as stream:
        while chunk := response.read(1024 * 1024):
            count += len(chunk)
            if count > size:
                raise ValueError("Download exceeds publisher size")
            sha.update(chunk)
            md5.update(chunk)
            stream.write(chunk)
    if count != size or md5.hexdigest() != row["publisher_md5"]:
        raise ValueError("Publisher size/checksum mismatch")
    digest = sha.hexdigest()
    if "sha256" in row and row["sha256"] != digest:
        raise ValueError("Reviewed SHA-256 mismatch")
    return digest


def unpack(archive, destination):
    with zipfile.ZipFile(archive) as source:
        infos = source.infolist()
        if len(infos) > 100000 or sum(i.file_size for i in infos) > MAX_TOTAL:
            raise ValueError("Archive expansion exceeds limits")
        for info in infos:
            relative = safe_relative(info.filename.rstrip("/"))
            kind = stat.S_IFMT(info.external_attr >> 16)
            if kind not in (0, stat.S_IFDIR, stat.S_IFREG):
                raise ValueError("Non-regular archive entry")
            if relative.name in ("_readme.txt", "MANIFEST.TXT"):
                continue
            target = destination.joinpath(*relative.parts)
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with source.open(info) as incoming, target.open("xb") as outgoing:
                    shutil.copyfileobj(incoming, outgoing, length=1024 * 1024)


def candidate(destination):
    rows = catalog()
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "download"
        for row in rows:
            row["sha256"] = download(row, archive)
            archive.unlink()
            print(f"Verified publisher bytes: {row['record']}/{row['name']}", flush=True)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(rows, indent=2) + "\n")


def install():
    rows = json.loads(LOCK.read_text())
    if not rows or sum(r["size"] for r in rows) > MAX_TOTAL:
        raise ValueError("Invalid AGNI data lock")
    # Verify the reviewed catalog covers every explicitly requested file.
    expected = {(r, d, n) for r, d, ns in RECORDS if ns for n in ns}
    groups = {(r, d) for r, d, ns in RECORDS if ns is None}
    actual = {(r["record"], r["directory"], r["name"]) for r in rows}
    if not expected <= actual or len(actual) != len(rows) or any(
            item not in expected and item[:2] not in groups for item in actual
    ) or any(not any(item[:2] == group for item in actual) for group in groups):
        raise ValueError("Incomplete or unexpected AGNI lock coverage")
    res = ROOT / "vendor/agni/res"
    with tempfile.TemporaryDirectory(dir=res.parent) as tmp:
        stage = Path(tmp) / "data"
        stage.mkdir()
        archive = Path(tmp) / "download"
        for row in rows:
            if not re.fullmatch(r"[a-f0-9]{64}", row["sha256"]):
                raise ValueError("Missing reviewed SHA-256")
            download(row, archive)
            directory = stage.joinpath(*safe_relative(row["directory"]).parts)
            directory.mkdir(parents=True, exist_ok=True)
            if row["name"].endswith(".zip"):
                unpack(archive, directory)
                archive.unlink()
            else:
                archive.rename(directory / row["name"])
        files = [p for p in stage.rglob("*") if p.is_file()]
        for source in files:
            relative = source.relative_to(stage)
            target = res / relative
            if any(p.is_symlink() for p in (target, *target.parents) if p != ROOT.parent):
                raise ValueError("Symlink in installed dataset path")
            if target.exists():
                with source.open("rb") as a, target.open("rb") as b:
                    if hashlib.file_digest(a, "sha256").digest() != hashlib.file_digest(b, "sha256").digest():
                        raise ValueError(f"Existing data differs from reviewed bytes: {relative}")
        for source in files:
            target = res / source.relative_to(stage)
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                with source.open("rb") as a, target.open("xb") as b:
                    shutil.copyfileobj(a, b, length=1024 * 1024)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    candidate(args.candidate) if args.candidate else install()
