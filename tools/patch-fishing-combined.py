"""Combine fishing inventory and catch popup fixes in an isolated +15 ARM copy."""

import argparse
import hashlib
from pathlib import Path
import runpy
import struct


SOURCE_SHA256 = "49109ebc975ed8fd94da857a545419fb5eb810157c99e53c691e38bbcf41ca84"
PAGE = 0x1000
INSERT_AT = 0x210D550


# SetItemInfo fish-only branches. These spans are instruction-aligned.
COIN_HOOK = 0xCF7D54
TEXT_HOOK = 0xCF7DF0
COIN_DISPATCH = bytes.fromhex("d8b30ff63800002160f9ef0a")
TEXT_DISPATCH = bytes.fromhex("079d9db18bf654f60146964a7a44")
SET_VISIBLE = 0x7782A0
GET_DATA_MGR = 0x783AA0

# The coin guard starts with the image-text pointer in r0. The text guard
# loads the textbox pointer from [sp,#0x1c]. Keep hides an existing node
# and takes its common cleanup path. Sold restores the displaced setup
# and continues into the original counter or localization code.
POPUP_GUARD = bytes.fromhex(
    "38b1154b7b441b7833b90021134b7b449847134b7b441847"
    "12487844002160f9ef0a114b7b441847"
    "079d45b10f4b7b441b783bb9284600210d4b7b4498470d4b7b441847"
    "0c4b7b44984701460b4a7a440b4b7b44184700bf"
)


def popup_guard(address: int, sale_tag: int) -> bytes:
    # Each table entry pairs the PC-reading Thumb ADD with its destination.
    targets = (
        (0x04, sale_tag),
        (0x0E, SET_VISIBLE + 1),
        (0x14, 0xCF7DCE + 1),
        (0x1A, 0xCF8590),  # Original NEON animation data.
        (0x24, 0xCF7D60 + 1),
        (0x2E, sale_tag),
        (0x3A, SET_VISIBLE + 1),
        (0x40, 0xCF7E1C + 1),
        (0x46, GET_DATA_MGR + 1),
        (0x4E, 0x1D747F2),  # Original localized sold-message key.
        (0x52, 0xCF7DFE + 1),
    )
    return POPUP_GUARD + b"".join(
        struct.pack("<i", target - (address + add + 4)) for add, target in targets
    )


def install_veneer(output: bytearray, address: int, expected: bytes, target: int) -> None:
    if output[address:address + len(expected)] != expected:
        raise ValueError(f"Unexpected popup instructions at {address:#x}")
    jump = bytes.fromhex("dff804c0fc446047") + struct.pack("<i", target + 1 - (address + 8))
    output[address:address + len(expected)] = jump + bytes.fromhex("00bf") * ((len(expected) - len(jump)) // 2)


def build(source: bytes) -> bytes:
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected the pinned +15 fishing quote and dedup library")
    receipt = runpy.run_path(str(Path(__file__).with_name("patch-fishing-receipt-state.py")))
    hook, resume = receipt["HOOK"], receipt["RESUME"]
    if source[hook:resume] != receipt["EXPECTED_HOOK"]:
        raise ValueError("Unexpected end-of-cast receipt dispatch")

    phoff, shoff = struct.unpack_from("<II", source, 28)
    phsize, phcount, shsize, shcount = struct.unpack_from("<HHHH", source, 42)
    program_headers = [
        (at, struct.unpack_from("<8I", source, at))
        for at in range(phoff, phoff + phsize * phcount, phsize)
    ]
    [(rx_at, rx), (rw_at, rw)] = [(at, row) for at, row in program_headers if row[0] == 1]
    if rx[1:3] != (0, 0) or not rx[4] == rx[5] < INSERT_AT or rx[6:] != (5, PAGE):
        raise ValueError("Unexpected executable segment")
    if rw[1] != INSERT_AT or rw[6:] != (6, PAGE) or rw[2] + rw[5] != receipt["SALE_TAG"]:
        raise ValueError("Unexpected writable segment")
    if rw[4] >= rw[5] or (rw[2] + rw[5]) % PAGE == 0:
        raise ValueError("Sale tag would extend the writable page mapping")

    # Shift the first RW file byte and its following section data by one page.
    # All VM addresses and file-to-VM congruence remain unchanged. The new
    # guard stays on the RX segment's existing last mapped page.
    guard = receipt["receipt_guard"](INSERT_AT)
    popup = INSERT_AT + len(guard)
    guard += popup_guard(popup, receipt["SALE_TAG"])
    end = INSERT_AT + len(guard)
    if end > (rw[2] & -PAGE) or (end - 1) // PAGE != (rx[5] - 1) // PAGE:
        raise ValueError("Guard would extend into a different executable page")
    if any(source[rx[5]:INSERT_AT]):
        raise ValueError("Unexpected bytes after the inventory guard")
    output = bytearray(source[:INSERT_AT] + bytes(PAGE) + source[INSERT_AT:])
    output[hook:resume] = receipt["receipt_veneer"](INSERT_AT)
    install_veneer(output, COIN_HOOK, COIN_DISPATCH, popup)
    install_veneer(output, TEXT_HOOK, TEXT_DISPATCH, popup + 0x28)
    output[INSERT_AT:end] = guard
    struct.pack_into("<II", output, rx_at + 16, end, end)
    struct.pack_into("<I", output, rw_at + 20, rw[5] + 1)

    for at, (_, offset, _, _, filesz, _, _, align) in program_headers:
        if offset >= INSERT_AT:
            if align and PAGE % align:
                raise ValueError("Padding would change program header alignment")
            struct.pack_into("<I", output, at + 4, offset + PAGE)
        elif offset + filesz > INSERT_AT:
            raise ValueError("Insertion intersects a segment")

    if shoff < INSERT_AT:
        raise ValueError("Section headers precede the insertion")
    struct.pack_into("<I", output, 32, shoff + PAGE)
    for at in range(shoff, shoff + shsize * shcount, shsize):
        _, kind, _, _, offset, size, _, _, align, _ = struct.unpack_from("<10I", source, at)
        if offset >= INSERT_AT:
            if align and PAGE % align:
                raise ValueError("Padding would change section alignment")
            struct.pack_into("<I", output, at + PAGE + 16, offset + PAGE)
        elif kind != 8 and offset + size > INSERT_AT:
            raise ValueError("Insertion intersects a section")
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
    print(f"Combined fishing test library SHA-256 {hashlib.sha256(output).hexdigest()}")


if __name__ == "__main__":
    main()
