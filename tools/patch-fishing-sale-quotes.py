"""Prepare a separate +15 ARM library for isolated fishing inventory tests."""

import argparse
import hashlib
from pathlib import Path


SOURCE_SHA256 = "759481add6592a6e46a692d37e263cef791151a4897a8f98d9eff5ba3f0b6a34"
# File offsets equal virtual addresses in this build's executable PT_LOAD.
QUOTE_LOAD_OFFSETS = (0x10382A0, 0x10383B8)
INCOMING_GRADE_LOAD = bytes.fromhex("d9 f8 2c 20")  # ldr.w r2, [sb, #0x2c]
LOCAL_GRADE_LOAD = bytes.fromhex("13 9a 00 bf")  # ldr r2, [sp, #0x4c]; nop


def patch(source: Path, destination: Path) -> str:
    data = bytearray(source.read_bytes())
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected the unmodified Instrumented +15 ARM library")
    for offset in QUOTE_LOAD_OFFSETS:
        end = offset + len(INCOMING_GRADE_LOAD)
        if data[offset:end] != INCOMING_GRADE_LOAD:
            raise ValueError(f"Unexpected quote instruction at {offset:#x}")
        data[offset:end] = LOCAL_GRADE_LOAD
    with destination.open("xb") as output:
        output.write(data)
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        digest = patch(args.source, args.destination)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Fishing quote test library SHA-256 {digest}")


if __name__ == "__main__":
    main()
