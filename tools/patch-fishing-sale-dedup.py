"""Build a +15 lab client with fish quote and duplicate-tile fixes.

Requires keystone-engine to assemble the Thumb guard. The quote patch's
pinned output is the only supported input.
"""

import argparse
import hashlib
from pathlib import Path
import struct

from keystone import KS_ARCH_ARM, KS_MODE_THUMB, Ks


SOURCE_SHA256 = "912cecd0858ace47c6246e993f45e20a14c6ba677de4d114d1974b9c1d565ab0"
HOOK = 0x1037260
CAVE = 0x210D4D0
LIMIT = 0x210D550
APPEND = 0x103726C
SKIP = 0x10371EC
EXPECTED_HOOK = bytes.fromhex("04980128c2d1039816a94246")
# Scan the freshly rebuilt view vector. A matching fish row means PushFish
# already handled all grades for this ID. Ordinary PushItem rows have grade 0.
# The comparison reads the full length for both inline and heap-backed IDs.
GUARD_ASSEMBLY = """
    ldr r0, [sp, #0x10]
    cmp r0, #1
    bne skip
    push {r4,r5,r6,lr}
    sub sp, #8
    ldr r0, [sp, #0x24]
    ldr.w r4, [r0, #0x66c]
    ldr.w r5, [r0, #0x670]
    add r0, sp, #0x88
    ldrb r1, [r0]
    lsrs r2, r1, #1
    adds r6, r0, #1
    lsls r1, r1, #31
    itt ne
    ldrne r2, [r0,#4]
    ldrne r6, [r0,#8]
    str r2, [sp]
loop:
    cmp r4, r5
    beq append
    ldr r0, [r4,#0x2c]
    subs r0, #1
    cmp r0, #2
    bhi next
    add.w r0, r4, #0x18
    movs r1, #0
    mov.w r2, #-1
    mov r3, r6
    bl #0x1bc32ca
    cbz r0, restore_skip
next:
    adds r4, #0x40
    b loop
append:
    add sp, #8
    pop.w {r4,r5,r6,lr}
    ldr r0, [sp,#0xc]
    add r1, sp, #0x58
    mov r2, r8
    ldr.w r12, append_delta
append_add:
    add r12, pc
    bx r12
restore_skip:
    add sp, #8
    pop.w {r4,r5,r6,lr}
skip:
    ldr.w r12, skip_delta
skip_add:
    add r12, pc
    bx r12
    .align 2
append_delta:
    .word 0x11223344
skip_delta:
    .word 0x55667788
"""


def build(source: bytes) -> bytes:
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected the pinned +15 library with the fish quote fix")
    if source[HOOK:APPEND] != EXPECTED_HOOK:
        raise ValueError("Unexpected SetTab dispatch instructions")
    phoff = struct.unpack_from("<I", source, 28)[0]
    phsize, phcount = struct.unpack_from("<HH", source, 42)
    segments = [(off, struct.unpack_from("<8I", source, off))
                for off in range(phoff, phoff + phsize * phcount, phsize)]
    [rx] = [off for off, p in segments if p[0] == 1 and p[1] == p[2] == 0
            and p[4:7] == (CAVE, CAVE, 5)]
    [next_load] = [p for _, p in segments if p[0] == 1 and p[1] > 0]

    assembler = Ks(KS_ARCH_ARM, KS_MODE_THUMB)
    guard = bytearray(assembler.asm(GUARD_ASSEMBLY, CAVE)[0])
    code_digest = hashlib.sha256(guard[:-8]).hexdigest()
    if (code_digest != "5e04d02ba02ace82a3185f46c25d6eb0057694296f6712cc7291975d4920d135"
            or guard[-8:] != bytes.fromhex("4433221188776655")):
        raise ValueError("Unexpected guard layout")
    # Thumb ADD reads its own instruction address + 4 as the PC.
    struct.pack_into("<ii", guard, len(guard) - 8,
                     APPEND + 1 - (CAVE + 0x58 + 4),
                     SKIP + 1 - (CAVE + 0x66 + 4))
    end = CAVE + len(guard)
    if end > min(LIMIT, next_load[1], next_load[2]) or any(source[CAVE:end]):
        raise ValueError("Guard exceeds the verified empty RX padding")
    if (end - 1) // 4096 != (CAVE - 1) // 4096:
        raise ValueError("Guard changes the RX page count")
    veneer = bytes.fromhex("dff804c0fc446047") + struct.pack("<i", CAVE + 1 - (HOOK + 8))
    output = bytearray(source)
    output[HOOK:APPEND] = veneer
    output[CAVE:end] = guard
    struct.pack_into("<II", output, rx + 16, end, end)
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
    print(f"Fishing inventory test library SHA-256 {hashlib.sha256(output).hexdigest()}")


if __name__ == "__main__":
    main()
