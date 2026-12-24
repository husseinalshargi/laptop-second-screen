"""How the second laptop shows the video. It knows several ways and uses the best ones that work."""
import os
from collections import namedtuple

from .pipeline import FULL_COLOUR, H264, H265, Gst, works

SAMPLES = f"{os.path.dirname(os.path.abspath(__file__))}/samples"

Decoder = namedtuple("Decoder", "kind steps convert")

# Intel and AMD first, then NVIDIA, then the processor. Only the first group that works is used.
GROUPS = [
    [
        Decoder(FULL_COLOUR, ["h265parse", "vah265dec"], "vapostproc"),
        Decoder(H265, ["h265parse", "vah265dec"], "vapostproc"),
        Decoder(H264, ["h264parse", "vah264dec"], "vapostproc"),
    ], [
        Decoder(FULL_COLOUR, ["h265parse", "nvh265dec"], "videoconvert"),
        Decoder(H265, ["h265parse", "nvh265dec"], "videoconvert"),
        Decoder(H264, ["h264parse", "nvh264dec"], "videoconvert"),
    ], [
        Decoder(H264, ["h264parse", "avdec_h264"], "videoconvert"),
        Decoder(H264, ["h264parse", "openh264dec"], "videoconvert"),
    ],
]


def find_working():
    """The kinds of video this laptop can show, each with its decoder. Empty when there is none."""
    for group in GROUPS:
        able = {}
        for decoder in group:
            if decoder.kind not in able and can_show(decoder):
                able[decoder.kind] = decoder
        if able:
            return able
    return {}


def show(decoder, screen):
    """The steps that show the video in a full screen window on this screen."""
    # Before version 1.28, GStreamer cannot choose the screen. KDE then takes the one where the mouse is.
    place = f'fullscreen-output="{screen}"' if screen and Gst.version() >= (1, 28) else ""
    return [
        # KEEP block=true. If the decoder gets stuck, receiving stops too, and both laptops connect again.
        # KEEP max-buffers=1. More waiting pictures only make the screen late.
        entrance(decoder, "block=true max-bytes=0 max-buffers=1"),
        *decoder.steps,
        # KEEP this queue. When this laptop is too slow for a moment, it jumps to the newest picture.
        # Without it, the picture falls further and further behind.
        "queue max-size-buffers=1 max-size-bytes=0 max-size-time=0 leaky=downstream",
        decoder.convert,
        # KEEP sync=false, so every picture is shown right away
        f"waylandsink name=screen fullscreen=true sync=false {place}",
    ]


def can_show(decoder):
    """Tries the decoder with a small stored picture of its kind."""
    with open(f"{SAMPLES}/{decoder.kind}", "rb") as file:
        sample = file.read()

    # Some H.264 decoders only give a picture back when the next one arrives, so put it in twice
    return works([entrance(decoder), *decoder.steps, "appsink name=out sync=false"], sample, sample)


def entrance(decoder, options=""):
    codec = "h264" if decoder.kind == H264 else "h265"

    # KEEP is-live=true. Without it, the processor's decoder holds many pictures back.
    return (f"appsrc name=in is-live=true do-timestamp=true format=time {options} "
            f'caps="video/x-{codec},stream-format=byte-stream,alignment=au"')
