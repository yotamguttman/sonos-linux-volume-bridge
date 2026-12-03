# Sonos Linux Volume Bridge

**Status: Beta.** Syntax and mock tests pass. The published package still needs a live retest on the original hardware, and compatibility with other setups is unverified.

Use the Linux default output's volume and mute controls to adjust a Sonos speaker, with changes from Sonos reflected locally. Audio follows the HDMI path through a virtual sink and loopback. SoCo controls the speaker over the LAN.

The original setup used Raspberry Pi OS (Debian 13), PipeWire with PulseAudio compatibility and WirePlumber, a TV connected by HDMI, and a Sonos Ray connected to the TV by optical cable. The migration notes record working volume integration and audio after wake. They do not record a separate post-rename bidirectional volume and mute test. The packaged code has mock coverage. Other setups, including native PulseAudio, need hardware testing.

## Install

Install Python 3 with venv support, `pactl` (Debian's `pulseaudio-utils`), PipeWire with PulseAudio compatibility, WirePlumber and systemd user services. Use a user session with working HDMI audio. Stop any previous bridge before installing. Check if a `sonos-volume.service` is already installed and back it up before replacing it.

Create `~/.config/sonos-linux-volume-bridge.env` and set at least one of the following. Substitute values from your own equipment.

```ini
# SONOS_HOST=192.0.2.10
# SONOS_UID=your-speaker-uid
# HDMI_SINK=your-pactl-sink-name
```

With a host and UID configured, the bridge verifies the direct target and falls back to UID-based discovery. Use `pactl list short sinks` to find the exact sink name. By default the first HDMI match is selected. Keep this configuration local.

From this repository:

```sh
mkdir -p ~/.local/bin ~/.config/systemd/user ~/.local/share/sonos-linux-volume-bridge
python3 -m venv ~/.local/share/sonos-linux-volume-bridge/venv
~/.local/share/sonos-linux-volume-bridge/venv/bin/python -m pip install soco
install -m 644 sonos-volume.py ~/.local/bin/
install -m 644 sonos-volume.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now sonos-volume.service
```

Start with the Sonos volume low. While running, the service changes your default sink, moves existing streams from the selected HDMI sink, and drives the HDMI sink at 100% when unmuted. It attempts to restore the prior routing, HDMI gain and mute on graceful shutdown. A forced kill or audio server crash can require manual recovery. During a Sonos outage, the bridge mutes HDMI while retrying. HDMI hotplug can break the loopback. Restart the service after HDMI returns, or configure the Linux TV Power Bridge to do so on wake.

Check with `journalctl --user -u sonos-volume.service -b`. Run mocks with `python3 -m unittest discover` and check syntax with `python3 -m py_compile sonos-volume.py`.

## Uninstall

Run `systemctl --user disable --now sonos-volume.service` before removing the installed unit and script listed above. Run `systemctl --user daemon-reload`. The dedicated virtual environment and local environment file can then be removed. Remove any TV bridge wake hook referring to the removed service.

## License

Copyright (c) 2026 yotamguttman. This project is licensed under the GNU General Public License, version 3 only (GPL-3.0-only). See [LICENSE](LICENSE).
