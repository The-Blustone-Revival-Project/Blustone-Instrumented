"""Record a short VP8 clip from the Linux Android lab without PNG readbacks."""
import argparse
import csv
from contextlib import nullcontext
from pathlib import Path
import struct
import time
from urllib.request import urlopen

from mcp_stdio import BASE

CONFIG = 1 << 63
KEY = 1 << 62
PTS_MASK = KEY - 1
MAX_PACKET = 16 * 1024 * 1024


def record(output, seconds, timing=False):
    with urlopen(BASE + '/video', timeout=4) as stream:
        codec, width, height = struct.unpack('>III', stream.read(12))
        if codec != 0x00767038:
            raise ValueError('Recording requires the lab VP8 stream')
        timing_file = output.with_suffix('.timing.csv')
        with output.open('xb') as file, (
            timing_file.open('x', newline='') if timing else nullcontext()
        ) as timing_stream:
            rows = csv.writer(timing_stream) if timing_stream else None
            if rows:
                rows.writerow(('clip_pts_us', 'source_pts_us', 'host_receipt_monotonic_us'))
            file.write(struct.pack('<4sHH4sHHIIII', b'DKIF', 0, 32, b'VP80',
                                   width, height, 1_000_000, 1, 0, 0))
            started = time.monotonic()
            first_pts = None
            frames = 0
            while time.monotonic() - started < seconds:
                try:
                    header = stream.read(12)
                except TimeoutError:
                    if not frames:
                        raise
                    break  # Static screens may emit no frames for several seconds.
                if not header:
                    break
                stamp, size = struct.unpack('>QI', header)
                if size > MAX_PACKET:
                    raise ValueError('Invalid lab video packet size')
                payload = stream.read(size)
                if len(payload) != size:
                    raise EOFError('Lab video ended inside a packet')
                received_us = time.monotonic_ns() // 1_000
                if stamp & CONFIG:
                    continue
                pts = stamp & PTS_MASK
                if first_pts is None:
                    if not stamp & KEY:
                        continue
                    first_pts = pts
                file.write(struct.pack('<IQ', size, pts - first_pts))
                file.write(payload)
                if rows:
                    rows.writerow((pts - first_pts, pts, received_us))
                frames += 1
            if not frames:
                raise RuntimeError('No VP8 key frame received')
            file.seek(24)
            file.write(struct.pack('<I', frames))
    return frames


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--seconds', type=int, default=15, choices=range(1, 61),
                        metavar='1–60')
    parser.add_argument('--timing', action='store_true', help='Save per-frame clock metadata beside the clip')
    args = parser.parse_args()
    output = args.output.resolve()
    local = (Path(__file__).resolve().parent.parent / 'local').resolve()
    if not output.is_relative_to(local) or output.suffix != '.ivf':
        parser.error('Choose a new .ivf file under this checkout’s local/ directory')
    print(f'{record(output, args.seconds, args.timing)} frames written to {output}')


if __name__ == '__main__':
    main()
