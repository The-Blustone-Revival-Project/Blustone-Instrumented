"""Build a separate +15 lab library that applies integer zero-start chest receipts."""

import argparse
import hashlib
from pathlib import Path


SOURCE_SHA256 = "759481add6592a6e46a692d37e263cef791151a4897a8f98d9eff5ba3f0b6a34"
PREVIOUS_GOLD_BRANCH = 0xB2C8A8
EXPECTED = bytes.fromhex("20bb8ce0")
# Branch directly to the existing cur lookup at 0xb2c8f4. The integer prev
# path reaches this point only after the original JSON type dispatch.
REPLACEMENT = bytes.fromhex("24e08ce0")


def build(source: bytes) -> bytes:
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected the original Instrumented +15 ARM library")
    start = PREVIOUS_GOLD_BRANCH
    end = start + len(EXPECTED)
    if source[start:end] != EXPECTED:
        raise ValueError("Unexpected previous-gold branch")
    return source[:start] + REPLACEMENT + source[end:]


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
    print(hashlib.sha256(output).hexdigest())


if __name__ == "__main__":
    main()
