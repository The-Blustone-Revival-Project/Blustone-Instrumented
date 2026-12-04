"""Build a +15 lab copy that renders Episode currency award deltas."""

import argparse
import hashlib
from pathlib import Path
import struct


SOURCE_SHA256 = "759481add6592a6e46a692d37e263cef791151a4897a8f98d9eff5ba3f0b6a34"
CAVE = 0x210D4D0
SYNC_HOOK = 0xB609EC
POPUP_HOOK = 0xCEB1D8
EXPECTED_SYNC = bytes.fromhex("c0f8a040caf81c4046497944")
EXPECTED_POPUP = bytes.fromhex("d5e90865ae4207d0f2682046")

# The first stub retains ExchangeMgr's absolute write. It skips overwriting
# reward +0x1c only for the direct CSRMEpisode::ParseReward caller, identified
# by the saved SyncUser return address at [r7,#4].
# The second stub calls SetItemData("RP1", gold_delta) with an inline string
# before resuming the original ordinary-item vector loop.
GUARDS = bytes.fromhex(
    "c0f8a040786811497944884218bfcaf81c400f4979440f4b7b441847"
    "ea684ab10d48306000207060b060204631460b4b7b449847"
    "d5e90865ae4204d0f2682046074b7b441847074b7b441847"
)


def build(source: bytes) -> bytes:
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected the original Instrumented +15 ARM library")
    for address, original in ((SYNC_HOOK, EXPECTED_SYNC), (POPUP_HOOK, EXPECTED_POPUP)):
        if source[address:address + len(original)] != original:
            raise ValueError(f"Unexpected Episode instructions at {address:#x}")
    phoff = struct.unpack_from("<I", source, 28)[0]
    phsize, phcount = struct.unpack_from("<HH", source, 42)
    loads = [
        (at, segment)
        for at in range(phoff, phoff + phsize * phcount, phsize)
        if (segment := struct.unpack_from("<8I", source, at))[0] == 1
    ]
    [(rx_at, rx), (_, rw)] = loads
    if rx[1:3] != (0, 0) or rx[4:7] != (CAVE, CAVE, 5):
        raise ValueError("Unexpected executable segment")

    # Thumb ADD reads its own instruction address + 4 as PC.
    def relative(add: int, target: int) -> int:
        return target - (CAVE + add + 4)

    guard = GUARDS + struct.pack(
        "<iiiIiii",
        relative(0x08, 0xB0CB13),  # Thumb return from Episode's SyncUser call.
        relative(0x14, 0x1D5EDD0),  # Original "ap" key.
        relative(0x18, SYNC_HOOK + 13),
        0x31505206,  # libc++ inline string "RP1", length 3.
        relative(0x30, 0xCEB30D),  # CSRPopupEpisodeReward::SetItemData.
        relative(0x42, POPUP_HOOK + 13),  # Continue first item.
        relative(0x48, 0xCEB1F1),  # Empty vector continuation.
    )
    end = CAVE + len(guard)
    if end > min(rw[1], rw[2]) or any(source[CAVE:end]) or (end - 1) // 4096 != (CAVE - 1) // 4096:
        raise ValueError("Episode guard exceeds the verified executable padding")
    output = bytearray(source)
    for hook, target in ((SYNC_HOOK, CAVE), (POPUP_HOOK, CAVE + 0x1C)):
        veneer = bytes.fromhex("dff804c0fc446047") + struct.pack("<i", target + 1 - (hook + 8))
        output[hook:hook + len(veneer)] = veneer
    output[CAVE:end] = guard
    struct.pack_into("<II", output, rx_at + 16, end, end)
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
    print(f"Episode reward test library SHA-256 {hashlib.sha256(output).hexdigest()}")


if __name__ == "__main__":
    main()
