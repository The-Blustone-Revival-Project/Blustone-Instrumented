"""Build a separate +15 lab ARM library that starts the Search defeat motion."""

import argparse
import hashlib
from pathlib import Path


SOURCE_SHA256 = "759481add6592a6e46a692d37e263cef791151a4897a8f98d9eff5ba3f0b6a34"
OUTPUT_SHA256 = "864af963551c68c2c073ff27f1f2ca8935cf3cf21606587cd2b810dbe795d1ef"

# ELF file offsets. The four mode-6 exits enter the shared motion-start
# block at 0xc2fb64 after the applicable cleanup or null-handle check.
BRANCHES = (
    (0xC2FA56, bytes.fromhex("00f09980"), bytes.fromhex("00f08580")),
    (0xC2FA9A, bytes.fromhex("79d0"), bytes.fromhex("63d0")),
    (0xC2FAB6, bytes.fromhex("6bd1"), bytes.fromhex("55d1")),
    (0xC2FAC6, bytes.fromhex("63e0"), bytes.fromhex("4de0")),
)


def build(source: bytes) -> bytes:
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected the original Instrumented +15 ARM library")
    output = bytearray(source)
    for offset, expected, replacement in BRANCHES:
        end = offset + len(expected)
        if source[offset:end] != expected:
            raise ValueError(f"Unexpected Search defeat branch at {offset:#x}")
        output[offset:end] = replacement
    if hashlib.sha256(output).hexdigest() != OUTPUT_SHA256:
        raise ValueError("Search defeat library differs from the tested lab binary")
    return bytes(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        output = build(args.source.read_bytes())
        with args.destination.open("xb") as destination:
            destination.write(output)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(OUTPUT_SHA256)


if __name__ == "__main__":
    main()
