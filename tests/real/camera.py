"""Plays a camera for window_check.py. For PipeWire, it is the same as a real one."""
import os
import sys

from gi.repository import GLib

sys.path.insert(0, f"{os.path.dirname(os.path.abspath(__file__))}/../..")
from laptop_second_screen.video import pipeline

pipeline.prepare()

# KEEP it in this variable, or the camera is gone at once
CAMERA = pipeline.start(["videotestsrc is-live=true",
                         "video/x-raw,format=BGRx,width=1920,height=1080,framerate=30/1",
                         'pipewiresink mode=provide stream-properties="camera,media.class=Video/Source"'])
GLib.MainLoop().run()
