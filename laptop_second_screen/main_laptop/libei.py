"""The small part of libei that the app needs. With it, KDE takes a program for one more mouse and one more keyboard.

It has nothing for Python, so this calls its C functions.
"""
import ctypes
import itertools
import time
from ctypes import c_bool, c_char_p, c_double, c_int, c_int32, c_uint32, c_uint64, c_void_p

# What a device can do
POINTER, KEYBOARD, SCROLL, BUTTON = 1, 4, 16, 32

# What KDE tells us
DISCONNECT, SEAT_ADDED, DEVICE_REMOVED, DEVICE_RESUMED = 2, 3, 6, 8

FUNCTIONS = {
    "ei_new_sender": (c_void_p, c_void_p),
    "ei_configure_name": (None, c_void_p, c_char_p),
    "ei_setup_backend_fd": (c_int, c_void_p, c_int),
    "ei_dispatch": (None, c_void_p),
    "ei_now": (c_uint64, c_void_p),
    "ei_unref": (c_void_p, c_void_p),
    "ei_get_event": (c_void_p, c_void_p),
    "ei_event_get_type": (c_int, c_void_p),
    "ei_event_get_seat": (c_void_p, c_void_p),
    "ei_event_get_device": (c_void_p, c_void_p),
    "ei_event_unref": (c_void_p, c_void_p),
    "ei_device_has_capability": (c_bool, c_void_p, c_int),
    "ei_device_start_emulating": (None, c_void_p, c_uint32),
    "ei_device_pointer_motion": (None, c_void_p, c_double, c_double),
    "ei_device_button_button": (None, c_void_p, c_uint32, c_bool),
    "ei_device_scroll_delta": (None, c_void_p, c_double, c_double),
    "ei_device_scroll_discrete": (None, c_void_p, c_int32, c_int32),
    "ei_device_keyboard_key": (None, c_void_p, c_uint32, c_bool),
    "ei_device_frame": (None, c_void_p, c_uint64),
}


class Devices:
    """The mouse and the keyboard that KDE gives us. KEEP all calls in one thread, because libei allows no other."""

    def __init__(self):
        try:
            self._ei = ctypes.CDLL("libei.so.1")
        except OSError:
            raise RuntimeError("the package libei is missing") from None
        for name, (result, *arguments) in FUNCTIONS.items():
            function = getattr(self._ei, name)
            function.restype, function.argtypes = result, arguments

        self._context = self._ei.ei_new_sender(None)
        self._devices, self._starts = {}, itertools.count(1)

    def connect(self, line):
        """Waits until KDE has brought both. `line` is the open line to KDE from the portal."""
        self._ei.ei_configure_name(self._context, b"Laptop Second Screen")
        if self._ei.ei_setup_backend_fd(self._context, line):
            raise RuntimeError("KDE does not answer to libei")
        end = time.monotonic() + 5
        while len(self._devices) < 2:
            if time.monotonic() > end:
                raise RuntimeError("KDE has no mouse and no keyboard for libei")
            self.look()
            time.sleep(0.01)

    def close(self):
        self._ei.ei_unref(self._context)

    def look(self):
        """Handles what KDE has said. KEEP calling this before every use, because KDE sometimes makes new devices."""
        self._ei.ei_dispatch(self._context)
        while event := self._ei.ei_get_event(self._context):
            what, device = self._ei.ei_event_get_type(event), self._ei.ei_event_get_device(event)
            if what == DISCONNECT:
                raise RuntimeError("KDE has closed the line to libei")
            if what == SEAT_ADDED:
                # This function takes as many values as we want, up to an empty one
                self._ei.ei_seat_bind_capabilities(
                    c_void_p(self._ei.ei_event_get_seat(event)), *map(c_int, (POINTER, KEYBOARD, SCROLL, BUTTON)),
                    c_void_p(None))
            elif what == DEVICE_RESUMED:
                self._ei.ei_device_start_emulating(device, next(self._starts))
                self._devices |= {kind: device for kind in (POINTER, KEYBOARD)
                                  if self._ei.ei_device_has_capability(device, kind)}
            elif what == DEVICE_REMOVED:
                self._devices = {kind: other for kind, other in self._devices.items() if other != device}

            # KEEP this. KDE waits for ever until we give some of the events back.
            self._ei.ei_event_unref(event)

    def move(self, x, y):
        self._do("ei_device_pointer_motion", POINTER, x, y)

    def button(self, code, down):
        self._do("ei_device_button_button", POINTER, code, down)

    def scroll(self, x, y):
        self._do("ei_device_scroll_delta", POINTER, x, y)

    def wheel(self, x, y):
        self._do("ei_device_scroll_discrete", POINTER, x, y)

    def key(self, code, down):
        self._do("ei_device_keyboard_key", KEYBOARD, code, down)

    def _do(self, name, kind, *values):
        # When KDE makes a new one, there is none for a moment
        if device := self._devices.get(kind):
            getattr(self._ei, name)(device, *values)
            self._ei.ei_device_frame(device, self._ei.ei_now(self._context))
