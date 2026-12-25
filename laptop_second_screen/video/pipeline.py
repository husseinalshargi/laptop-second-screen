"""What encoding and showing video have in common: GStreamer itself, and a way to try things for real."""
import glob
import os
import threading

import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstApp", "1.0")
from gi.repository import GLib, Gst, GstApp  # noqa: E402, F401  (GstApp gives the pipelines their push and pull)

from .. import log  # noqa: E402
from ..files import STATE  # noqa: E402

# The kinds of video, best first. In full colour, small coloured text stays sharp.
FULL_COLOUR = "h265-444"
H265 = "h265"
H264 = "h264"


def prepare():
    """Starts GStreamer. Do this once, before anything else here."""
    # KEEP this before Gst.init, or a start can take seconds. Other programs often rebuild
    # the list of video parts that they all share, so the app has its own list.
    os.makedirs(STATE, mode=0o700, exist_ok=True)
    os.environ["GST_REGISTRY"] = f"{STATE}/gstreamer.bin"

    # On a laptop with two graphics chips, the NVIDIA one would only cost memory and battery
    chips = {os.path.basename(os.path.realpath(path)) for path in glob.glob("/sys/class/drm/renderD*/device/driver")}
    for chip, driver in (("i915", "iHD"), ("xe", "iHD"), ("amdgpu", "radeonsi")):
        if chip in chips and "nvidia" in chips:
            os.environ.setdefault("LIBVA_DRIVER_NAME", driver)
    Gst.init(None)


def start(description, before=lambda pipeline: None):
    """Builds a pipeline from a list of steps and starts it. Raises an error if that does not work.

    `before` can change the pipeline right before the start.
    """
    pipeline = Gst.parse_launch(" ! ".join(description))
    before(pipeline)

    # KEEP this clock. PipeWire's own one goes back to zero when its session manager restarts, and then all pictures
    # come as late as the screen has been on.
    pipeline.use_clock(Gst.SystemClock.obtain())
    if pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
        problem = problem_with(pipeline) or "the video did not start"
        stop(pipeline)
        raise RuntimeError(problem)
    return pipeline


def stop(*pipelines):
    """Stops pipelines."""
    # A graphics driver that hangs would keep us here for ever, and PipeWire's part for half a minute when its screen is
    # gone. Then end the whole app, and systemd starts it again.
    rescue = threading.Timer(5, _give_up)
    rescue.daemon = True
    rescue.start()
    for pipeline in pipelines:
        if pipeline:
            pipeline.set_state(Gst.State.NULL)
    rescue.cancel()


def _give_up():
    log("the video hangs, so the app starts again")
    os._exit(1)


def works(description, *pictures):
    """Tries a pipeline for real: puts pictures in, and sees if one comes out within three seconds."""
    pipeline = None
    try:
        pipeline = start(description)
        for picture in pictures:
            pipeline.get_by_name("in").push_buffer(Gst.Buffer.new_wrapped(picture))
        return pipeline.get_by_name("out").try_pull_sample(3 * Gst.SECOND) is not None
    except (GLib.Error, RuntimeError):
        # A package is missing, or the chip cannot do this
        return False
    finally:
        stop(pipeline)


def has_picture(pipeline, name):
    """True when a picture has arrived at the last part of a pipeline. It stays there."""
    return pipeline.get_by_name(name).get_property("stats").get_value("rendered") > 0


def problem_with(*pipelines):
    """The first error in these pipelines, or None."""
    for pipeline in pipelines:
        message = pipeline.get_bus().pop_filtered(Gst.MessageType.ERROR | Gst.MessageType.EOS)
        if message:
            return message.parse_error()[0].message if message.type == Gst.MessageType.ERROR else "the video ended"
    return None
