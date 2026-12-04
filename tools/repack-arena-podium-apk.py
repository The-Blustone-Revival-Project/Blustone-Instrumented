#!/usr/bin/env python3
"""Create an unsigned podium lab APK from the preserved Instrumented +15 release."""

import argparse
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

RELEASE_SHA256 = "5d0d409ab148a2a74c6e075a28751895071ee671d4c97efbd1049c3221a3dd03"
SEED = "assets/instrumented-seed-episode-ui-delta-v1/UI_XML_RO.db/"
SIGNATURE = re.compile(r"META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))", re.IGNORECASE)


def repack(source: Path, output: Path) -> None:
    with source.open("rb") as file, TemporaryDirectory(dir=output.parent) as path:
        if hashlib.file_digest(file, "sha256").hexdigest() != RELEASE_SHA256:
            raise ValueError("Expected the preserved Instrumented +15 APK")
        with ZipFile(file) as original:
            stage_archive(original, Path(path), output)


def stage_archive(original: ZipFile, work: Path, output: Path) -> None:
    seed = work / "seed"
    seed.mkdir()
    for entry in original.infolist():
        if entry.filename.startswith(SEED) and not entry.is_dir():
            name = entry.filename.removeprefix(SEED)
            if Path(name).name != name:
                raise ValueError("Unexpected nested LevelDB entry")
            (seed / name).write_bytes(original.read(entry))
    patched = work / "patched"
    subprocess.run([sys.executable, str(Path(__file__).with_name("build-arena-podium-ui-delta.py")),
                    "--source", str(seed), "--dest", str(patched)], check=True)
    staged = work / "unsigned.apk"
    with ZipFile(staged, "x") as apk:
        for entry in original.infolist():
            if entry.filename.startswith(SEED) or SIGNATURE.fullmatch(entry.filename):
                continue
            with original.open(entry) as payload, apk.open(entry, "w") as target:
                shutil.copyfileobj(payload, target)
        for member in sorted(patched.iterdir()):
            if member.is_file() and member.name not in {"LOCK", "LOG", "LOG.old"}:
                apk.write(member, SEED + member.name, compress_type=ZIP_DEFLATED)
    # Publish the completed archive exclusively without replacing an existing APK.
    output.hardlink_to(staged)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new unsigned APK path")
    repack(args.source, args.output)


if __name__ == "__main__":
    main()
