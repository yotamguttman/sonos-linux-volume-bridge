import json
import os
import subprocess
import time
import signal
import soco

soco.config.REQUEST_TIMEOUT = 3
soco.config.CACHE_ENABLED = False

NAME = "sonos_volume_control"

def pa(*args):
    return subprocess.check_output(
        ["pactl", *args], text=True, timeout=5
    ).strip()

def items(kind):
    return json.loads(pa("-f", "json", "list", kind))

def sink(name):
    return next(s for s in items("sinks") if s["name"] == name)

def find_speaker():
    host = os.environ.get("SONOS_HOST")
    uid = os.environ.get("SONOS_UID")
    if not (host or uid):
        raise RuntimeError("Set SONOS_HOST or SONOS_UID")
    if host:
        try:
            speaker = soco.SoCo(host)
            info = speaker.get_speaker_info(refresh=True)
            if not uid or info["uid"] == uid:
                return speaker
        except Exception:
            if not uid:
                raise
    if uid:
        for speaker in soco.discover(timeout=3) or []:
            if speaker.uid == uid:
                return speaker
    raise RuntimeError("Configured Sonos speaker not found")

def remote_state(ray):
    return ray.volume, ray.mute

def local_state():
    s = sink(NAME)
    v = max(c["value"] for c in s["volume"].values())
    return round(v * 100 / 65536), s["mute"]

def update_local(state):
    pa("set-sink-volume", NAME, f"{state[0]}%")
    pa("set-sink-mute", NAME, str(int(state[1])))

def stop(*args):
    raise SystemExit(0)

def main():
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    ray = find_speaker()
    last = remote_state(ray)

    selection = os.environ.get("HDMI_SINK")
    sinks = items("sinks")
    hdmi = next((entry for entry in sinks if (
        entry["name"] == selection if selection else
        "hdmi" in (entry["name"] + entry["description"]).lower()
    )), None)
    if hdmi is None:
        raise RuntimeError("HDMI sink not found. Check HDMI_SINK and pactl list short sinks.")
    if any(entry["name"] == NAME for entry in sinks):
        raise RuntimeError(f"Virtual sink already exists: {NAME}")

    hardware = hdmi["name"]
    original_default = pa("get-default-sink")
    original_volume = [
        str(c["value"]) for c in hdmi["volume"].values()
    ]
    original_mute = str(int(hdmi["mute"]))
    modules = []

    try:
        pa("set-sink-mute", hardware, "1")

        modules.append(pa(
            "load-module", "module-null-sink",
            f"sink_name={NAME}",
            'sink_properties="device.description=Sonos-Volume monitor.channel-volumes=false"',
            "channel_map=front-left,front-right"
        ))

        time.sleep(1)
        update_local(last)
        pa("set-source-volume", NAME + ".monitor", "100%")
        pa("set-source-mute", NAME + ".monitor", "0")

        existing = [
            str(s["index"]) for s in items("sink-inputs")
            if s["sink"] == hdmi["index"]
        ]

        modules.append(pa(
            "load-module", "module-loopback",
            f"source={NAME}.monitor",
            f"sink={hardware}",
            "latency_msec=30",
            "source_dont_move=true",
            "sink_dont_move=true"
        ))

        pa("set-default-sink", NAME)

        for stream in existing:
            try:
                pa("move-sink-input", stream, NAME)
            except Exception:
                pass

        pa("set-sink-volume", hardware, "100%")
        muted = last[1] or last[0] == 0
        pa("set-sink-mute", hardware, str(int(muted)))

        print("Sonos volume integration active", flush=True)

        while True:
            local = local_state()

            try:
                if ray is None:
                    ray = find_speaker()

                remote = remote_state(ray)

                if last is not None and remote == last and local != last:
                    volume = min(100, max(0, local[0]))
                    if local[1] and not remote[1]:
                        ray.mute = True
                    if volume != remote[0]:
                        ray.volume = volume
                    if not local[1] and remote[1]:
                        ray.mute = False
                    remote = remote_state(ray)

            except Exception as error:
                pa("set-sink-mute", hardware, "1")
                muted = True
                ray = None
                last = None
                print(f"Sonos disconnected: {error}", flush=True)
                time.sleep(4)
                continue

            if local != remote:
                update_local(remote)

            should_mute = remote[1] or remote[0] == 0
            if should_mute != muted:
                pa("set-sink-mute", hardware, str(int(should_mute)))
                muted = should_mute

            last = remote
            time.sleep(0.8)

    finally:
        commands = [
            ("set-sink-volume", hardware, *original_volume),
            ("set-default-sink", original_default),
            *[("unload-module", m) for m in reversed(modules)],
            ("set-sink-mute", hardware, original_mute)
        ]

        for args in commands:
            try:
                pa(*args)
            except Exception:
                pass


if __name__ == "__main__":
    main()
