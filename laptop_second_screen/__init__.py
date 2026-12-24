"""The app's name and version, the stop signal and the log."""
import threading

__version__ = "0.1.1"

APP_NAME = "Laptop Second Screen"

# KEEP this ID. KDE saves the screen permission, the screen position and the shortcut under it.
# With a new ID, KDE forgets all of them and asks for permission again.
APP_ID = "io.github.husseinalshargi.LaptopSecondScreen"

# Set when the background service is asked to stop, and when it has to look at its settings again
STOP = threading.Event()
NEW_SETTINGS = threading.Event()


def log(*words):
    """Writes a line to the service's log."""
    print(*words, flush=True)
