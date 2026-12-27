"""Three extensions of Wayland for the mouse. The library of Wayland does not know them, so they are described here.

One tells how far the mouse moves, one keeps its pointer inside a window, and one shows a normal pointer.
"""
import ctypes
from ctypes import POINTER, c_char_p, c_int, c_void_p


class _Message(ctypes.Structure):
    _fields_ = [("name", c_char_p), ("types", c_char_p), ("interfaces", c_void_p)]


class _Interface(ctypes.Structure):
    _fields_ = [("name", c_char_p), ("version", c_int), ("question_count", c_int), ("questions", POINTER(_Message)),
                ("event_count", c_int), ("events", POINTER(_Message))]


def _extension(name, questions, events=()):
    """Describes something that the library does not know. Every question and every event has a name and its types."""
    def table(messages):
        return (_Message * len(messages))(*((name, types, ctypes.addressof(NO_INTERFACES)) for name, types in messages))

    return _Interface(name, 1, len(questions), table(questions), len(events), table(events))


# The library looks here for more about the values, but it does not need that
NO_INTERFACES = (c_void_p * 8)()

EXTENSIONS = {
    "zwp_relative_pointer_manager_v1": _extension(b"zwp_relative_pointer_manager_v1", [
        (b"destroy", b""), (b"get_relative_pointer", b"no")]),
    "zwp_relative_pointer_v1": _extension(b"zwp_relative_pointer_v1", [(b"destroy", b"")], [
        (b"relative_motion", b"uuffff")]),
    "zwp_pointer_constraints_v1": _extension(b"zwp_pointer_constraints_v1", [
        (b"destroy", b""), (b"lock_pointer", b"noo?ou"), (b"confine_pointer", b"noo?ou")]),
    "zwp_confined_pointer_v1": _extension(b"zwp_confined_pointer_v1", [
        (b"destroy", b""), (b"set_region", b"?o")], [
        (b"confined", b""), (b"unconfined", b"")]),
    "wp_cursor_shape_manager_v1": _extension(b"wp_cursor_shape_manager_v1", [
        (b"destroy", b""), (b"get_pointer", b"no"), (b"get_tablet_tool_v2", b"no")]),
    "wp_cursor_shape_device_v1": _extension(b"wp_cursor_shape_device_v1", [
        (b"destroy", b""), (b"set_shape", b"uu")]),
}
