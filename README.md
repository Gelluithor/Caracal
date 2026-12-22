<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/hero-dark.svg">
    <img src="docs/brand/hero-light.svg" width="860" alt="CARACAL">
  </picture>
</p>

<p align="center">
  Digital signage for Raspberry Pi 4/5 and PCs: a fullscreen player for web pages, Grafana dashboards, images,
  videos and IP cameras, with a web admin. Many screens are managed centrally with
  <a href="https://github.com/Gelluithor/Caracal-Fleet">CARACAL Fleet</a>.
</p>

<p align="center">
  <a href="https://github.com/Gelluithor/Caracal/releases/latest"><img src="https://img.shields.io/github/v/release/Gelluithor/Caracal?label=release&color=f98a12" alt="Latest release"></a>
  <a href="https://github.com/users/Gelluithor/packages/container/package/caracal-node"><img src="https://img.shields.io/badge/docker-ghcr.io%2Fgelluithor%2Fcaracal--node-2496ed?logo=docker&logoColor=white" alt="Docker image"></a>
  <img src="https://img.shields.io/badge/Raspberry%20Pi%204%2F5%20%C2%B7%20PC-supported-555?logo=raspberrypi&logoColor=white" alt="Raspberry Pi 4/5 and PCs">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Gelluithor/Caracal?color=555" alt="License"></a>
  <a href="#support"><img src="https://img.shields.io/badge/support-Bitcoin-f7931a?logo=bitcoin&logoColor=white" alt="Support with Bitcoin"></a>
</p>

<p align="center">
  <a href="https://gelluithor.dev/caracal/">Website</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#small-boards-raspberry-pi-4-with-1-gb">Small boards</a> ·
  <a href="docs/NOTIFICATIONS.md">Notifications</a> ·
  <a href="#security">Security</a> ·
  <a href="https://github.com/Gelluithor/Caracal-Fleet">CARACAL Fleet</a>
</p>

<p align="center">
  <img src="docs/caracal.gif" width="900" alt="CARACAL web administration: the screen now, freezing an item, what the TV shows, the playlist, the notification look and a test notification on the screen">
</p>

---

## How it fits together

```
 browser ──HTTP :8080──▶ CARACAL web admin (FastAPI, SQLite)
                              │ playlist, settings, notifications
                              ▼
 TV ◀──HDMI── Chromium player (fullscreen)  +  overlay (countdown bar, notifications)  +  mpv (cameras)
                              ▲
 Grafana, Alertmanager,  ─────┘ notification API (token)      watchers ──▶ Jira, GitLab, Zammad… (new items)
 Uptime Kuma, scripts

 optional: Fleet Agent ──local Fleet API──▶ the node, managed from CARACAL Fleet with many other screens
```

The device runs Docker and the X display; the web admin, the player and the overlay run in containers (or directly
on the system with the classic installation). Logins of websites are stored encrypted on the device only.

## Features

### Put anything on the screen

- **One playlist** of web pages, images, videos and IP cameras (RTSP, HTTP; ONVIF search, a grid of up to 9 streams
  played by mpv), in drag-and-drop order
- **Cameras from [Elenvar](https://gelluithor.dev/elenvar/)** (Hikvision recorders): paste one code and pick the cameras
  by their pictures, without addresses and passwords (*Playlist → Add → Cameras from Elenvar*, Elenvar 1.4 and newer)
- **Duration and zoom** per item, when adding, editing or live with a slider
- **Grafana collections:** all dashboards with a tag, read through Grafana's guest access on every cycle, so new
  dashboards show up by themselves
- **Websites behind a sign-in:** encrypted login profiles with automatic sign-in (log-in forms and HTTP
  Basic/Digest, the browser's pop-up), and automatic acceptance of common cookie banners
- **Dark mode** for the whole device or per item: the sites' own dark look, or forced dark for every page
- **Several on one screen:** 2 to 4 websites or widgets side by side (two, three, four, or one large and two small),
  each in a window of its own with the same logins as any other website
- **Permanent widgets:** a panel at the side (clock, weather, news, calendar, QR…) or a bar at the bottom with a running
  text stay on the screen next to the playlist (*Playlist → Permanent widgets*)
- **No flashes:** the picture on the screen stays until the next item is really drawn, so a dark room is not lit up by an
  empty white page between two websites
- **Where a page starts:** a website or a Grafana dashboard can start scrolled down. Set it on a live picture of the
  screen: the item stays on the TV, the wheel or the buttons scroll the real page, *Save this position*. Pages that
  scroll an inner panel (Grafana, web apps) work too, and the TV never shows a scroll bar
- **Screen off and on:** one button on the overview (or CARACAL Fleet, also by a schedule). The TV goes to standby
  over HDMI-CEC where it has it, the HDMI signal goes off, and nothing plays until the screen is on again; the
  overview says what the TV answered (or how to switch CEC on in the TV's settings)

- **Casting:** someone shows their own screen on the TV through a casting service on the device (Moonlight, an
  AirPlay receiver); the playlist waits under it and goes on by itself when the cast ends or the computer goes away
  (see [docs/CAST.md](docs/CAST.md))

### Control it live

- **Show or freeze** an item or a whole collection, skip to the next item, resume, or reload the page on the screen
- **Progress bar** at the bottom of the screen, a splash screen and a boot screen with the IP address
- **Restart** the player or the device from the admin UI

### Tell the room what's happening

- **On-screen notifications** from Grafana, Alertmanager, Uptime Kuma or your scripts through a token-protected API,
  shown one at a time from a queue, with your own look and sound per level
- **Watchers** that ask an app's API for new items: Zammad, Jira, Redmine, Freshdesk, GitLab, GitHub, Zabbix (new
  problems of a host group) or any JSON API, with any method, body and headers (JSON-RPC, GraphQL)
- **Read aloud:** the device reads notifications in English, Czech, Slovak, German or Polish, recognized
  by itself, with a natural voice (Supertonic 3, or Piper on slower boards; downloaded once) or a basic one (eSpeak NG);
  the text never leaves the device. In **quiet hours** only critical
  notifications make a sound
- Details and examples in [docs/NOTIFICATIONS.md](docs/NOTIFICATIONS.md)

### Keep running

- **Fullscreen watchdog**, and a website that keeps the screen black for five minutes gets the player restarted
- **Small boards:** runs on a Raspberry Pi 4 with 1 GB (see [below](#small-boards-raspberry-pi-4-with-1-gb))
- **Quick search** (Ctrl/⌘ K): type a few letters to put an item on the screen or to open a page
- **English and Czech** admin UI with dark mode and built-in help, in the same look as CARACAL Fleet

## Quick start

On Raspberry Pi OS Lite (64-bit), DietPi, Debian or Ubuntu (arm64, amd64), one command installs Docker, the X
display and the CARACAL containers:

```bash
curl -fsSL https://raw.githubusercontent.com/Gelluithor/Caracal/main/docker/install.sh | sudo bash
```

Open `http://<device-ip>:8080` and create the administrator. Options, updates and removal:
[docker/README.md](docker/README.md).

## Installation

### Docker (recommended)

The app, the player and the overlay run as containers from `ghcr.io/gelluithor/caracal-node` (arm64 and amd64).
The device only runs Docker, the X display and, optionally, the CARACAL Fleet Agent.

- **Without Fleet:** the one command above ([docker/install.sh](docker/install.sh)).
- **With CARACAL Fleet:** prepare an SD card in Fleet (zero-touch) or let Fleet install a Raspberry Pi over SSH.
  Fleet also updates the nodes and can create the administrator of the admin UI during the installation.
  A node installed without Fleet joins it later with *Add device → Fleet Agent only*.

### Classic installation (without Docker)

Installs CARACAL straight into the system (apt and systemd), on Raspberry Pi OS Lite or DietPi (Raspberry Pi 4/5):

```bash
git clone https://github.com/Gelluithor/Caracal.git
cd Caracal
sudo bash install.sh
```

Open `http://<device-ip>:8080` and create the administrator. Running `install.sh` again updates the application;
the data in `/var/lib/caracal` are kept. To remove CARACAL: `sudo bash uninstall.sh` (`--purge` also removes the
data). The Docker installation converts a classic one and keeps its data.

### Small boards (Raspberry Pi 4 with 1 GB)

CARACAL runs on a Raspberry Pi 4 with 1 GB of memory. On boards with up to 1.5 GB the player starts Chromium in its
low-end mode (fewer renderer processes, smaller caches, no background services) and restarts the browser between
two items when memory runs out; the countdown overlay draws at 30 frames per second. The installation (also the
one by CARACAL Fleet) turns on compressed swap in memory (zram) on boards with up to 2 GB. `CARACAL_LOW_MEMORY=1`
or `0` forces the mode on or off, `CARACAL_CHROMIUM_FLAGS` adds Chromium options, `CARACAL_OVERLAY_FPS` sets the
overlay frame rate. Very heavy dashboards still need memory: prefer fewer panels per dashboard on 1 GB boards.

## Data

Everything is stored in `/var/lib/caracal`: database, media, encrypted login profiles, player state and the
Chromium profile.

## CARACAL Fleet API

The CARACAL Fleet Agent talks to the node only through its local Fleet API (`/api/fleet/v1/*`, section
`CARACAL_FLEET_API_V2` in `app/main.py`). The API is protected by the key in `/etc/caracal-fleet-key` (classic) or
`/var/lib/caracal/.fleet-key` (Docker), which the agent writes when it is enrolled. Without the key the API answers
503 and exposes nothing. Everything the admin UI does is available through it as well, including the administrator
account (`POST /api/fleet/v1/admin`: created, or a new name and password that end its current sessions).

## Security

- **Two-step verification** (a code from an authenticator app, ten recovery codes) and **passkeys** (Bitwarden, a phone, a
  YubiKey) are in the menu *… → Account and security*. A lost phone: CARACAL Fleet can set a new administrator password,
  which also turns the second step off and removes the passkeys.
- Sign-in is limited to 10 failed attempts per 5 minutes per address and 30 per account.
- The player playlist, the website logins and the feeds of widgets are only served to the device itself (a key only its
  own processes can read), because they contain internal addresses.
- Deleting an image or a video from the playlist also deletes its file.
- The player opens websites also with an invalid certificate, because internal servers often have a self-signed one. Give a
  login profile only accounts with read access.

### HTTPS and passkeys

Browsers allow passkeys only over HTTPS and at a name, not at an IP address. Put a reverse proxy with a certificate in
front of the administration, for example [Caddy](https://caddyserver.com/) on the device itself:

```text
tv.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

The name must point to the device; for a name that is only in your network add `tls internal` and trust Caddy's
certificate on your computers.

## Releases

CARACAL follows [Semantic Versioning](https://semver.org/) since 5.0.0; earlier versions were dates (2026.12.14 is the
last one) and are older than any number. Raise the version in `VERSION` and push a tag `v<version>` (e.g. `v5.0.0`). GitHub Actions builds the image
`ghcr.io/<owner>/caracal-node:<version>` and `:latest` for arm64 and amd64. Pushes to `main` build `:edge`.
CARACAL Fleet reads the available versions from the registry.

Nodes with the classic installation can also be updated from Fleet with a source archive of this repository
(*Download ZIP*), or converted to Docker.

## Support

<img src="https://gelluithor.dev/assets/bitcoin.svg" alt="" width="20" height="20" align="top"> CARACAL is free. If it is useful to you, you can support its development with Bitcoin:

```text
bc1qz9mavyjmezm4ea58qvsqgsz64d0f86x980cx2x
```
