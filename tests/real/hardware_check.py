"""Tries every encoder on this laptop with common screen sizes, and the best decoder for each kind of video.

    python3 tests/real/hardware_check.py            everything, takes about two minutes
    python3 tests/real/hardware_check.py NVIDIA     only the encoders with this word in their name

Each picture has to come out at once and look like the original. This also finds pink blocks.
"""
import math
import os
import random
import sys

sys.path.insert(0, f"{os.path.dirname(os.path.abspath(__file__))}/../..")

from laptop_second_screen.video import decoders, encoders
from laptop_second_screen.video.pipeline import H264, Gst, start, stop

# Common laptop screens. Some have a height that is not a multiple of 16, one has an odd width.
SIZES = [(1920, 1080), (1366, 768), (1600, 900), (1680, 1050), (1920, 1200), (2880, 1800)]
PICTURES = 20

# How much one spot of a picture may differ from the original, from 0 to 255. A pink block is far above this.
ALLOWED = 60


def main():
    Gst.init(None)
    wanted = " ".join(sys.argv[1:])
    able = find_decoders()
    for kind, decoder in able.items():
        print(f"this laptop can show {kind} with {decoder.steps[-1].split()[0]}")

    bad = 0
    for encoder in encoders.ENCODERS:
        for size in SIZES:
            if wanted not in encoder.name:
                break
            result = try_encoder(encoder, size, able)
            print(f"{encoder.name:32s} {encoder.kind:9s} {size[0]}x{size[1]:<5d} {result}", flush=True)
            bad += result.startswith("BAD")
            if result.startswith("not on this laptop"):
                break
    sys.exit(f"{bad} did not work" if bad else None)


def find_decoders():
    """The best working decoder for each kind of video."""
    able = {}
    for decoder in [decoder for group in decoders.GROUPS for decoder in group]:
        if decoder.kind not in able and decoders.can_show(decoder):
            able[decoder.kind] = decoder
    return able


def try_encoder(encoder, size, able):
    if not encoders.can_encode(encoder):
        return "not on this laptop"
    if encoder.kind not in able:
        return "works, but this laptop cannot show it"

    # GStreamer makes a mistake when it copies BGRx pictures of some widths into the chip. The app never does that,
    # because its pictures are in the chip already. So give the chip another form here.
    form = f"video/x-raw,format=BGRx,width={size[0]},height={size[1]},framerate=30/1"
    copy = start([f'appsrc name=in format=time caps="{form}"', "videoconvert",
                  f"video/x-raw,format={'Y444' if encoder.in_chip else 'BGRx'}", "appsink name=out sync=false"])
    maker = start(encoders.encode(encoder, size, 25))
    player = start([decoders.entrance(able[encoder.kind]), *able[encoder.kind].steps, "videoconvert",
                    "video/x-raw,format=BGRx", "appsink name=out sync=false"])
    try:
        return compare(encoder, size, copy, maker, player)
    finally:
        stop(copy, maker, player)


def compare(encoder, size, copy, maker, player):
    """Sends moving windows through the encoder and the decoder, one picture at a time."""
    worst = 0
    for number, original in enumerate(moving_windows(*size), 1):
        picture = Gst.Buffer.new_wrapped(original)
        picture.pts = number * Gst.SECOND // 30
        copy.get_by_name("in").push_buffer(picture)
        raw, shown = copy.get_by_name("out").try_pull_sample(Gst.SECOND), None

        # With H.264, the app sends the last picture once more, because some decoders wait for the next one
        for _ in range(2 if encoder.kind == H264 else 1):
            maker.get_by_name("in").push_sample(raw)
            encoded = maker.get_by_name("out").try_pull_sample(2 * Gst.SECOND)
            if not encoded:
                return f"BAD: the encoder held picture {number} back"
            player.get_by_name("in").push_buffer(Gst.Buffer.new_wrapped(encoders.picture_bytes(encoder, size, encoded)))
            shown = player.get_by_name("out").try_pull_sample(Gst.SECOND) or shown
        if not shown:
            return f"BAD: the decoder held picture {number} back"
        caps = shown.get_caps().get_structure(0)
        if (caps.get_value("width"), caps.get_value("height")) != size:
            return f"BAD: it came out as {caps.get_value('width')}x{caps.get_value('height')}"

        # The first pictures of a video are always a bit rough
        if number > 5:
            worst = max(worst, difference(original, shown, *size))
    return f"{'BAD' if worst > ALLOWED else 'ok'}: the worst spot differs by {worst} of 255"


def moving_windows(width, height):
    """Pictures of a busy desktop that moves in circles, because the pink blocks only appear with real movement."""
    choose, edge = random.Random(1), 100
    row_length = (width + edge) * 4
    canvas = bytearray(b"\x36\x2a\x28\xff" * ((width + edge) * (height + edge)))
    for _ in range(600):
        x, y = choose.randrange(width), choose.randrange(height)
        w, h = choose.choice([(9, 14), (60, 3), (240, 120), (24, 24)])
        colour = bytes([choose.randrange(256), choose.randrange(256), choose.randrange(256), 255])
        row = (colour * w)[:row_length - x * 4]
        for line in range(y, min(y + h, height + edge)):
            at = line * row_length + x * 4
            canvas[at:at + len(row)] = row
    for number in range(PICTURES):
        right, down = round(45 + 45 * math.sin(number / 4)), round(45 + 45 * math.cos(number / 6))
        starts = ((down + line) * row_length + right * 4 for line in range(height))
        yield b"".join(canvas[at:at + width * 4] for at in starts)


def difference(original, shown, width, height):
    """How much the most different spot of 64x64 pixels differs."""
    buffer = shown.get_buffer()
    shown = buffer.extract_dup(0, buffer.get_size())
    spots = {}
    for y in range(4, height, 8):
        for x in range(4, width, 8):
            at = (y * width + x) * 4
            pixel = sum(abs(original[at + i] - shown[at + i]) for i in range(3)) / 3
            spots.setdefault((x // 64, y // 64), []).append(pixel)
    return round(max(sum(spot) / len(spot) for spot in spots.values()))


if __name__ == "__main__":
    main()
