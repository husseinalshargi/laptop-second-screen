# How it works

## One screen

```mermaid
sequenceDiagram
    participant S as Second laptop
    participant M as Main laptop
    participant K as KDE on the main laptop
    S->>S: announces itself on the network
    M->>S: connects, with the shared key
    S->>M: my screen size, and the kinds of video I can show
    M->>M: picks the best encoder that works
    M->>K: please create an extra screen of this size
    M->>S: this kind of video is coming
    S->>M: ready
    loop whenever something changes on the extra screen
        K->>M: a new picture
        M->>S: the picture as video
    end
    opt the user of the main laptop has allowed it
        S->>M: the mouse goes this far, a click, a key
        M->>K: please do the same
    end
    Note over M,S: both send a heartbeat every second
```

When the heartbeats stop for 5 seconds, the connection is broken. Both laptops then wait 20 seconds for each other. The
extra screen stays open, so no window moves, and the second laptop keeps the last picture. After that, both give up, and
the main laptop goes on looking.

A laptop that is turned off says goodbye. Then nobody waits for it.

## Clicking and typing from the second laptop

It is off until the user turns the switch in the settings on. Then KDE asks once more, because this is a permission of its
own.

For KDE, the second laptop is then one more mouse and one more keyboard. So there is one pointer for both laptops, it can go
to all screens, and keys go to the window that is in use. The second laptop only listens over the picture. Its own pointer
is hidden there and stays inside, and it comes back as soon as the connection ends.

Clicks and keys do not wait for the pictures. The thread that reads from the network passes them on right away. As long as
a key is down, the second laptop keeps saying that it is there. When the network hangs, the main laptop lets go of the key.

## The whole app

```mermaid
flowchart LR
    W[The window and the icon<br>a part of Plasma] -- D-Bus --> A[The app's service<br>20 MB]
    A -- starts, turns on and off --> L1[Service for laptop 1]
    A -- starts, turns on and off --> L2[Service for laptop 2]
    L1 -- encrypted --> K[kitchen]
    L2 -- encrypted --> T[attic]
    L1 -. what it is doing .-> S[systemd]
    L2 -. what it is doing .-> S
    S -. every change .-> A
```

Every paired laptop has its own number, and with it its own folder, service and ID. So one laptop can have a problem while
the others go on. On a second laptop it looks the same, only that its one service shows a picture and makes none.

Only the app's service starts with the desktop, and it starts the laptops that are on. So one switch in the settings is
enough to keep all of it off until somebody opens the app or presses the keys. If a laptop is on or off is a fact that the
app remembers. systemd only says what its service is doing.

The app's service also puts the extra screens on their sides, because it is the only one that knows all of them.

Pairing means that both laptops get the same key. The main laptop makes up a code, and both make the key from it. A new
laptop has no name until both have met. If nobody types the code, the app forgets that laptop again.

The same app is on both laptops. The main laptop is the one that shares, and the second laptop the one that receives. An
app that does one of them turns the laptops of the other mode off.

## The folders

| Folder | What is in it |
|---|---|
| `main_laptop/` | the service that looks for the second laptop, asks KDE for the extra screen and sends its picture. `hand.py` clicks and types for the second laptop. |
| `second_laptop/` | the service that waits for the main laptop and shows the picture. `ears.py` hears the mouse and the keyboard over it. |
| `network/` | the encrypted connection, the pairing code, and how the laptops find each other |
| `video/` | the encoders and decoders, and the fix for pink blocks |
| `kde/` | the screens of KDE, the settings that the app changes, and what happens to other windows beside the picture |
| `window/` | the service that works for the window. The window itself is in `window/plasma/`. |
| `setup/` | installing missing packages, putting the app into a laptop, and the services of the paired laptops |

`app.py` is the command line, `laptops.py` knows all paired laptops, `status.py` is how a service says what it is doing, and
`settings.py` has everything that people can set.

## What must not change

Comments that start with `KEEP` mark these places in the code.

| Keep | Or else |
|---|---|
| the app's ID | KDE asks for permission again and forgets where the screens were |
| a different ID for each laptop | KDE mixes up the screens of two laptops |
| the hidden menu entry of each laptop | KDE does not accept its ID and asks for permission every time |
| one connection for everything, with heartbeats from the picture loop | the picture can freeze without anybody noticing |
| the hidden rows for full colour video | pink blocks at the top that follow the mouse |
| `is-live=true` on both ends of the video | the last letter you type shows up late |
| sending the last H.264 picture twice | the same, on laptops without H.265 |
| `acceptfocus` and `above` in the window rule | KDE jumps to the picture, or its panel covers it |
| the picture no higher than KDE's panel | it also covers the start menu and the search |
| `windows.js`, which runs inside KWin | programs open behind the picture, where nobody sees them |
| `closeable` in the window rule | the second laptop waits for minutes when its user signs out |
| saving the permission after every start | KDE asks every time |
| waiting for `has_room()` before every picture | the picture gets later and later on a slow network |
| the look at the own screen right after an extra one has come | after sleep, KDE can turn the own screen off, and everything moves to the second laptop |
| a new player for every connection on the second laptop | a decoder that is stuck stays stuck |
| the goodbye, and that the other laptop closes first after it | the other laptop looks at an old picture for 20 seconds |
| only the text of an error, not the error itself | about 90 MB of graphics memory stay behind after every connection |
| the wish of the recorder, and the look at the screen before it starts | when the screen is gone, it can record the camera |
| the check of every click and key on the main laptop | the other laptop can send anything into KDE |
| forgetting what the second laptop did while KDE was still asking | old clicks and keys happen minutes later, all at once |
| how far the mouse goes, and not where it is | it cannot leave the extra screen |
| showing the second laptop's own pointer again before the video ends | its user thinks that the mouse is broken |
| only one request to keep that pointer inside the picture | KDE closes the line, and the picture is gone |
| no keyboard for a picture that is not on the screen yet | KDE jumps to the picture |
| giving libei's events back | KDE never answers, and no click arrives |
| `KillMode=process` in the service | an old mount stays behind after every stop |
| the window rule list away from KDE 6.8 and newer | KDE deletes the user's own window rules |
| only texts between the window and its service | the window does not work in KDE before 6.8 |
| the version in the path of the window's files | after an update, the icon opens the old window until the next sign-in |
| the numbers in `pairing.py` | the same code gives two different keys |

## When a new KDE changes something

This is what the app uses from KDE, and what still works when one of them breaks.

| From KDE | For what | When it breaks |
|---|---|---|
| the ScreenCast portal | the extra screen | there is no extra screen, and the window says why |
| the RemoteDesktop portal and libei | clicking and typing from the second laptop | the picture goes on, and the log says why |
| `kscreen-doctor` | the side of the extra screen | it appears where KDE puts it |
| window rules, virtual desktops and effects of KWin | the picture's own place on the second laptop | the picture is a normal full screen window |
| scripts of KWin | the user's own windows on the second laptop | a program that opens on the picture's desktop is behind it |
| `kwriteconfig6`, `kreadconfig6` | the settings of KDE that the app changes | the installation says so |
| `kbuildsycoca6` | KDE sees the menu entry at once | the installation says so |
| KWin's text about its version | the size of the extra screen before 6.8 | the app thinks that it is a new one |
| the ScreenSaver service | the second laptop stays awake | it goes to sleep as usual |
| `kpackagetool6`, `plasmawindowed` and the D-Bus module of Plasma | the window and the icon | the screens and the keys go on |
| the shortcut in the menu entry | the keys | the switch in the window |

When KDE or PipeWire crashes while a screen is on, the app makes a new one a few seconds later. On some systems before
KDE 6.8, the portal hangs after a crash of PipeWire, and only a new sign-in helps.

The window depends on KDE the most, so nothing else needs it.

## What we tried and did not keep

| Idea | Why not |
|---|---|
| SRT for the video | it got stuck after the first lost packet, while the other connection stayed fine |
| KRdp, KDE's own remote desktop | it never sends the mouse pointer for an extra screen |
| the portal's own calls for the mouse and the keyboard | they swap up and down, a step of the wheel is only one pixel, and they need five times more of the processor |
| holding the second laptop's own pointer in one place | in KDE 6.8, other apps then end up with a mouse that is stuck (KDE's bug 524426) |
| `vah264lpenc`, Intel's H.264 encoder that saves power | it can crash the graphics chip |
| the portal's own connection to the pictures | some versions of the portal hang for ever then, and no app can share a screen |
| a KWin script to place the window | it took the keyboard away from the window in use |
| a window made with PySide | it is a very big package on some systems, and Plasma can show a window without it |

## Testing

```bash
python3 -m unittest discover tests/unit    # fast, no KDE needed

# Clicks and types in the window, with a stand-in for the app's service
QT_QPA_PLATFORM=offscreen /usr/lib/qt6/bin/qmltestrunner -input tests/window

python3 tests/real/picture_check.py        # the second laptop's side in an invisible KDE desktop
python3 tests/real/window_check.py         # the whole app, with two pretend laptops, in an invisible KDE desktop
python3 tests/real/pair_check.py           # two invisible desktops find each other and pair, like two real laptops
python3 tests/real/random_check.py         # both sleep, crash and turn off at random, and have to find together again
python3 tests/real/looks_check.py          # the window in every situation, without a screen
python3 tests/real/hardware_check.py       # every encoder, and the best decoder for each kind of video
```

After every merge to `main`, GitHub makes a whole computer out of every system from the README, with KDE and systemd. The
app installs itself there, and then all of these run, except the ones for the picture and the random game. The invisible
desktop of Debian 13 cannot make extra screens, so some of them are left out there.

Run the two checks for the picture and the hardware after a change to the video. They find pictures that are late, missing,
damaged or in the wrong place. The random game is for changes to the services and the connection.
`hardware_check.py` uses your real graphics chip, so save your work before you run it.
