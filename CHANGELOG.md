# Changes

## 1.1.3

- The main laptop's own screen stays on when the second one comes. After sleep, KDE sometimes still thinks that the lid is
  closed. Then it turned the own screen off, and the whole desktop moved to the second laptop.

## 1.1.2

- On the second laptop, nothing hides behind the picture anymore. When you open a program there, KDE takes you to the other
  desktop with it. KDE's start menu and the search come up above the picture.

## 1.1.1

- When the connection ends, the second laptop has its own mouse back at once. Before, the mouse could be stuck for some
  seconds and then invisible, for example over the old picture after a Wi-Fi break, or while KDE's desktop was busy.

## 1.1.0

- **The second laptop can click and type.** Turn that on in the settings of the main laptop, behind the gear, and allow
  it in KDE. Then its mouse and its keyboard work like one more mouse and keyboard of the main laptop, on all screens.
  Both laptops need this version for it.
- With two second laptops, both screens no longer end up on the same place when the laptops come at the same moment.
- Debian and Kubuntu may ask for your password once after this update, because the app needs one more small package.

## 1.0.2

This one is the result of a long search for bugs.

- On Kubuntu 26.04, a part of KDE could hang, and then no app could share a screen until the next sign-in. The app does not
  use that part anymore.
- When you stop sharing in KDE's own menu, the second screen really stays off.
- After a crash of PipeWire, which brings the pictures, the second screen comes back by itself, and it is not late.
- A new monitor or another scale no longer leaves a hole between the screens. Two laptops that are never on together keep
  their sides. After this update, every extra screen goes to its side once more. If you had put it somewhere else in KDE's
  settings, do that again.
- A second laptop that has gone dark turns its screen on when the picture comes. With a monitor beside it, the picture is on
  its main screen, except on Debian 13.
- Debian and Kubuntu get all packages that are missing, also on a fresh system. Fedora Kinoite gets a command that works
  there.
- A laptop that you pair again takes its old place.
- After you change the network, the laptops find each other sooner. Before, that could take more than a minute. The app also
  works in more networks, for example in homes that only use IPv6 and in some universities.
- Opening the window is calm, and everything on the desk moves together. Before, the laptops flew in from the left.
- In the popup of KDE's bar, a longer message no longer hides the switch of its laptop, also with a big font.
- The window says what is wrong when another user of the laptop already has the app, when a click did not work, and when a
  system is too old for the app.

## 1.0.1

- Changing between Share and Receive moves to the side, like between two pages. Before, the code field lay on top of the
  laptops for a moment.
- The field for the code can no longer get any keys while it is hidden.

## 1.0.0

Everything is in one window now.

- Open the app, and it installs itself. Under Share, a laptop shows a code. Under Receive, the other one types it.
- An icon in KDE's bar shows if the second screen is on.
- As many laptops as you have, each one with its own switch and its own side.
- A break in the network no longer takes the screen away. The picture stands still for a moment, and your windows stay.
- Settings for the picture quality, the keys, and if it starts when you sign in.
- The main laptop checks what the second one says about its screen. Before, somebody who had already paired a laptop with
  yours could use this to read and write your files. So please update.

Coming from version 0.1? Open the new version on both laptops. They stay paired, and KDE asks once more for the screen.
If you had changed the keys, change them once more in the settings.

## 0.1.1

- One line installs the app, the same on both laptops. It brings the missing packages and asks what it needs to know.
- Signing out, restarting or turning off the second laptop no longer waits for minutes.

## 0.1.0

The first version.

- An extra KDE screen on another laptop in the same network
- Appears and disappears by itself when the second laptop turns on or off
- Encrypted, and paired with a code of 12 letters
- Uses Intel and NVIDIA chips, or the processor alone. AMD chips and ARM laptops are experimental.
