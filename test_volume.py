from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


soco = Mock()
spec = spec_from_file_location("bridge", Path(__file__).with_name("sonos-volume.py"))
bridge = module_from_spec(spec)
with patch.dict("sys.modules", {"soco": soco}):
    spec.loader.exec_module(bridge)


class VolumeTest(unittest.TestCase):
    def test_wrong_host_falls_back_to_matching_uid(self):
        direct = Mock()
        direct.get_speaker_info.return_value = {"uid": "different"}
        correct = SimpleNamespace(uid="wanted")
        soco.SoCo.return_value = direct
        soco.discover.return_value = [correct]
        with patch.dict("os.environ", {"SONOS_HOST": "192.0.2.10", "SONOS_UID": "wanted"}, clear=True):
            self.assertIs(bridge.find_speaker(), correct)

    def test_sync_in_both_directions_and_restore(self):
        hardware = {"name": "selected", "index": 2, "mute": False,
                    "volume": {"left": {"value": 50000}}, "description": "HDMI"}
        speaker = SimpleNamespace(volume=25, mute=False)

        def pactl(*args):
            if args[0] == "load-module":
                return {"module-null-sink": "10", "module-loopback": "11"}[args[1]]
            if args[0] == "get-default-sink":
                return "previous"

        def clock(seconds):
            if seconds != 0.8:
                return
            if speaker.volume == 40:
                speaker.volume, speaker.mute = 30, True
            else:
                raise SystemExit(0)

        with (patch.dict("os.environ", {"HDMI_SINK": "selected"}, clear=True),
              patch.object(bridge.signal, "signal"),
              patch.object(bridge, "find_speaker", return_value=speaker),
              patch.object(bridge, "items", side_effect=[[hardware], [{"index": 7, "sink": 2}]]),
              patch.object(bridge, "local_state", side_effect=[(40, False), (40, False)]),
              patch.object(bridge, "pa", side_effect=pactl) as pa,
              patch.object(bridge.time, "sleep", side_effect=clock),
              self.assertRaises(SystemExit)):
            bridge.main()

        pa.assert_any_call("move-sink-input", "7", bridge.NAME)
        pa.assert_any_call("set-sink-volume", bridge.NAME, "30%")
        pa.assert_any_call("set-sink-mute", bridge.NAME, "1")
        self.assertEqual([call.args for call in pa.call_args_list[-5:]], [
            ("set-sink-volume", "selected", "50000"),
            ("set-default-sink", "previous"),
            ("unload-module", "11"),
            ("unload-module", "10"),
            ("set-sink-mute", "selected", "0"),
        ])
