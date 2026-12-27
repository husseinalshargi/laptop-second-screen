"""Starts an invisible KDE desktop with throwaway settings, so a check can use the real KDE without touching yours."""
import glob
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time

# A message bus of its own that does not start other programs, so KDE's portals and wallet stay out of it
BUS = """<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen><policy context="default">
<allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>"""

# This is only set inside the invisible desktop
FOLDER = sys.argv[1] if len(sys.argv) > 1 else ""


def run_inside(script, screens=1):
    """Runs a script in a new invisible desktop. Returns true when the script says that it passed."""
    with tempfile.TemporaryDirectory(prefix="laptop-second-screen-check-") as folder:
        # Give everything in there its own empty folders
        env = {name: value for name, value in os.environ.items() if name not in ("DISPLAY", "WAYLAND_DISPLAY")}
        for name in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR"):
            env[name] = f"{folder}/{name}"
            os.mkdir(env[name], mode=0o700)

        # A systemctl that does nothing, so no real service is started or stopped
        with open(f"{folder}/systemctl", "w", encoding="ascii") as stand_in:
            stand_in.write("#!/bin/sh\n")
        os.chmod(f"{folder}/systemctl", 0o700)
        env["PATH"] = f"{folder}:{env['PATH']}"

        with open(f"{folder}/bus.conf", "w", encoding="ascii") as bus:
            bus.write(BUS)

        # On most laptops KDE draws with the chip in the processor, and the app needs its pictures there
        for chip in glob.glob("/sys/class/drm/renderD*"):
            if os.path.basename(os.path.realpath(f"{chip}/device/driver")) in ("i915", "xe", "amdgpu"):
                env["KWIN_RENDER_NODES"] = f"/dev/dri/{os.path.basename(chip)}"

        # KDE sets this when somebody signs in. Without it, KWin does not know which programs may share the screen.
        env["XDG_MENU_PREFIX"] = "plasma-"

        # Lets the checks take pictures of the desktop
        env["KWIN_SCREENSHOT_NO_PERMISSION_CHECKS"] = "1"

        # KWin writes what our small scripts print into its log. Fedora switches such messages off by itself.
        env |= {"QT_LOGGING_RULES": "kwin_scripting.debug=true;js.debug=true", "QT_FORCE_STDERR_LOGGING": "1"}
        with open(f"{folder}/kwin.log", "w", encoding="utf-8") as log:
            subprocess.run(["dbus-run-session", f"--config-file={folder}/bus.conf", "--", "kwin_wayland", "--virtual",
                            "--width", "1920", "--height", "1080", "--output-count", str(screens), "--no-lockscreen",
                            "--no-global-shortcuts", "--exit-with-session",
                            f"{sys.executable} -B {os.path.abspath(script)} {folder}"],
                           env=env, stderr=log, timeout=600, check=False)
        if os.path.exists(f"{folder}/passed"):
            return True
        with open(f"{folder}/kwin.log", encoding="utf-8") as log:
            print("The end of KWin's log:\n" + log.read()[-1500:])
        return False


def passed():
    open(f"{FOLDER}/passed", "w", encoding="ascii").close()


def tell_kwin(script):
    """Runs a small script inside KWin and returns what it printed."""
    name = f"check{secrets.token_hex(4)}"
    path = f"{FOLDER}/{name}.js"
    with open(path, "w", encoding="utf-8") as file:
        file.write(f'print("{name} start"); {script}\nprint("{name} end");')
    kwin = ["busctl", "--user", "call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting"]
    subprocess.run([*kwin, "loadScript", "ss", path, name], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([*kwin, "start"], check=True)

    # Wait up to three seconds for the answer in the log
    for _ in range(60):
        time.sleep(0.05)
        with open(f"{FOLDER}/kwin.log", encoding="utf-8") as log:
            if answer := re.search(f"{name} start\n(.*?)[^\n]*{name} end", log.read(), re.S):
                return answer[1].strip().removeprefix("js: ")
    raise RuntimeError("KWin did not answer")


def look(window_name):
    """What is on the desktop now, and what KWin knows about one window."""
    desktop = json.loads(tell_kwin("""print(JSON.stringify({
        current: workspace.currentDesktop.name,
        all: workspace.desktops.map(d => d.name),
        active: workspace.activeWindow ? workspace.activeWindow.resourceClass : "nothing",
        windows: workspace.windowList().map(w => ({
            name: w.resourceClass, desktops: w.desktops.map(d => d.name), full: w.fullScreen, hidden: w.skipTaskbar,
            layer: w.layer, size: [w.frameGeometry.width, w.frameGeometry.height]}))}))"""))
    return desktop, next((window for window in desktop["windows"] if window["name"] == window_name), {})
