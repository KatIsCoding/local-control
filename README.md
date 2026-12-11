# local-control

Share one keyboard and mouse between a Linux desktop and any Bluetooth HID
host — macOS, Windows, another Linux machine, ChromeOS, Android, iPadOS, or
anything else that accepts a standard BLE keyboard/mouse. No software is
installed on the target.

This is a two-part system because of the hardware here:

```
Linux desktop                         Linux bridge                         BLE HID host
┌──────────────────────┐   TCP/JSON   ┌──────────────────────┐   BLE HID   ┌──────────────┐
│ local-control server │ ───────────> │ local-control bridge │ ──────────> │ Keyboard +   │
│ evdev keyboard/mouse │              │ bless GATT server    │             │ Mouse        │
└──────────────────────┘              └──────────────────────┘             └──────────────┘
```

- The desktop has the physical keyboard/mouse but no Bluetooth adapter and no
  USB device/OTG port.
- A separate Linux machine with a BLE adapter runs the bridge. In this setup
  that is a Debian laptop with a MediaTek MT7902 (`Roles: central peripheral`).
  Any Linux machine with BlueZ and a BLE adapter can do this.
- The target host sees a normal Bluetooth keyboard/mouse. No app, no
  Accessibility permission, no special software; it only needs to pair with and
  accept a BLE HID keyboard/mouse.

## Compatibility

Any host that implements standard Bluetooth HID over GATT should work, including:

- macOS
- Windows 10/11
- Linux (BlueZ)
- ChromeOS
- Android
- iPadOS

Some hosts require a confirmation/passkey during pairing, and managed or
corporate devices may restrict Bluetooth keyboards. The target needs Bluetooth
enabled and permission to pair a keyboard. The bridge can also be paired with
another Linux machine, a Raspberry Pi, or any other BLE HID-capable device.

## Status

Working against a macOS host, which is what has been tested. `bless 0.2.6` has
no public descriptor API, so `gatt.py` patches its BlueZ backend to expose the
`Descriptors` property and attaches a real `org.bluez.GattDescriptor1` for the
HID Report Reference (report ID 0, input) to the Report characteristic. The host
then subscribes and receives the composite 12-byte keyboard+mouse report.
`Paired: no` is not necessarily fatal; a host can keep the HID link without
bonding.

The HID profile is standard, so other BLE HID hosts should work, but only macOS
has been exercised end-to-end so far.

## Requirements

- Linux desktop: Python 3.13+, `uv`, `evdev`, read access to
  `/dev/input/event*` (run as root or add your user to the `input` group).
- Bridge machine: Python 3.13+, BlueZ, a BLE adapter, root for the bridge.
- Target host: Bluetooth enabled; permission to pair a keyboard; support for
  BLE HID input devices.
- Both Linux machines on the same LAN.

## Install

`evdev` is only needed by the desktop server, so it is an optional `server`
extra. The bridge machine only needs the bridge dependencies.

On the desktop:

```sh
uv sync --extra server
```

On the bridge machine (the laptop in this setup):

```sh
uv sync
```

The example laptop has Python 3.13 and no kernel headers; use:

```sh
uv sync --python 3.13
```

Run the tests on the desktop with:

```sh
uv run pytest
```

## Bridge: run the BLE HID bridge

On the machine with the BLE adapter:

```sh
sudo rfkill unblock bluetooth        # if rfkill is installed
sudo bluetoothctl power on
sudo .venv/bin/python -m local_control bridge --demo
```

If the target insists on pairing, run a `NoInputNoOutput` agent in another
terminal on the bridge machine and leave it running:

```sh
bluetoothctl
agent NoInputNoOutput
default-agent
```

The bridge advertises as **Local Control** and listens on TCP `8765`.

On the target host:

1. Open its Bluetooth settings.
2. Pair **Local Control**.
3. Focus a text field.

For example, on macOS that is System Settings → Bluetooth; on Windows,
Settings → Bluetooth & devices; on Linux, your desktop's Bluetooth settings or
`bluetoothctl`.

With `--demo`, the bridge waits for the target to connect, then types `hello`.
If that works, the HID path is good.

For normal use, omit `--demo`:

```sh
sudo .venv/bin/python -m local_control bridge --token 'change-me'
```

## Desktop: run the input server

```sh
uv run local-control server --bridge-host lab --token 'change-me'
```

The server starts in **Linux mode**. Double-tap **F12** to hand the
keyboard/mouse to the remote host; double-tap again to take them back. The
devices are grabbed only in remote mode, so the Linux desktop works normally
otherwise.

If the target scrolls in the opposite direction, add `--invert-wheel`:

```sh
uv run local-control server --bridge-host lab --invert-wheel
```

(Alternatively, turn off “Natural scrolling” for the mouse in the target’s
settings; on macOS that is System Settings → Mouse.)

If the devices are not found automatically:

```sh
uv run local-control server \
  --keyboard /dev/input/by-id/usb-...-event-kbd \
  --mouse /dev/input/by-id/usb-...-event-mouse
```

`--hotkey` accepts any `evdev` key name, e.g. `KEY_RIGHTCTRL`. The first
F12 press may reach the Linux desktop before the mode changes; pick a key you
do not use for anything else.

## Mode indicator (Omarchy bar)

The server writes its current mode to `/run/local-control/mode` (`linux`,
`mac`, or `off`). The Omarchy bar widget `snow.local-control` watches that file
and shows `LINUX`, `MAC`, or `OFF`.

`mac` is the historical name for the remote-host mode and `MAC` is its bar
label; it means “the remote BLE HID host has the input,” not specifically a
Mac. If you prefer a neutral label, edit the `label` and tooltip strings in
`~/.config/omarchy/plugins/snow.local-control/BarWidget.qml` and `i18n/en.json`.

The widget is already on the bar. To re-add or move it:

```sh
omarchy plugin validate ~/.config/omarchy/plugins/snow.local-control
omarchy bar put snow.local-control --section right
```

You can also read the mode from a terminal:

```sh
uv run local-control status
```

## Run at boot (systemd)

The scripts in `packaging/systemd/` and `scripts/install-systemd.sh` install the
unit for this machine's role.

**Desktop input server** (the machine with the keyboard/mouse):

```sh
cd ~/projects/local-control
scripts/install-systemd.sh server
```

This installs `local-control-server.service`, enables it, and starts it. It runs
as root (needs `evdev`), connects to `lab`, inverts the wheel, and writes the
mode file.

**Bridge machine** (the machine with the Bluetooth adapter):

```sh
cd ~/projects/local-control
scripts/install-systemd.sh bridge
```

This installs `local-control-bridge.service`, clears a soft `hci0` RF-kill block
before starting, waits for Bluetooth, and starts the bridge as root.

The default token is `local-control`. To use another token, put the same value
on both machines:

```sh
echo 'LOCAL_CONTROL_TOKEN=replace-me' | sudo tee /etc/local-control.env
sudo systemctl restart local-control-server   # desktop
sudo systemctl restart local-control-bridge   # bridge
```

Check the services with:

```sh
systemctl status local-control-server
journalctl -u local-control-server -f
```

Use `local-control-bridge` on the bridge machine instead. The server unit uses
the `--invert-wheel` flag; remove it from the unit if the target’s scroll
direction matches Linux.

## How the report works

The HID Report Map defines one keyboard collection followed by one mouse
collection:

| bytes | field |
|-------|-------|
| 0 | modifier bitmask |
| 1 | reserved |
| 2–7 | six HID key slots |
| 8 | five mouse buttons |
| 9 | X |
| 10 | Y |
| 11 | wheel |

There is no report ID. The bridge writes this 12-byte value to the HID Report
characteristic and notifies the host. The server maintains keyboard and mouse
state so every report carries the current buttons/modifiers.

The Report characteristic also carries a HID Report Reference descriptor
(report ID 0, input), added by `gatt.py`. Without it a host may connect but not
bind the HID service.

## Troubleshooting

Check that the bridge machine's adapter is usable:

```sh
bluetoothctl show | grep -E 'Powered|Roles|Discoverable|Pairable'
sudo btmgmt info | grep -E 'supported settings|current settings'
```

You want `Powered: yes` and `Roles: central peripheral`.

If `hciconfig hci0 up` says `Operation not possible due to RF-kill`:

```sh
# if rfkill is installed
sudo rfkill unblock bluetooth

# otherwise find the hci0 rfkill entry and clear the soft block
for f in /sys/class/rfkill/rfkill*; do
  [ "$(cat "$f/name")" = "hci0" ] && echo 0 | sudo tee "$f/soft"
done
```

Other useful commands:

```sh
journalctl -u bluetooth -n 100 --no-pager
bluetoothctl devices
sudo btmon
```

If the target connects but no input arrives, check that the Report Reference
descriptor is present (`gatt.py`) and that the host shows the device as
connected. `Paired: no` is not necessarily fatal. If the host shows the device
but no Connect button, remove/forget it, toggle Bluetooth, and scan again; the
bridge is still advertising unless it was stopped.

## Security

- The TCP link is plain JSON with a shared token. Keep it on a trusted LAN;
  do not expose port 8765 to the internet.
- The bridge is a programmable keyboard to the target host. Use it only where
  that is acceptable; check your IT policy.

## Why `bleak<1`?

`bless 0.2.6` imports a BlueZ backend path that was removed in Bleak 3.x.
`bleak<1` pins the working 0.22.x release.
