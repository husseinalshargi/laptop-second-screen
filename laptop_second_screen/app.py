"""The command line. Reads what the user wants and does that one thing."""
import signal
import subprocess
import sys

from . import APP_NAME, NEW_SETTINGS, STOP, __version__, log
from .laptops import Laptop
from .settings import SetupProblem
from .setup import packages, placing
from .status import PROBLEM, tell

HELP = f"""{APP_NAME} {__version__}

  laptop-second-screen           open the window
  laptop-second-screen toggle    turn all second screens on or off
  laptop-second-screen remove    take the app out of this laptop
"""


def main():
    words = sys.argv[1:]
    try:
        _do(words)
    except SetupProblem as problem:
        log(problem)

        # After a double click there is no terminal
        if not words:
            _show(problem)

        # KEEP this number. It tells the service not to try again.
        sys.exit(78)
    except KeyboardInterrupt:
        sys.exit("\nStopped.")
    except Exception as problem:
        # Nobody has thought of this one, but the user still has to see something
        if not words:
            _show(f"Something went wrong: {problem}")
        raise


def _do(words):
    match words:
        case [] | ["install"]:
            # The first time, with a new version, and when a package is gone, the app first goes into the laptop
            if words or not (packages.are_there() and placing.is_installed()):
                _install()
            from .setup import services
            services.open_window()
        case ["--version"]:
            print(__version__)
        case ["run"]:
            packages.check()
            _name_process()

            # KEEP this first. The screens have to come even when a new KDE has broken the window.
            from .setup import services
            services.start_laptops()
            from .window.service import run
            run()
        case ["run", number]:
            packages.check()
            _name_process()
            _run_laptop(Laptop(int(number)))
        case ["toggle"]:
            packages.check()
            from .setup import services
            services.toggle()
        case ["remove"]:
            packages.check()
            from .setup import install
            install.remove()
        case _:
            sys.exit(HELP)


def _install():
    packages.prepare()
    from .setup import install
    install.check_kde()
    placing.settle()
    install.install()


def _show(problem):
    """Shows a problem in a window, or in a notification when this KDE has no program for such windows."""
    try:
        subprocess.run(["kdialog", "--title", APP_NAME, "--error", str(problem)], check=False)
    except FileNotFoundError:
        packages.notify(str(problem))


def _name_process():
    """Sets the name that process lists show. Linux keeps the first 15 letters."""
    with open("/proc/self/comm", "w", encoding="ascii") as name:
        name.write("laptop-second-screen")


def _run_laptop(laptop):
    """What the background service of one paired laptop runs."""
    signal.signal(signal.SIGTERM, lambda *_: STOP.set())
    signal.signal(signal.SIGUSR1, lambda *_: NEW_SETTINGS.set())

    # Load only the half that this laptop needs. That saves memory.
    try:
        if not laptop.key():
            raise SetupProblem("this laptop is not paired")
        if laptop.settings()["role"] == "main":
            from .main_laptop.service import run
        else:
            from .second_laptop.service import run
        run(laptop)
    except SetupProblem as problem:
        # The window shows this later, when the service has ended
        laptop.remember("problem", str(problem))
        tell(PROBLEM, problem)
        raise
    except Exception as problem:
        # systemd starts it again. The window shows meanwhile why nothing happens.
        tell(PROBLEM, problem)
        raise
