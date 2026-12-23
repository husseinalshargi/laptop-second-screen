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

You need two laptops in the same network, both with KDE Plasma 6.3 or newer and Wayland. Arch, CachyOS, Manjaro, Debian 13,
Kubuntu 26.04, Fedora 43 and openSUSE Tumbleweed have that. AMD chips and ARM laptops are experimental.

**1. On the laptop you work on,** paste this into a terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/husseinalshargi/laptop-second-screen/main/install.sh | sh
```

It installs what is missing and asks which laptop this is. Type `1`, and it shows a code. If the terminal does not know
`curl`, run `sudo apt install curl` first.

**2. On the other laptop,** paste the same line. Type `2`, and then the code.

**3. Back on the first laptop,** KDE asks if the app may create a screen. Keep the tick, so it does not ask again, and
click **Share**.

That is all. From now on, the screen appears by itself when both laptops are on.

To update the app, paste the line again on both laptops.

<details>
<summary>Install without the script</summary>

Download the app from [Releases](https://github.com/husseinalshargi/laptop-second-screen/releases) on both laptops and put
it where it can stay. Then run this on both. It asks the same questions.

```bash
chmod +x Laptop-Second-Screen-x86_64.AppImage
./Laptop-Second-Screen-x86_64.AppImage install
```

</details>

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
- Maybe the code has a typing mistake. Type it again on the second laptop:
  ```bash
  ~/Applications/Laptop-Second-Screen-x86_64.AppImage install second
  ```
- The second laptop's firewall has to let TCP port 1715 in. It is part of KDE Connect's range, so many systems have it
  open already. On openSUSE, run this on both laptops:
  ```bash
  sudo firewall-cmd --permanent --add-service=kdeconnect --add-service=mdns && sudo firewall-cmd --reload
  ```

**The processor is busy**

- On Arch and openSUSE, an Intel chip needs the package `intel-media-driver`.
- Fedora leaves out the parts for this kind of video. [RPM Fusion](https://rpmfusion.org) has them: `intel-media-driver`
  for Intel, `mesa-va-drivers-freeworld` for AMD.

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

The app is in the folder `Applications` in your home. After you moved it to another folder, run it once with the word
`install`.

To take it out of a laptop, run it with the word `remove` and then delete it. This also deletes its settings and brings
back what it changed in KDE:

```bash
~/Applications/Laptop-Second-Screen-x86_64.AppImage remove
```

## Build it yourself

```bash
git clone https://github.com/husseinalshargi/laptop-second-screen
cd laptop-second-screen
packaging/build-appimage.sh
```

[How it works](docs/how-it-works.md) explains the code, how to test it, and what must not change.

## License

[MIT](LICENSE). Use it, change it, share it.
