"""Installs the missing packages for real, and sees if the app then has everything it needs.

    python3 tests/real/packages_check.py

GitHub runs this on every system from the README. It installs without a question, so do not run it on your own laptop.
"""
import os
import subprocess
import sys

sys.path.insert(0, f"{os.path.dirname(os.path.abspath(__file__))}/../..")

from laptop_second_screen.setup import packages

# The parts of GStreamer that the app always uses, on every laptop
PARTS = ["pipewiresrc", "waylandsink", "h264parse", "h265parse", "videoconvert", "appsrc", "appsink"]

# How to tell each package manager not to ask
QUIET = {"pacman": "--noconfirm", "apt-get": "-y", "dnf": "-y", "zypper": "--non-interactive"}


def main():
    packages._as_admin = install_without_questions
    packages.install_missing()
    packages.check()

    # The second time, nothing may be missing anymore
    packages._as_admin = lambda command: sys.exit(f"This did not help: {command}")
    packages.install_missing()

    from laptop_second_screen.video.pipeline import Gst, prepare
    prepare()
    if missing := [part for part in PARTS if not Gst.ElementFactory.find(part)]:
        sys.exit(f"GStreamer lacks {', '.join(missing)}")
    print("The app has everything it needs.")


def install_without_questions(command):
    program, *rest = command.split()
    subprocess.run([program, QUIET[program], *rest], check=True)


if __name__ == "__main__":
    main()
