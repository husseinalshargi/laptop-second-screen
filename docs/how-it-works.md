# How it works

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
    Note over M,S: both send a heartbeat every second
```

When the heartbeats stop for 5 seconds, the other laptop is gone. The main laptop then removes the extra screen and starts looking again.

## The folders

| Folder | What is in it |
|---|---|
| `main_laptop/` | the service that looks for the second laptop, asks KDE for the extra screen and sends its picture |
| `second_laptop/` | the service that waits for the main laptop and shows the picture |
| `network/` | the encrypted connection, the pairing code, and how the laptops find each other |
| `video/` | the encoders and decoders, and the fix for pink blocks |
| `kde/` | everything that talks to KDE: screens, D-Bus and the settings that the app changes |
| `setup/` | installing missing packages, putting the app into a laptop and taking it out again |

`app.py` is the command line, `settings.py` has all settings, and `files.py` keeps the key and small facts.

## What must not change

Comments that start with `KEEP` mark these places in the code.

| Keep | Or else |
|---|---|
| the app's ID | KDE asks for permission again and forgets where the screen was |
| one connection for everything, with heartbeats from the picture loop | the picture can freeze without anybody noticing |
| the hidden rows for full colour video | pink blocks at the top that follow the mouse |
| `is-live=true` on both ends of the video | the last letter you type shows up late |
| sending the last H.264 picture twice | the same, on laptops without H.265 |
| `acceptfocus` and `layer` in the window rule | KDE jumps to the picture, or its panel covers it |
| `closeable` in the window rule | the second laptop waits for minutes when its user signs out |
| saving the permission after every start | KDE asks every time |
| waiting for `has_room()` before every picture | the picture gets later and later on a slow network |
| only the text of an error, not the error itself | about 90 MB of graphics memory stay behind after every connection |
| `KillMode=process` in the service | an old mount stays behind after every stop |
| the window rule list away from KDE 6.8 and newer | KDE deletes the user's own window rules |
| the numbers in `pairing.py` | the same code gives two different keys |

## What we tried and did not keep

| Idea | Why not |
|---|---|
| SRT for the video | it got stuck after the first lost packet, while the other connection stayed fine |
| KRdp, KDE's own remote desktop | it never sends the mouse pointer for an extra screen |
| `vah264lpenc`, Intel's H.264 encoder that saves power | it can crash the graphics chip |
| a KWin script to place the window | it took the keyboard away from the window in use |

## Testing

```bash
python3 -m unittest discover tests/unit    # fast, no KDE needed
python3 tests/real/picture_check.py        # the second laptop's side in an invisible KDE desktop
python3 tests/real/hardware_check.py       # every encoder, and the best decoder for each kind of video
```

GitHub runs the first line on every system from the README, after it has installed the packages there for real. It also
makes and shows video there with the processor.

Run the last two after a change to the video. They find pictures that are late, missing, damaged or in the wrong place.
`hardware_check.py` uses your real graphics chip, so save your work before you run it.
