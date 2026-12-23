"""The command line. Reads what the user wants and does that one thing."""
import signal
import sys

from . import STOP, __version__, files, log, settings
from .setup import packages

HELP = f"""Laptop Second Screen {__version__}

  laptop-second-screen install          set this laptop up, also after you moved or updated the app
  laptop-second-screen install main     pair again with a new code, on the laptop you work on
  laptop-second-screen install second   pair again with a new code, on the laptop that becomes the screen
  laptop-second-screen toggle           turn the second screen on or off
  laptop-second-screen remove           take the app out of this laptop
"""

QUESTION = """
Which laptop is this?

    1  the one you work on
    2  the one that becomes the second screen
"""


def main():
    try:
        _do(sys.argv[1:])
    except settings.SetupProblem as problem:
        # KEEP this number. It tells the service not to try again.
        log(problem)
        sys.exit(78)
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped.")


def _do(words):
    match words:
        case ["--version"]:
            print(__version__)
        case ["install"]:
            _set_up()
        case ["install", "main" | "second" as role]:
            _set_up(role)
        case ["run"]:
            packages.check()
            _run_service()
        case ["toggle"]:
            packages.check()
            from .setup import install
            install.toggle()
        case ["remove"]:
            # KEEP this working without the settings, because they may be the reason to remove the app
            packages.check()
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


def _set_up(role=None):
    """Sets this laptop up. With a role, it is always paired again."""
    packages.prepare()
    from .setup import install
    install.check_kde()

    # A laptop that is paired already stays paired, for example after an update
    current = settings.load()["role"]
    if not role and current and files.load_key():
        install.install(current)
        print(f'Done, and still paired. For a new code, run this app with "install {current}".')
        return

    if not role:
        print(QUESTION)
        role = _ask("Type 1 or 2: ", {"1": "main", "2": "second"}.get)
    _pair(role)


def _pair(role):
    """Pairs this laptop with a new code. The main laptop shows it, and the second one asks for it."""
    from .network import pairing
    from .setup import install
    if role == "main":
        code = pairing.new_code()
        key = pairing.key_from(code)
    else:
        key = _ask("The code from the main laptop, 12 letters and numbers: ", pairing.key_from)

    files.save_key(key)
    settings.save(role=role)
    install.install(role)
    if role == "main":
        print(f"\nDone. Now do the same on the other laptop, and type this code there:\n\n    {code}\n")
    else:
        print("\nDone. Now look at the main laptop, where KDE asks if the app may create a screen.")


def _ask(question, understand):
    """Asks until the answer makes sense, and returns what it means."""
    while not (meaning := understand(input(question).strip())):
        pass
    return meaning
