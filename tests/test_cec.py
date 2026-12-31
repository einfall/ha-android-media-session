"""Synthetic, offline dumpsys hdmi_control fixtures."""

import importlib.util
from pathlib import Path
import unittest

_PATH = Path(__file__).resolve().parents[1] / "custom_components/wohnzimmer_adb/cec.py"
_SPEC = importlib.util.spec_from_file_location("cec", _PATH)
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
parse_cec = _MODULE.parse_cec


def port(number, path, cec="true", arc="true"):
    return (
        f"  port_id: {number}, type: HDMI_IN, address: 0x{path}, "
        f"cec: {cec}, arc: {arc}, mhl: false\n"
    )


def device(name, logical, path, number, kind=4, power=0, version=""):
    return (
        f"  CEC: logical_address: 0x{logical:02X} device_type: {kind} {version}"
        f"vendor_id: 123 display_name: {name} power_status: {power} "
        f"physical_address: 0x{path} port_id: {number}\n"
    )


_PORTS = "".join(port(i, f"{i}000") for i in range(1, 5))
_PLAYER = device("Game Console", 4, "1000", 1)
_AUDIO = device("Sound System", 5, "2000", 2, kind=5)
_ACTIVE = "    mActiveSource: (0x04, 0x1000)\n"
_TV = (
    "mHdmiControlEnabled: true\n"
    "  mSystemAudioActivated: true\n"
    "mPortInfo:\n"
    + _PORTS
    + "  mDeviceInfo: " + device("My TV", 0, "0000", -1, kind=0)
    + _ACTIVE
    + "  mActiveRoutingPath: 0x1000\n"
    "  mArcEstablished: true\n"
    "  mSystemAudioMute: false\n"
    "  mSystemAudioControlFeatureEnabled: true\n"
    "mEarcControlFeatureEnabled: true\n"
    + device("My TV", 0, "0000", -1, kind=0) + _PLAYER + _AUDIO
)


class CECTests(unittest.TestCase):
    def test_fire_tv_labels(self):
        for raw, expected in (
            ("Amazon Fire?T", "Amazon Fire TV"), ("Amazon Fire\ufffdT", "Amazon Fire TV"),
            ("Amazon Fire T", "Amazon Fire TV"), ("Amazon Fire?TV", "Amazon Fire TV"),
            ("Fire TV Stick", "Fire TV Stick"), ("FireTV", "FireTV"),
            ("Fire TV Cube", "Fire TV Cube"), ("amazon fire-tv 4K", "amazon fire-tv 4K"),
        ):
            with self.subTest(raw=raw):
                data = parse_cec(_PORTS + device(raw, 8, "4000", 4))
                name = data["ports"][4]["name"]
                self.assertEqual(name, expected)
                self.assertTrue(_MODULE.is_fire_tv(name))
        for raw in ("Amazon", "Amazon Fire", "Prime Video", "Fire TVish", "Fire Tablet",
                    "Fire Truck", "Amazon Fire?Tablet", "Not Fire TV"):
            self.assertFalse(_MODULE.is_fire_tv(raw), raw)

    def test_inventory_and_all_flags(self):
        data = parse_cec(_TV.replace("\n", "\r\n").encode())
        self.assertIs(data["enabled"], True)
        self.assertIs(data["arc_established"], True)
        self.assertIs(data["earc_enabled"], True)
        self.assertIs(data["system_audio"], True)
        self.assertIs(data["system_audio_muted"], False)
        self.assertEqual((data["audio_device"], data["audio_port"]), ("Sound System", 2))
        self.assertEqual(set(data["ports"]), {1, 2, 3, 4})
        self.assertEqual(data["input_ports"], {"HDMI100004": 1, "HDMI200005": 2})
        self.assertEqual(data["ports"][1], {
            "name": "Game Console", "power": "on", "device_type": "playback",
            "cec_active": True, "cec_capable": True, "arc_capable": True,
        })
        self.assertEqual(data["ports"][2]["device_type"], "audio_system")
        self.assertFalse(data["ports"][2]["cec_active"])
        self.assertEqual(data["ports"][3], {
            "name": None, "power": "unknown", "device_type": None,
            "cec_active": False, "cec_capable": True, "arc_capable": True,
        })
        self.assertEqual(data["ports"][3], data["ports"][4])
        self.assertNotIn("My TV", str(data))

    def test_current_android_settings_and_power(self):
        for value, expected in ((0, "on"), (1, "standby"), (2, "turning_on"),
                                (3, "turning_off"), (-1, "unknown"), (8, "unknown")):
            with self.subTest(power=value):
                data = parse_cec(
                    "hdmi_cec_enabled (int): 1 (default: 0) [modifiable]\n"
                    "earc_enabled (int): 0 (default: 1) [modifiable]\n"
                    + port(7, "3000", arc="false")
                    + device("Recorder", 1, "3000", 7, 1, value, "cec_version: 6 ")
                )
                self.assertIs(data["enabled"], True)
                self.assertIs(data["earc_enabled"], False)
                self.assertIsNone(data["system_audio"])
                self.assertIsNone(data["system_audio_muted"])
                self.assertIsNone(data["arc_established"])
                self.assertEqual(data["ports"][7]["power"], expected)
                self.assertFalse(data["ports"][7]["arc_capable"])
                self.assertEqual(data["ports"][7]["device_type"], "recorder")

    def test_receiver_chain_and_distinct_audio_device(self):
        data = parse_cec(
            _PORTS + "mArcEstablished: true\nmActiveSource: (0x08, 0x2200)\n"
            + device("Player A", 4, "2100", 2) + device("Player B", 8, "2200", 2) + _AUDIO
        )
        self.assertEqual(data["ports"][2]["name"], "Player B")
        self.assertEqual(data["input_ports"]["HDMI210004"], 2)
        self.assertEqual(data["input_ports"]["HDMI220008"], 2)
        self.assertTrue(data["ports"][2]["cec_active"])
        self.assertEqual((data["audio_device"], data["audio_port"]), ("Sound System", 2))

    def test_cec_input_map_needs_a_unique_matching_physical_port(self):
        data = parse_cec(port(1, "1000") + port(7, "1000")
                         + device("Player A", 4, "1000", 1)
                         + device("Player B", 4, "1000", 7))
        self.assertEqual(data["input_ports"], {})
        data = parse_cec("mHdmiControlEnabled: false\n" + _PORTS + _PLAYER)
        self.assertEqual(data["input_ports"], {})
        data = parse_cec(_PORTS + device("Player A", 4, "2000", 1))
        self.assertEqual(data["input_ports"], {})

    def test_no_active_guess_from_partial_match_or_route(self):
        for active in (
            "mActiveSource: (0x04, 0x2000)\n", "mActiveSource: (0x05, 0x1000)\n",
            "mActiveRoutingPath: 0x1000\n", "mActiveSource: (0xff, 0xffff)\n",
            _ACTIVE + "mActiveSource: (0x05, 0x2000)\n",
        ):
            data = parse_cec(_PORTS + _PLAYER + _AUDIO + active)
            self.assertFalse(any(p["cec_active"] for p in data["ports"].values()))

    def test_inactive_audio_is_not_a_route(self):
        for flags in ("", "mSystemAudioActivated: false\nmArcEstablished: false\n",
                      "mSystemAudioControlFeatureEnabled: true\nmEarcControlFeatureEnabled: true\n"):
            data = parse_cec(_PORTS + _AUDIO + flags)
            self.assertIsNone(data["audio_device"])
            self.assertIsNone(data["audio_port"])
            self.assertEqual(data["ports"][2]["name"], "Sound System")
        data = parse_cec(_PORTS + _AUDIO + "mSystemAudioActivated: true\nmSystemAudioMute: true")
        self.assertEqual(data["audio_port"], 2)
        self.assertTrue(data["system_audio_muted"])
        self.assertIsNone(parse_cec(_PORTS + _PLAYER + "mArcEstablished: true")["audio_port"])

    def test_malformed_missing_unrelated_history_and_output_ports(self):
        for text in (
            None, b"", "Permission denied", "mHdmiControlEnabled: maybe",
            "mDeviceInfo: CEC: logical_address: 0x00", "mActiveRoutingPath: 0x1000",
            "port_id: 1, type: HDMI_OUT, address: 0x0000, cec: true, arc: true",
            _PLAYER, "[R] time=00 message=mSystemAudioActivated: true",
        ):
            with self.subTest(text=text):
                self.assertEqual(parse_cec(text), {})
        data = parse_cec(_PORTS + "[R] time=00 message=" + _PLAYER + _ACTIVE)
        self.assertIsNone(data["ports"][1]["name"])
        self.assertFalse(data["ports"][1]["cec_active"])

    def test_exclude_stale_or_invalid_devices(self):
        data = parse_cec(_TV.replace("mHdmiControlEnabled: true", "mHdmiControlEnabled: false"))
        self.assertFalse(data["enabled"])
        self.assertIsNone(data["audio_port"])
        self.assertIsNone(data["ports"][1]["name"])
        data = parse_cec(
            port(1, "1000", cec="false") + port(2, "2000")
            + _PLAYER + device("Wrong port", 4, "3100", 2)
            + device("Broadcast", 15, "2000", 2) + device("Unknown", 8, "ffff", 2)
        )
        self.assertFalse(data["ports"][1]["cec_capable"])
        self.assertTrue(all(p["name"] is None for p in data["ports"].values()))

    def test_untrusted_display_names(self):
        data = parse_cec(
            _PORTS + device("Köln\x00 \u202e\x1b[33mRadio\x1b[0m", 4, "1000", 1)
            + device("https://example.org/a?token=redacted", 8, "2000", 2)
            + device("A" * 100, 11, "3000", 3)
        )
        self.assertEqual(data["ports"][1]["name"], "Köln Radio")
        self.assertIsNone(data["ports"][2]["name"])
        self.assertEqual(len(data["ports"][3]["name"]), 64)
        self.assertNotIn("redacted", str(data))


if __name__ == "__main__":
    unittest.main()
