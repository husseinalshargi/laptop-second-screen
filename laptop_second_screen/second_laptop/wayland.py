"""The app's own line to KDE. On it, the app hears what the mouse and the keyboard do over the window of GStreamer.

GStreamer itself does not listen to them. The library for this line has nothing for Python, so this calls its C
functions.
"""
import ctypes
import os
import threading
from ctypes import CFUNCTYPE, c_char_p, c_int, c_int32, c_uint32, c_void_p

from .extensions import EXTENSIONS

# KDE sends numbers with a part behind the point as whole numbers
PARTS = 256

# What this line needs from KDE, and the newest version that this file knows
WANTED = {"wl_seat": 8, "zwp_relative_pointer_manager_v1": 1, "zwp_pointer_constraints_v1": 1,
          "wp_cursor_shape_manager_v1": 1}

# The numbers of the questions that this line asks. They are a fixed part of Wayland.
SYNC, GET_REGISTRY = 0, 1
BIND = 0
GET_POINTER, GET_KEYBOARD = 0, 1
SET_CURSOR = 0
GET_RELATIVE_POINTER = 1
KEEP_INSIDE, UNTIL_THE_END, LET_OUT = 2, 2, 0
GET_SHAPES = 1
SET_SHAPE, ARROW = 1, 1

# What a laptop can have
MOUSE, KEYBOARD = 1, 2

FUNCTIONS = {
    "wl_display_connect": (c_void_p, c_char_p),
    "wl_display_disconnect": (None, c_void_p),
    "wl_display_create_queue": (c_void_p, c_void_p),
    "wl_display_dispatch_queue": (c_int, c_void_p, c_void_p),
    "wl_display_roundtrip_queue": (c_int, c_void_p, c_void_p),
    "wl_display_flush": (c_int, c_void_p),
    "wl_event_queue_destroy": (None, c_void_p),
    "wl_proxy_create_wrapper": (c_void_p, c_void_p),
    "wl_proxy_wrapper_destroy": (None, c_void_p),
    "wl_proxy_set_queue": (None, c_void_p, c_void_p),
    "wl_proxy_add_listener": (c_int, c_void_p, c_void_p, c_void_p),
    "wl_proxy_destroy": (None, c_void_p),
}


class Line:
    """Tells `ears` everything that happens over the window. This comes from a thread of its own."""

    def __init__(self, ears):
        self._ears = ears
        self._closing = False
        try:
            self._wayland = ctypes.CDLL("libwayland-client.so.0")
            self._gstreamer = ctypes.CDLL("libgstreamer-1.0.so.0")
            self._window = ctypes.CDLL("libgstwayland-1.0.so.0")
        except OSError as error:
            raise RuntimeError(f"a library is missing: {error}") from None
        for name, (result, *arguments) in FUNCTIONS.items():
            function = getattr(self._wayland, name)
            function.restype, function.argtypes = result, arguments

        # Everything that KDE knows from us, and the Python functions that it calls. KEEP them as long as the line.
        self._things, self._functions = {}, []

        # The number of the last time when the mouse came over the picture, and if the user can see its pointer there.
        # KEEP the lock. The connection can end in the same moment in which somebody pulls out the mouse.
        self._visit, self._pointer_is_visible = None, False
        self._lock = threading.Lock()

        self._display = self._wayland.wl_display_connect(None)
        if not self._display:
            raise RuntimeError("KDE does not answer")

        # Our own queue, because GStreamer has another one on the same line
        self._queue = self._wayland.wl_display_create_queue(self._display)
        self._start = self._wayland.wl_proxy_create_wrapper(self._display)
        self._wayland.wl_proxy_set_queue(self._start, self._queue)
        registry = self._ask("wl_registry", self._start, GET_REGISTRY, None)
        self._listen(registry, ([c_uint32, c_char_p, c_uint32], self._on_offer), ([c_uint32], _nothing))
        self._wayland.wl_display_roundtrip_queue(self._display, self._queue)
        self._thread = threading.Thread(target=self._wait_for_events, daemon=True)
        self._thread.start()
        if missing := WANTED.keys() - self._things.keys():
            self.close()
            raise RuntimeError(f"KDE lacks {', '.join(missing)}")

    def lend(self, pipeline):
        """Lets GStreamer make its window on this line. Do this before the start of the pipeline."""
        # KEEP this in C. In Python, only a copy of the context would get the line.
        self._window.gst_wl_display_handle_context_new.restype = c_void_p
        context = c_void_p(self._window.gst_wl_display_handle_context_new(c_void_p(self._display)))
        self._gstreamer.gst_element_set_context(c_void_p(hash(pipeline)), context)
        self._gstreamer.gst_mini_object_unref(context)

    def works(self):
        return self._thread.is_alive()

    def show_pointer(self):
        """From now on, the user sees the own mouse pointer of this laptop again, and it can leave the picture."""
        self._pointer_is_visible = True
        self._set_pointer()
        if inside := self._things.get("zwp_confined_pointer_v1"):
            self._tell(inside, LET_OUT)
            self._forget("zwp_confined_pointer_v1")
            self._wayland.wl_display_flush(self._display)

    def close(self):
        """KEEP this after the end of the pipeline, because its window is on this line."""
        self._closing = True

        # The answer to this wakes up our thread
        self._ask("wl_callback", self._start, SYNC, None)
        self._wayland.wl_display_flush(self._display)
        self._thread.join(2)
        if self._thread.is_alive():
            return
        self._forget(*list(self._things))
        self._wayland.wl_proxy_wrapper_destroy(self._start)
        self._wayland.wl_event_queue_destroy(self._queue)
        self._wayland.wl_display_disconnect(self._display)

    def _wait_for_events(self):
        # It returns a negative number when KDE is gone
        while not self._closing and self._wayland.wl_display_dispatch_queue(self._display, self._queue) >= 0:
            pass

    def _ask(self, kind, thing, question, *values, version=None):
        """Asks KDE for a new thing of this kind, and returns it."""
        interface = EXTENSIONS.get(kind) or ctypes.c_char.in_dll(self._wayland, f"{kind}_interface")
        ask, more = self._wayland.wl_proxy_marshal_constructor, []
        if version:
            ask, more = self._wayland.wl_proxy_marshal_constructor_versioned, [c_uint32(version)]
        ask.restype = c_void_p

        # Without a fixed end, C needs to know the type of every value. Things and nothing are places in the memory.
        values = [c_void_p(value) if value is None or type(value) is int else value for value in values]
        self._things[kind] = ask(c_void_p(thing), c_uint32(question), ctypes.byref(interface), *more, *values)
        return self._things[kind]

    def _tell(self, thing, what, *values):
        """Tells KDE something that has no answer."""
        self._wayland.wl_proxy_marshal(c_void_p(thing), c_uint32(what), *values)

    def _listen(self, thing, *events):
        """Calls a function for each event of a thing. The events are in the order of Wayland, with their types."""
        def function(types, then):
            # Every event begins with two values that we do not need
            return CFUNCTYPE(None, c_void_p, c_void_p, *types)(lambda _data, _thing, *values: then(*values))

        functions = [function(*event) for event in events]
        table = (c_void_p * len(functions))(*(ctypes.cast(function, c_void_p) for function in functions))
        self._functions += functions, table
        self._wayland.wl_proxy_add_listener(thing, table, None)

    def _on_offer(self, number, name, version):
        """KDE has something with this name."""
        kind = name.decode()
        if kind not in WANTED or kind in self._things:
            return
        version = min(version, WANTED[kind])
        thing = self._ask(kind, self._things["wl_registry"], BIND, c_uint32(number), c_char_p(name), c_uint32(version),
                          None, version=version)
        if kind == "wl_seat":
            self._listen(thing, ([c_uint32], self._on_devices), ([c_char_p], _nothing))

    def _on_devices(self, there):
        """The mouse or the keyboard has come or gone. Both go for a moment when the user looks at a text terminal."""
        if not there & MOUSE:
            self._forget("zwp_relative_pointer_v1", "wp_cursor_shape_device_v1", "wl_pointer")
            self._ears.on_mouse_gone()
        elif "wl_pointer" not in self._things:
            self._listen_to_mouse()
        if not there & KEYBOARD:
            self._forget("wl_keyboard")
            self._ears.on_keyboard_gone()
        elif "wl_keyboard" not in self._things:
            self._listen_to_keyboard()

    def _forget(self, *kinds):
        with self._lock:
            for kind in kinds:
                if thing := self._things.pop(kind, None):
                    self._wayland.wl_proxy_destroy(thing)

    def _listen_to_mouse(self):
        ears, number, way = self._ears, c_uint32, c_int32
        mouse = self._ask("wl_pointer", self._things["wl_seat"], GET_POINTER, None)
        self._listen(
            mouse,
            ([number, c_void_p, way, way], self._on_enter),
            ([number, c_void_p], lambda *_: ears.on_mouse_gone()),
            ([number, way, way], _nothing),
            ([number] * 4, lambda _serial, _time, code, down: ears.on_button(code, bool(down))),
            ([number, number, way], lambda _time, axis, value: ears.on_scroll(axis, value / PARTS)),
            ([], ears.on_complete),
            ([number], _nothing),
            ([number, number], _nothing),
            ([number, way], _nothing),
            ([number, way], ears.on_wheel))

        # KEEP this instead of the third event above. It goes on when the mouse is at the edge of the screen, and this
        # is how it gets to the other screens of the main laptop.
        ways = self._ask("zwp_relative_pointer_v1", self._things["zwp_relative_pointer_manager_v1"],
                         GET_RELATIVE_POINTER, None, mouse)
        self._listen(ways, ([number, number, way, way, way, way],
                            lambda _high, _low, x, y, *_raw: ears.on_move(x / PARTS, y / PARTS)))
        self._ask("wp_cursor_shape_device_v1", self._things["wp_cursor_shape_manager_v1"], GET_SHAPES, None, mouse)

    def _listen_to_keyboard(self):
        ears, number = self._ears, c_uint32
        self._listen(
            self._ask("wl_keyboard", self._things["wl_seat"], GET_KEYBOARD, None),
            ([number, c_int, number], lambda _form, layout, _size: os.close(layout)),
            ([number, c_void_p, c_void_p], _nothing),
            ([number, c_void_p], lambda *_: ears.on_keyboard_gone()),
            ([number] * 4, lambda _serial, _time, code, down: ears.on_key(code, bool(down))),
            ([number] * 5, _nothing),
            ([c_int32, c_int32], _nothing))

    def _on_enter(self, serial, window, _x, _y):
        """The mouse is over the picture now."""
        self._visit = serial
        self._set_pointer()

        # It stays inside as long as the picture has the keyboard. Otherwise it would soon be on a monitor beside this
        # laptop, or open things in the corners of the screen.
        # KEEP it free to move inside. KDE can also hold it in one place, but in KDE 6.8 other apps then end up with a
        # mouse that is stuck (KDE's bug 524426).
        # KEEP this to one time for each window, also when the mouse was gone. KDE closes the line after a second one.
        if window and not self._pointer_is_visible and "zwp_confined_pointer_v1" not in self._things:
            self._ask("zwp_confined_pointer_v1", self._things["zwp_pointer_constraints_v1"], KEEP_INSIDE, None, window,
                      self._things["wl_pointer"], None, c_uint32(UNTIL_THE_END))
            self._wayland.wl_display_flush(self._display)

    def _set_pointer(self):
        """The one of the main laptop is in the picture, so this laptop's own one is only in the way there."""
        with self._lock:
            shapes = self._things.get("wp_cursor_shape_device_v1")
            if not shapes or self._visit is None:
                return
            if self._pointer_is_visible:
                self._tell(shapes, SET_SHAPE, c_uint32(self._visit), c_uint32(ARROW))
            else:
                self._tell(self._things["wl_pointer"], SET_CURSOR, c_uint32(self._visit), c_void_p(None), c_int32(0),
                           c_int32(0))
            self._wayland.wl_display_flush(self._display)


def _nothing(*_values):
    """For events that do not matter here. Wayland needs a function for each of them."""
