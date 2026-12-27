// KWin, KDE's window manager, runs this while the picture is on the screen. The picture covers KDE's panel and every
// program on its own desktop, so nobody would see what the user opens there.
const APP = "io.github.husseinalshargi.LaptopSecondScreen";

function lookAfter(window) {
    const picture = workspace.windowList().find(it => it.resourceClass === APP);
    if (!picture) {
        return;
    }
    if (window && (window.normalWindow || window.dialog) && window !== picture) {
        rescue(window, picture);
    } else if (!window || window.desktopWindow || window === picture) {
        // Nothing else is in use now. KDE's start menu brings the panel to the front, and the picture covers it again.
        workspace.raiseWindow(picture);
    }
}

// Takes a program to another desktop, and the user with it
function rescue(window, picture) {
    const covered = picture.desktops[0];
    const other = workspace.desktops.find(desktop => desktop !== covered);

    // On a monitor beside the picture, nothing covers the window. And one that is on all desktops has an empty list.
    if (!other || window.output !== picture.output || !window.desktops.includes(covered)) {
        return;
    }

    // KEEP this order. A window loses the keyboard when it leaves the desktop that the user is on.
    const inUse = window === workspace.activeWindow;
    window.desktops = [covered, other];
    if (inUse) {
        workspace.currentDesktop = other;
        workspace.activeWindow = window;
    }
    window.desktops = [other];
}

workspace.windowAdded.connect(lookAfter);
workspace.windowActivated.connect(lookAfter);
workspace.windowList().forEach(lookAfter);
