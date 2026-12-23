<div align="center">

<img src="laptop_second_screen/setup/templates/icon.svg" width="96" alt="">

# Laptop Second Screen

**Turn a spare laptop into a wireless second monitor for KDE Plasma.**<br>
It appears by itself when both laptops are on.

[Install](#install) · [Use it](#use-it) · [Settings](#settings) · [Problems](#problems) · [How it works](docs/how-it-works.md)

<img src="docs/demo.svg" width="860" alt="A chat window is dragged from the main laptop to the second laptop">

</div>

## What you get

- **A real extra screen.** Drag windows to it, and put it on the left or right, like any monitor.
- **Nothing to do every day.** Turn the second laptop on and the screen is there. Turn it off and it is gone.
- **Sharp text.** It sends full colour and the exact size of the second laptop's screen.
- **Private.** Everything stays inside your own network and is encrypted.
- **Light.** The graphics chip does the work, and nothing is sent while nothing moves. It needs about 160 MB of memory on
  each laptop.

## Install

You need KDE Plasma 6.3 or newer with Wayland on both laptops, and both in the same network. AMD chips and ARM laptops are
experimental.

**1. Install the packages** on both laptops. Many systems already have most of them.

| System | Command |
|---|---|
| Arch, CachyOS, Manjaro | `sudo pacman -S --needed python-gobject gst-plugin-pipewire gst-plugin-va gst-plugins-bad avahi` |
| Debian 13, Kubuntu 26.04 | `sudo apt install python3-gi gir1.2-gst-plugins-base-1.0 gstreamer1.0-pipewire gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly gstreamer1.0-libav` |
| Fedora 43, 44 | `sudo dnf install python3-gobject pipewire-gstreamer gstreamer1-plugins-bad-free gstreamer1-plugin-openh264 openh264` |
| openSUSE | `sudo zypper install python313-gobject typelib-1_0-Gst-1_0 typelib-1_0-GstApp-1_0 gstreamer-plugin-pipewire gstreamer-plugins-bad` |

**2. Download the app** from [Releases](https://github.com/husseinalshargi/laptop-second-screen/releases) on both
laptops, put it where it can stay, and make it executable:

```bash
chmod +x Laptop-Second-Screen-x86_64.AppImage
```

**3. On the laptop you work on:**

```bash
./Laptop-Second-Screen-x86_64.AppImage install main
```

It shows a code with 12 letters.

**4. On the laptop that becomes the screen:**

```bash
./Laptop-Second-Screen-x86_64.AppImage install second
```

Type the code. A moment later, KDE on the main laptop asks if the app may create a screen. Keep the tick that lets it do
this without asking next time, and click **Share**.

That is all. From now on it works by itself.

## Use it

| Keys | What happens |
|---|---|
| <kbd>Meta</kbd> + <kbd>Shift</kbd> + <kbd>P</kbd> | turns the second screen on or off, on either laptop |

You can change the keys in System Settings, under Keyboard and then Shortcuts.

On the second laptop, the picture has its own virtual desktop called "Second screen". Your own windows stay on the other
one, so you can still use that laptop.

## Settings

They are on the main laptop, in `~/.config/laptop-second-screen/settings.json`. Turn the second screen off and on after a
change.

| Setting | What it does | Default |
|---|---|---|
| `side` | where the extra screen appears, `"left"` or `"right"` | `"right"` |
| `max_mbit` | the most network speed the picture may use, in Mbit/s | `25` |

```json
{
  "role": "main",
  "side": "left",
  "max_mbit": 40
}
```

## Problems

**The laptops do not find each other**

- Check that both are in the same network. Guest networks often keep devices apart.
- The second laptop's firewall has to let TCP port 1715 in. It is part of KDE Connect's range, so many systems have it
  open already. On openSUSE, run this on both laptops:
  ```bash
  sudo firewall-cmd --permanent --add-service=kdeconnect --add-service=mdns && sudo firewall-cmd --reload
  ```
- On a plain Arch system, start the service that finds devices: `sudo systemctl enable --now avahi-daemon`

**The processor is busy**

- Fedora leaves out the parts that let the graphics chip make this video. [RPM Fusion](https://rpmfusion.org) has them:
  `intel-media-driver` for Intel, `mesa-va-drivers-freeworld` for AMD.

**The picture is not sharp**

- Before version 6.8, KDE makes every extra screen 1920x1080. A second laptop with another screen has to scale that.
- A second laptop that cannot show H.265 gets normal video colours. Small coloured text is a bit softer then.

**Something else**

- This shows what the app says:
  ```bash
  journalctl --user -e -u app-io.github.husseinalshargi.LaptopSecondScreen
  ```
- If that does not help, [open an issue](https://github.com/husseinalshargi/laptop-second-screen/issues).

## Move or remove it

After you moved the AppImage to another folder, run it once with the word `install`. To take it out of a laptop again, run
it with `remove`. That also deletes its settings and brings back what it changed in KDE.

## Build it yourself

```bash
git clone https://github.com/husseinalshargi/laptop-second-screen
cd laptop-second-screen
packaging/build-appimage.sh
```

[How it works](docs/how-it-works.md) explains the code, how to test it, and what must not change.

## License

[MIT](LICENSE). Use it, change it, share it.
