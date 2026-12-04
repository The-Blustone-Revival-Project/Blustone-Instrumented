"""Build the unsigned +16 payload from a verified +15 release APK."""
import argparse
from hashlib import file_digest, sha256
from pathlib import Path
from runpy import run_path
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile

TOOLS = Path(__file__).resolve().parent
NATIVE = "lib/armeabi-v7a/libnative_core.so"
FISHING_SHA256 = "4efa640e55c9b34aec8e1219f911cc266545042889f5c8c0e6775d6b4933f811"


def patch_library(original, work):
    def tool(name):
        return run_path(str(TOOLS / name))

    source = work / "original.so"
    quoted = work / "quotes.so"
    source.write_bytes(original)
    tool("patch-fishing-sale-quotes.py")["patch"](source, quoted)
    dedup = tool("patch-fishing-sale-dedup.py")["build"](quoted.read_bytes())
    fishing = tool("patch-fishing-combined.py")
    result = bytearray(fishing["build"](dedup))
    if sha256(result).hexdigest() != FISHING_SHA256:
        raise ValueError("Unexpected fishing patch output")
    search = tool("patch-search-defeat-motion.py")
    chest = tool("patch-chest-zero-gold.py")
    search["build"](original)
    chest["build"](original)
    edits = [*search["BRANCHES"], (chest["PREVIOUS_GOLD_BRANCH"], chest["EXPECTED"], chest["REPLACEMENT"])]
    for address, expected, replacement in edits:
        end = address + len(expected)
        if end > fishing["INSERT_AT"] or result[address:end] != expected:
            raise ValueError(f"Conflicting native patches at {address:#x}")
        result[address:end] = replacement
    return result


def build(source, destination):
    repack = run_path(str(TOOLS / "repack-arena-podium-apk.py"))
    with source.open("rb") as file:
        if file_digest(file, "sha256").hexdigest() != repack["RELEASE_SHA256"]:
            raise ValueError("Expected the published +15 APK")
    with TemporaryDirectory(dir=destination.parent) as tmp:
        work = Path(tmp)
        staged = work / "unsigned.apk"
        with ZipFile(source) as old, ZipFile(staged, "x") as new:
            if old.namelist().count(NATIVE) != 1:
                raise ValueError("Expected one original ARM library")
            native = patch_library(old.read(NATIVE), work)
            for entry in old.infolist():
                if repack["SIGNATURE"].fullmatch(entry.filename):
                    continue
                # Open the original member before the writer updates its ZipInfo.
                with old.open(entry) as payload, new.open(entry, "w") as output:
                    if entry.filename == NATIVE:
                        output.write(native)
                    else:
                        shutil.copyfileobj(payload, output, 1024 * 1024)
        destination.hardlink_to(staged)
        print("Native library SHA-256", sha256(native).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous_apk", type=Path)
    parser.add_argument("unsigned_apk", type=Path)
    args = parser.parse_args()
    build(args.previous_apk, args.unsigned_apk)
