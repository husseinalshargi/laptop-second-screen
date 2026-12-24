"""How the main laptop turns the extra screen into video. It knows several ways and uses the best one that works.

The options here were found by testing. After a change, run tests/real/hardware_check.py.
"""
import re
from collections import namedtuple

from .header import hidden_rows, hide_rows
from .pipeline import FULL_COLOUR, H264, H265, Gst, works

# The most pictures per second. When nothing changes on the screen, none are sent.
RATE = 30

# KEEP b-frames at 0, because b-frames wait for later pictures.
# KEEP the distance between complete pictures big. They are large, and only the first one is needed.
# For Intel and AMD, target-usage goes from 1 (best quality) to 7 (fastest).
CHIP = "rate-control=vbr bitrate={kbit} b-frames=0 ref-frames=1 target-usage=6 key-int-max=1000"
NVIDIA = ("rc-mode=vbr bitrate={kbit} max-bitrate={kbit} bframes=0 gop-size=-1 "
          "preset=p2 tune=ultra-low-latency zerolatency=true")

# in_chip means that the pictures can stay inside the graphics chip. That is the fastest way.
Encoder = namedtuple("Encoder", "name kind in_chip steps")
ENCODERS = [
    # Intel and AMD. KEEP Intel's low power H.264 encoder (vah264lpenc) out of this list.
    # It can crash the whole graphics chip.
    Encoder("Intel chip, full colour", FULL_COLOUR, True, [
        "vapostproc add-borders=true", "video/x-raw(memory:VAMemory),format=VUYA,{size_with_hidden_rows}",
        f"vah265lpenc {CHIP}", "video/x-h265,profile=main-444"]),
    Encoder("Intel chip", H265, True, [
        "vapostproc", "video/x-raw(memory:VAMemory),format=NV12",
        f"vah265lpenc {CHIP}", "video/x-h265,profile=main"]),
    Encoder("Intel or AMD chip", H265, True, [
        "vapostproc", "video/x-raw(memory:VAMemory),format=NV12",
        f"vah265enc {CHIP}", "video/x-h265,profile=main"]),
    Encoder("Intel or AMD chip, older kind", H264, True, [
        "vapostproc", "video/x-raw(memory:VAMemory),format=NV12",
        f"vah264enc {CHIP}", "video/x-h264,profile=main"]),

    # NVIDIA
    Encoder("NVIDIA chip, full colour", FULL_COLOUR, False, [
        "videoconvert", "video/x-raw,format=Y444", f"nvh265enc {NVIDIA}", "video/x-h265,profile=main-444"]),
    Encoder("NVIDIA chip", H265, False, [
        "videoconvert", "video/x-raw,format=NV12", f"nvh265enc {NVIDIA}", "video/x-h265,profile=main"]),
    Encoder("NVIDIA chip, older kind", H264, False, [
        "videoconvert", "video/x-raw,format=NV12", f"nvh264enc {NVIDIA}", "video/x-h264,profile=main"]),

    # No usable chip, so the processor does the work. This is the slowest way.
    Encoder("processor", H264, False, [
        "videoconvert", "video/x-raw,format=I420",
        "x264enc tune=zerolatency speed-preset=ultrafast bitrate={kbit} key-int-max=1000",
        "video/x-h264,profile=main"]),
    Encoder("processor, second choice", H264, False, [
        "videoconvert", "video/x-raw,format=I420",
        "openh264enc complexity=low rate-control=bitrate bitrate={bit} gop-size=1000",
        "video/x-h264"]),
]


def choose(kinds, broken, last, meanwhile):
    """The first encoder that works here and makes a kind of video that the second laptop can show, or None."""
    for encoder in ENCODERS:
        meanwhile()
        if encoder.kind not in kinds or encoder.name in broken:
            continue

        # The one from last time needs no test. A test costs memory that the app does not give back.
        if encoder.name == last or can_encode(encoder):
            return encoder
    return None


def can_encode(encoder):
    """Tries the encoder with one small black picture."""
    size = 640, 368
    caps = f"video/x-raw,format=BGRx,width={size[0]},height={size[1]},framerate={RATE}/1"
    return works(encode(encoder, size, 5, caps), bytes(size[0] * size[1] * 4))


def capture(encoder, size, node):
    """The steps that take pictures of the extra screen from KDE."""
    memory = _chip_memory() if encoder.in_chip else "video/x-raw,format=BGRx"
    return [
        # KEEP the straight way to PipeWire. An app can also ask the portal for a connection, but some versions of it
        # then hang for ever, for example the one of Ubuntu 26.04.
        # KEEP the wish. Without it, a recorder whose screen is gone gets something else, like the camera.
        f'pipewiresrc path={node} do-timestamp=true stream-properties="wish,node.dont-fallback=true"',
        # KEEP the exact size. KDE makes the screen as big as we ask here, and it gets this wrong by itself.
        # KEEP max-buffers=1 and drop=true. Only the newest picture matters.
        "appsink name=out sync=false max-buffers=1 drop=true "
        f'caps="{memory},width={size[0]},height={size[1]},max-framerate={RATE}/1"',
    ]


def encode(encoder, size, max_mbit, caps=""):
    """The steps that turn those pictures into video."""
    width, height = size
    whole = height + 2 * hidden_rows(height)
    values = {"kbit": max_mbit * 1000, "bit": max_mbit * 1000000,
              "size_with_hidden_rows": f"width={width},height={whole},pixel-aspect-ratio=1/1"}
    codec = "h264" if encoder.kind == H264 else "h265"
    return [
        # KEEP is-live=true. Without it, the encoder holds two pictures back, and the last letter
        # you type only shows up when something else moves.
        "appsrc name=in is-live=true do-timestamp=true format=time" + (f' caps="{caps}"' if caps else ""),
        *(step.format(**values) for step in encoder.steps),
        # Cuts the video into single pictures
        f"{codec}parse config-interval=-1",
        f"video/x-{codec},stream-format=byte-stream,alignment=au",
        "appsink name=out sync=false",
    ]


def picture_bytes(encoder, size, sample):
    """The bytes to send for one encoded picture."""
    buffer = sample.get_buffer()
    data = buffer.extract_dup(0, buffer.get_size())

    # Only complete pictures have the header that needs our change
    if encoder.in_chip and encoder.kind == FULL_COLOUR and not buffer.has_flags(Gst.BufferFlags.DELTA_UNIT):
        try:
            return hide_rows(data, hidden_rows(size[1]))
        except ValueError:
            raise RuntimeError("the encoder made another kind of video than expected") from None
    return data


def _chip_memory():
    """The kinds of graphics memory that the encoder can read, so nothing has to be copied."""
    reader = Gst.ElementFactory.find("vapostproc")
    if not reader:
        raise RuntimeError("the video package for this graphics chip is gone")

    # Some chips add a number behind the name, others do not
    formats = {found for template in reader.get_static_pad_templates() if template.direction == Gst.PadDirection.SINK
               for found in re.findall(r"\b[AX]R24\b(?::0x[0-9a-f]+)?", template.get_caps().to_string())}

    # KEEP this check. GStreamer never comes back when it gets an empty list.
    if not formats:
        raise RuntimeError("this graphics chip cannot read KDE's pictures")
    return f"video/x-raw(memory:DMABuf),format=DMA_DRM,drm-format={{{','.join(sorted(formats))}}}"
