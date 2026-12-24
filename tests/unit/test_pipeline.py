"""Starting and stopping video, also when the graphics driver does not play along."""
import threading
import time
import unittest
from unittest import mock

from laptop_second_screen.video import pipeline
from laptop_second_screen.video.pipeline import Gst


class PipelineTest(unittest.TestCase):
    def setUp(self):
        Gst.init(None)

    def test_a_video_that_cannot_start_is_an_error(self):
        self.assertRaises(RuntimeError, pipeline.start, ["filesrc location=/does/not/exist", "fakesink"])

    def test_nobody_can_turn_back_the_clock(self):
        """PipeWire has its own one, and it starts again with zero when its session manager restarts."""
        video = pipeline.start(["fakesrc is-live=true", "fakesink"])
        self.addCleanup(pipeline.stop, video)
        self.assertEqual(video.get_pipeline_clock(), Gst.SystemClock.obtain())
        self.assertTrue(video.flags & Gst.PipelineFlags.FIXED_CLOCK, "no part of the video may bring its own clock")

    def test_works_tells_the_truth(self):
        entrance = 'appsrc name=in format=time caps="video/x-raw,format=BGRx,width=2,height=2,framerate=1/1"'
        self.assertTrue(pipeline.works([entrance, "appsink name=out"], bytes(16)))
        self.assertFalse(pipeline.works([entrance, "this-does-not-exist", "appsink name=out"], bytes(16)))

    def test_a_driver_that_hangs_ends_the_app(self):
        gave_up, timer = threading.Event(), threading.Timer
        stuck = mock.Mock(set_state=lambda state: gave_up.wait(2))
        with mock.patch.object(pipeline, "_give_up", gave_up.set), \
             mock.patch.object(threading, "Timer", lambda seconds, action: timer(seconds / 50, action)):
            pipeline.stop(stuck)
        self.assertTrue(gave_up.is_set())

    def test_a_normal_stop_does_not_end_the_app(self):
        with mock.patch.object(pipeline, "_give_up") as give_up:
            pipeline.stop(pipeline.start(["fakesrc num-buffers=1", "fakesink"]), None)
            time.sleep(0.05)
        give_up.assert_not_called()


if __name__ == "__main__":
    unittest.main()
