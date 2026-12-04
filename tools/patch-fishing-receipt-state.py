"""Carry the latest successful EndWithSell receipt's sale tag in a +15 copy."""

import argparse
import hashlib
from pathlib import Path
import struct

SOURCE_SHA256 = "759481add6592a6e46a692d37e263cef791151a4897a8f98d9eff5ba3f0b6a34"
HOOK = 0xB1A480
CAVE = 0x210D4D0
SALE_TAG = 0x28BC790
PARSE_SELL = 0xB1B018
RESUME = 0xB1A48C
EXPECTED_HOOK = bytes.fromhex("0146087810b1404600f0c6fd")

# r0 points at ret_data.sell. Store its JSON tag in zero-fill storage.
# Non-null: call ParseSell(r8, r1). Null: clear cached proceeds and skip it.
# Return to the common cleanup with the original stack.
RECEIPT_GUARD = bytes.fromhex(
    "01460a78064b7b441a7022b14046054b7b44984701e0c8f88020034b7b441847"
)


def receipt_guard(address: int) -> bytes:
    return RECEIPT_GUARD + struct.pack(
        "<iii",
        SALE_TAG - (address + 6 + 4),
        PARSE_SELL + 1 - (address + 16 + 4),
        RESUME + 1 - (address + 28 + 4),
    )


def receipt_veneer(address: int) -> bytes:
    return bytes.fromhex("dff804c0fc446047") + struct.pack("<i", address + 1 - (HOOK + 8))


def build(source: bytes) -> bytes:
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected the original Instrumented +15 ARM library")
    if source[HOOK:RESUME] != EXPECTED_HOOK:
        raise ValueError("Unexpected end-of-cast receipt dispatch")
    phoff = struct.unpack_from("<I", source, 28)[0]
    size, count = struct.unpack_from("<HH", source, 42)
    loads = [
        (off, p)
        for off in range(phoff, phoff + count * size, size)
        if (p := struct.unpack_from("<8I", source, off))[0] == 1
    ]
    [(rx, text), (rw, data)] = loads
    if text[1:3] != (0, 0) or text[4:7] != (CAVE, CAVE, 5):
        raise ValueError("Unexpected executable segment")
    if data[2] + data[5] != SALE_TAG or data[6] != 6 or data[4] >= data[5]:
        raise ValueError("Unexpected writable zero-fill boundary")
    guard = receipt_guard(CAVE)
    end = CAVE + len(guard)
    if end > data[1] or any(source[CAVE:end]) or (end - 1) // 4096 != (CAVE - 1) // 4096:
        raise ValueError("Guard exceeds the verified executable padding")
    if SALE_TAG // 4096 != (SALE_TAG - 1) // 4096:
        raise ValueError("Sale tag would extend the writable page mapping")
    output = bytearray(source)
    output[HOOK:RESUME] = receipt_veneer(CAVE)
    output[CAVE:end] = guard
    struct.pack_into("<II", output, rx + 16, end, end)
    struct.pack_into("<I", output, rw + 20, data[5] + 1)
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
    print(f"Fishing receipt test library SHA-256 {hashlib.sha256(output).hexdigest()}")


if __name__ == "__main__":
    main()
