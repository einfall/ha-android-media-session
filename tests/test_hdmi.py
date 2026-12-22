"""Synthetic TV input and source examples, independent of Home Assistant."""

import importlib.util
from pathlib import Path
import unittest

_PATH = Path(__file__).resolve().parents[1] / "custom_components/wohnzimmer_adb/hdmi.py"
_SPEC = importlib.util.spec_from_file_location("hdmi", _PATH)
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
active_hdmi = _MODULE.active_hdmi
should_poll = _MODULE.should_poll

_LIVE = "org.droidtv.playtv"
_SERVICE = "com.mediatek.tvinput/.hdmi.HDMIInputService"
_CEC = "mActiveSource: (0x04, 0x1000)\nmActiveRoutingPath: 0x1000\n"


def session(token, name, hardware="null"):
    return (
        f"    inputId: {name}\n"
        f"    sessionToken: android.os.Binder@{token}\n"
        f"    hardwareSessionToken: {hardware}\n"
    )


def connection(device, port):
    return (
        f"  {device}: Connection{{ mHardwareInfo: TvInputHardwareInfo "
        f"{{id={device}, type=9, audio_type=-1, audio_addr=, hdmi_port={port}, "
        f"cable_connection_status=0}}, mInfo: TvInputInfo{{id={_SERVICE}/HW{device}, "
        "pkg=com.mediatek.tvinput, service=example}, mCallback: unused }\n"
    )


def dump(token="aaa", extra=""):
    return (
        "sessionStateMap:\n"
        + session("aaa", f"{_SERVICE}/HW5")
        + session("bbb", f"{_SERVICE}/HW2")
        + session("ccc", "com.example.tv/.Tuner/HW1")
        + extra
        + f"mainSessionToken: android.os.Binder@{token}\n"
        + connection(2, 4)
        + connection(5, 1)
        + _CEC
    )


class ActiveHDMITests(unittest.TestCase):
    def test_primary_session_controls_physical_port(self):
        self.assertEqual(active_hdmi(None, "HW1", _LIVE, dump()), "HDMI 1")
        self.assertEqual(active_hdmi(None, "HW1", _LIVE, dump("bbb")), "HDMI 4")
        self.assertIsNone(active_hdmi(None, "HW1", _LIVE, dump("ccc")))
        self.assertIsNone(active_hdmi("HDMI 1", "HW1", _LIVE, dump("ccc")))

    def test_filtered_dump_and_different_line_endings(self):
        filtered = "\r\n".join(line.partition(", pkg=")[0] for line in dump().splitlines())
        self.assertEqual(active_hdmi(None, None, _LIVE, filtered.encode()), "HDMI 1")
        self.assertTrue(_MODULE.INPUT_COMMAND.startswith("dumpsys tv_input"))

    def test_child_session_references_hardware(self):
        extra = session("child", "example/.HdmiCec", "android.os.Binder@bbb")
        self.assertEqual(active_hdmi(None, "HW1", _LIVE, dump("child", extra)), "HDMI 4")
        for token in ("missing", "child"):
            extra = session("child", "example/.HdmiCec", f"android.os.Binder@{token}")
            self.assertIsNone(active_hdmi(None, None, _LIVE, dump("child", extra)))

    def test_tcl_cec_device_input_without_hardware_token(self):
        cec_input = "com.tcl.tvinput/.TvPassThroughService/HDMI100004"
        raw = ("sessionStateMap:\n" + session("abc", cec_input)
               + "mainSessionToken: android.os.Binder@abc\n"
               + connection(15, 1).replace(_SERVICE, "com.tcl.tvinput/.TvPassThroughService")
               + connection(16, 2))
        mapping = {"HDMI100004": 1}
        self.assertEqual(active_hdmi(None, None, "com.tcl.tv", raw, mapping), "HDMI 1")
        self.assertIsNone(active_hdmi(None, None, "com.tcl.tv", raw))
        self.assertIsNone(active_hdmi(None, None, "com.tcl.tv", raw, {"HDMI200004": 2}))
        self.assertIsNone(active_hdmi("HDMI 2", None, "com.tcl.tv", raw, mapping))
        for app in ("com.google.android.apps.tv.launcherx", "com.netflix.ninja", "com.welove.itv"):
            self.assertIsNone(active_hdmi(None, None, app, raw, mapping))
        for selected in ("com.tcl.tvinput/.Tuner/HW1", "com.tcl.tvinput/.TvPassThroughService/HDMI100005"):
            self.assertIsNone(active_hdmi(None, None, "com.tcl.tv", raw.replace(cec_input, selected), mapping))
        self.assertIsNone(active_hdmi(None, None, "com.tcl.tv",
                                     raw.replace("mainSessionToken: android.os.Binder@abc",
                                                 "mainSessionToken: null"), mapping))

    def test_no_guessing_from_hardware_ids_or_cec(self):
        for raw in (
            "", None, _CEC, connection(5, 1), connection(5, 1) + _CEC,
            "Permission denied", dump("missing"),
            dump().replace("sessionToken: android.os.Binder@aaa", "sessionToken: null"),
            dump().replace("mainSessionToken: android.os.Binder@aaa", "mainSessionToken: null"),
            dump().replace("mainSessionToken:", "ignored:"), dump() + connection(5, 3),
            dump().replace("type=9", "type=1"), dump().replace("hdmi_port=1", "hdmi_port=0"),
            dump() + "mainSessionToken: android.os.Binder@bbb",
        ):
            with self.subTest(raw=raw):
                self.assertIsNone(active_hdmi(None, "HW1", _LIVE, raw))

    def test_vendor_labels_without_device_names(self):
        for source, expected in (
            ("HDMI 2", "HDMI 2"), ("HDMI3", "HDMI 3"),
            ("HDMI 1 (PS5)", "HDMI 1"), (" hdmi-4 ", "HDMI 4"),
            ("HDMI 1 - Konsole", "HDMI 1"), ("HDMI 3 \u2013 Player", "HDMI 3"),
        ):
            with self.subTest(source=source):
                self.assertEqual(active_hdmi(source, None, None, None), expected)
                self.assertEqual(active_hdmi(None, source, "com.android.tv", None), expected)
        for source in ("HDMI 2.1", "HDMI", "HDMI 0", "HW4", "HDMI 2 (HDMI 3)",
                       "HDMI 1 4 Player", "Watch TV"):
            self.assertIsNone(active_hdmi(source, None, _LIVE, ""))

    def test_other_foreground_apps_hide_even_stale_sessions(self):
        for package in (
            "com.google.android.youtube.tv", "com.gathin.tvhome", "com.netflix.ninja",
            "com.welove.itv", "com.welove.itv.test", "com.google.android.tvlauncher",
            "com.google.android.apps.tv.launcherx", "com.amazon.amazonvideo.livingroom",
            "org.xbmc.kodi", "com.spotify.tv.android", "ar.tvplayer.tv",
        ):
            with self.subTest(package=package):
                self.assertFalse(should_poll(package))
                self.assertIsNone(active_hdmi("HDMI 1", "HDMI 1", package, dump()))

    def test_unfamiliar_vendor_needs_both_sources(self):
        app = "com.example.vendor.tv"
        self.assertTrue(should_poll(app))
        self.assertEqual(active_hdmi("HDMI 1 (Konsole)", "HW5", app, dump()), "HDMI 1")
        self.assertIsNone(active_hdmi("HDMI 1", "HW5", app, None))
        self.assertIsNone(active_hdmi(None, "HW5", app, dump()))
        self.assertIsNone(active_hdmi("HDMI 2", "HW5", app, dump()))

    def test_unambiguous_tv_apps_and_contradictions(self):
        for package in (None, _LIVE, "com.sony.dtv.tvx", "com.tcl.tv", "com.android.tv"):
            with self.subTest(package=package):
                self.assertTrue(should_poll(package))
                self.assertEqual(active_hdmi(None, "HW5", package, dump("bbb")), "HDMI 4")
                self.assertIsNone(active_hdmi("HDMI 2", "HDMI 1", package, ""))
                self.assertIsNone(active_hdmi("HDMI 2", None, package, dump()))
                self.assertIsNone(active_hdmi("Antenne", None, package, dump()))


if __name__ == "__main__":
    unittest.main()
