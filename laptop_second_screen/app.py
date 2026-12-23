"""The command line. Reads what the user wants and does that one thing."""
import signal
import sys

from . import STOP, __version__, files, log, settings

HELP = f"""Laptop Second Screen {__version__}

  laptop-second-screen install main     set up the laptop you work on, and show a code
  laptop-second-screen install second   set up the laptop that becomes the screen, and ask for the code
  laptop-second-screen install          set this laptop up again after you moved the app
  laptop-second-screen toggle           turn the second screen on or off
  laptop-second-screen remove           take the app out of this laptop
"""


def main():
    try:
        _do(sys.argv[1:])
    except settings.SetupProblem as problem:
        # KEEP this number. It tells the service not to try again.
        log(problem)
        sys.exit(78)


def _do(words):
    match words:
        case ["--version"]:
            print(__version__)
        case ["run"]:
            _run_service()
        case ["toggle"]:
            from .setup import install
            install.toggle()
        case ["install", "main" | "second" as role]:
            _pair(role)
        case ["install"]:
            from .setup import install
            install.install(settings.load()["role"])
        case ["remove"]:
            # KEEP this working without the settings, because they may be the reason to remove the app
            from .setup import install
            install.remove()
        case _:
            sys.exit(HELP)


def _run_service():
    """What the background service runs."""
    signal.signal(signal.SIGTERM, lambda *_: STOP.set())

    # The name in process lists. Linux keeps the first 15 letters.
    with open("/proc/self/comm", "w", encoding="ascii") as name:
        name.write("laptop-second-screen")

    mine, key = settings.load(), files.load_key()
    if not mine["role"] or not key:
        raise settings.SetupProblem("this laptop is not set up yet")

    # Load only the half that this laptop needs. That saves memory.
    if mine["role"] == "main":
        from .main_laptop.service import run
        run(key, mine)
    else:
        from .second_laptop.service import run
        run(key)


def _pair(role):
    """Sets this laptop up with a new code. The main laptop shows it, and the second one asks for it."""
    from .network import pairing
    from .setup import install
    code = pairing.new_code() if role == "main" else input("The code from the main laptop: ")
    key = pairing.key_from(code)
    if not key:
        raise settings.SetupProblem("that is not a complete code, it has 12 letters and numbers")

    files.save_key(key)
    settings.save(role=role)
    install.install(role)
    if role == "main":
        print(f'Now run this app on the second laptop with "install second", and type this code:\n\n    {code}\n')
    else:
        print("Done. The screen appears when both laptops are on.")
