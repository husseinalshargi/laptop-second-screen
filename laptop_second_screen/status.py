"""What the service of a laptop is doing right now. The service tells systemd, and the window reads it there."""
import os
import socket
import subprocess

OFF = "off"
WAITING = "waiting"
ASKING = "asking"
ON = "on"
PROBLEM = "problem"

# More about WAITING: somebody was at the door, but with another code
OTHER_CODE = "other code"

# More about WAITING: the service has just started, the main laptop is here and asks KDE, or the connection broke
STARTING = "starting"
FOUND = "found"
BREAK = "break"


def tell(state, text=""):
    """The service calls this whenever something changes."""
    address = os.environ.get("NOTIFY_SOCKET")
    if not address:
        return

    # An address that starts with @ has no file. Python wants a zero there.
    if address.startswith("@"):
        address = "\0" + address[1:]
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as systemd:
        systemd.sendto(f"STATUS={state}: {text}".encode(), address)


def read(laptop):
    """What the window shows for this laptop: one of the words above, and more about it."""
    # Off is what the user wants, also when the service still needs a moment to end, or when it has crashed
    if not laptop.is_on():
        return OFF, ""
    state, said, more = _ask_systemd(laptop)
    if state == "failed":
        return PROBLEM, laptop.recall("problem")

    # It starts, maybe after a crash. Then only a problem that it talked about may still be true.
    if not said or (state != "active" and said != PROBLEM):
        return WAITING, STARTING
    return said, more


def runs(laptop):
    """False when a laptop is off, and also when it is on, but the app itself has not been started yet."""
    return laptop.is_on() and _ask_systemd(laptop)[0] != "inactive"


def _ask_systemd(laptop):
    """The state of the service, and the two parts of the last thing that it told."""
    answer = subprocess.run(["systemctl", "--user", "show", "--property=ActiveState,StatusText", laptop.service],
                            capture_output=True, text=True, check=False)
    facts = dict(line.split("=", 1) for line in answer.stdout.splitlines() if "=" in line)
    said, _, more = facts.get("StatusText", "").partition(": ")
    return facts.get("ActiveState", "inactive"), said, more
