<div align="center">

<img src="laptop_second_screen/setup/templates/icon.svg" width="96" alt="">

# Laptop Second Screen

**Turn a spare laptop into a wireless second monitor for KDE Plasma.**<br>
It appears by itself when both laptops are on.

[Install](#install) · [Use it](#use-it) · [Problems](#problems) · [How it works](docs/how-it-works.md)

<img src="docs/demo.svg" width="860" alt="A chat window is dragged from the main laptop to the second laptop">

</div>

## What you get

- **A real extra screen.** Drag windows to it, and put it on the left or right, like any monitor.
- **Nothing to do every day.** Turn the second laptop on and the screen is there. Turn it off and it is gone.
- **Patient.** When the network stops for a few seconds, the screen and your windows stay where they are.
- **Work from both sides.** If you want, the mouse and the keyboard of the second laptop also work for the main one.
- **More than one.** Add as many laptops as you have. Each one has its own switch.
- **Sharp text.** It sends full colour and the exact size of the second laptop's screen.
- **Private.** Everything stays inside your own network and is encrypted.
- **Light.** The graphics chip does the work, and nothing is sent while nothing moves. It needs about 180 MB of memory
  while a screen is on, and about 70 MB while it waits.

## Install

You need two laptops in the same network, both with KDE Plasma 6.3 or newer, Wayland and Python 3.13 or newer. Arch, CachyOS,
Manjaro, Debian 13, Kubuntu 26.04, Fedora 44 and openSUSE Tumbleweed have that. KDE neon still has an older Python. AMD chips
and ARM laptops are experimental.

**1. [Download the app](https://github.com/husseinalshargi/laptop-second-screen/releases/latest/download/Laptop-Second-Screen-x86_64.AppImage) on both
laptops and open it.** KDE asks once if it may run. Then the app installs what is missing and shows its window.

**2. On the laptop you work on,** stay under **Share** and click **Add a laptop**. It shows a code.

**3. On the other laptop,** choose **Receive** and type the code.

**4. Back on the first laptop,** KDE asks if the app may create a screen. Keep the tick at the bottom, so it does not ask
again, and click the virtual screen in the list.

<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/code-dark.png">
  <img src="docs/code-light.png" width="560" alt="The window shows a code with twelve letters on a beam of light between two laptops">
</picture>

</div>

That is all. From now on, the screen appears by itself when both laptops are on.

<details>
<summary>Install it in a terminal</summary>

This line downloads the app, puts it into the folder `Applications` in your home and opens it. It is the same on both
laptops, and it also brings an update.

```bash
curl -fsSL https://raw.githubusercontent.com/husseinalshargi/laptop-second-screen/main/install.sh | sh
```

</details>

## Use it

The app has an icon in KDE's bar, next to the clock. Click it to see your desk. An open laptop is on, a closed one is off,
and a half open one is not there at the moment. You can close the window, and everything keeps running.

A laptop either shares or receives. When you change that, the laptops of the other mode go off, but they stay paired.

<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/window-dark.png">
  <img src="docs/window-light.png" width="560" alt="The window with three laptops. One is on, and one is turned off.">
</picture>

</div>

| | |
|---|---|
| Turn a laptop on or off | click its switch, or the laptop itself |
| Turn all of them on or off | press <kbd>Meta</kbd> + <kbd>Shift</kbd> + <kbd>P</kbd> on either laptop |
| Put a screen on the other side | click the three dots next to the switch |
| Click and type from the second laptop | click the gear and turn on "Can click and type here" |
| Change the keys or the picture quality, or do not start it when you sign in | click the gear |

On the second laptop, the picture has its own virtual desktop called "Second screen". Your own windows stay on the other
one, so you can still use that laptop. When you open a program while you look at the picture, KDE takes you to that other
desktop.

When the second laptop may click and type, it is like one more mouse and keyboard of the main laptop, so everybody who sits
there can use the main laptop. There is one pointer for both. Push it over the edge to get to the next screen, and click
into a window before you type. The <kbd>Meta</kbd> key and KDE's own shortcuts stay with the second laptop, so you can
always go back to its own desktop.

To update the app, download it again and open it on both laptops. They stay paired.

## Problems

**The laptops do not find each other**

- On openSUSE, the firewall keeps them apart. Run this on both laptops:
  ```bash
  sudo firewall-cmd --permanent --add-service=kdeconnect --add-service=mdns && sudo firewall-cmd --reload
  ```
  Any other firewall has to let TCP port 1715 in on the second laptop.
- Many routers can keep wireless devices apart. The setting is called AP isolation or client isolation, and guest networks
  usually have it on.
- A VPN can block the local network. Most of them have a switch for that, often called local network sharing.

**The picture often stands still for a few seconds**

The network stopped, and the app waits for it. A Wi-Fi extender between the laptops can be the reason. A cable to one of
them helps. Or turn on the hotspot of the main laptop in KDE's network menu, and connect the second laptop to it.

**The processor is busy**

- On Arch and openSUSE, an Intel chip needs the package `intel-media-driver`.
- Fedora leaves out the parts for this kind of video. [RPM Fusion](https://rpmfusion.org) has them: `intel-media-driver`
  for Intel, `mesa-va-drivers-freeworld` for AMD.

**The picture is not sharp**

- Before version 6.8, KDE makes every extra screen 1920x1080. A second laptop with another screen has to scale that.
- A second laptop that cannot show H.265 gets normal video colours. Small coloured text is a bit softer then.

**The second laptop is locked or dark when the picture comes**

KDE locks a laptop that nobody uses. The app turns its screen on, but it cannot type your password. You can turn the lock
off in KDE's settings under Screen Locking.

**Others can read my notifications when I share my screen in a call**

KDE hides them for every shared screen or for none. It takes the second screen for a shared one and would hide them all day,
so the app turns that off. Turn on Do Not Disturb before a call.

**KDE asks for permission every time**

The tick at the bottom of its question was off. Leave it on the next time.

**The second laptop does not click or type**

Both laptops need version 1.1 or newer. And KDE's question may still be open on the main laptop.

**KDE asks every time if the second laptop may click and type**

The KDE of Debian 13 cannot remember the answer. Turn the switch off if you do not need it.

**KDE asks again and again, but no screen comes**

Before version 6.8, KDE never turns the second screen on again after somebody turned it off in KDE's display settings or with
<kbd>Meta</kbd> + <kbd>P</kbd>. Run this, and then sign out and in. It waits until KDE has ended, and then it makes KDE forget
that. Other monitors that you have turned off are on again after it, too.

```bash
systemd-run --user sh -c "pidwait -u $USER -x kwin_wayland; sed -i '/\"lidClosed\": true/,/]/! s/\"enabled\": false/\"enabled\": true/' ~/.config/kwinoutputconfig.json"
```

**Something else**

This shows what the app says. If it does not help you, put it into
[an issue](https://github.com/husseinalshargi/laptop-second-screen/issues).

```bash
journalctl --user -e -u 'app-io.github.husseinalshargi.LaptopSecondScreen*'
```

## Remove it

This takes the app out of a laptop. It also deletes its settings and brings back what it changed in KDE. After that you can
delete the file.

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
