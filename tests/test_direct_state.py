"""Synthetic, dependency-free Android TV and Google TV shell responses."""

import importlib.util
from pathlib import Path
import subprocess
import unittest


_PATH = Path(__file__).resolve().parents[1] / "custom_components/wohnzimmer_adb/direct_state.py"
_SPEC = importlib.util.spec_from_file_location("direct_state", _PATH)
state = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(state)


def snapshot(power="mWakefulness=Awake", focus="", audio="", network="eth0"):
    return (
        "__ATV_UPTIME__\n123456.78 305504.22\n"
        f"__ATV_POWER__\n{power}\n__ATV_FOCUS__\n{focus}\n"
        f"__ATV_AUDIO__\n{audio}\n__ATV_NETWORK__\n{network}\n"
    )


def music(current, device, muted="false", maximum=100, extra=""):
    return (
        "- STREAM_MUSIC:\n"
        f"   Muted: {muted}\n   Muted Internally: false\n   Min: 0\n   Max: {maximum}\n"
        f"   Current: {current}\n   Devices: {device}\n{extra}\n"
        "- STREAM_ALARM:\n   Muted: true\n   Min: 0\n   Max: 7\n"
    )


class DirectStateTests(unittest.TestCase):
    def test_philips_live_input_and_local_volume(self):
        raw = snapshot(
            "  mWakefulness=Awake\n  Display Power: state=ON",
            "  mCurrentFocus=Window{f9 u0 com.android.systemui/.Overlay}\n"
            "  mFocusedApp=AppWindowToken{x token=Token{a ActivityRecord{2 u0 "
            "org.droidtv.playtv/.MainActivity t42}}}",
            music("2 (speaker): 15, 400 (hdmi): 87, 40000000 (default): 100", "speaker"),
        )
        self.assertEqual(state.parse_snapshot(raw.replace("\n", "\r\n").encode()), {
            "on": True, "app_id": "org.droidtv.playtv", "volume_level": 0.15,
            "volume_max": 100, "is_volume_muted": False, "uptime": 123456.78,
            "network": "eth0",
        })

    def test_power_signals_and_sleeping_activities(self):
        for line, expected in (
            ("mWakefulness=Awake", True), ("mWakefulness=Dreaming", True),
            ("mWakefulness=Asleep\nDisplay Power: state=ON", False),
            ("mWakefulness=Dozing", False), ("mInteractive=false", False),
            ("mScreenOn=true", True), ("mScreenOn=false", False),
            ("mWakefulness=Awake\nDisplay Power: state=OFF", False),
            ("mScreenState=DOZE_SUSPEND", False), ("Display Power: state=ON", True),
            ("mWakefulnessChanging=false", None), ("Permission denied", None),
        ):
            with self.subTest(line=line):
                result = state.parse_snapshot(snapshot(line, "mCurrentFocus=Window{a u0 com.tv/.Live}"))
                self.assertIs(result["on"], expected)
                if expected is False:
                    self.assertIsNone(result["app_id"])

    def test_focus_fields_across_android_versions(self):
        for field in (
            "mCurrentFocus=Window", "mInputMethodInputTarget=Window",
            "imeInputTarget=Window", "mObscuringWindow=Window",
            "topResumedActivity=ActivityRecord", "mResumedActivity: ActivityRecord",
        ):
            with self.subTest(field=field):
                focus = f"mFocusedApp=null\n   {field}{{1 u10 com.example.android_11/.Main}}"
                result = state.parse_snapshot(snapshot(focus=focus))
                self.assertEqual(result["app_id"], "com.example.android_11")
        for focus in (
            "mCurrentFocus=null", "mCurrentFocus=Window{xyz u0 com.app;echo/.Main}",
            "lastActivity=ActivityRecord{x u0 com.previous/.Main}",
        ):
            self.assertIsNone(state.parse_snapshot(snapshot(focus=focus))["app_id"])

    def test_volume_on_selected_route_with_modern_device_id(self):
        current = "2 (speaker): 90, 40000 (hdmi_arc): 35, 40000000 (default): 30"
        for device in ("hdmi_arc", "hdmi_arc(40000)", "HDMI_ARC(40000)", "HDMI_ARC"):
            result = state.parse_snapshot(snapshot(audio=music(
                current, device, "true", extra="   streamVolume:0",
            )))
            self.assertEqual(result["volume_level"], 0.35)
            self.assertIs(result["is_volume_muted"], True)
        resolved = music(current, "unknown_device", extra="   streamVolume:24")
        self.assertEqual(state.parse_snapshot(snapshot(audio=resolved))["volume_level"], 0.24)

    def test_unknown_volume_and_mute_stay_unknown(self):
        outputs = "2 (speaker): 80, 400 (hdmi): 10"
        for audio in (
            "", "- STREAM_RING:\n   Muted: false\n   Max: 5\n   Current: 2",
            music(outputs, "", "?"), music(outputs, "headset", "?"),
            music(outputs, "speaker, hdmi", "?"), music(outputs, "speaker", "?", 0),
            music(outputs, "speaker", "?", 20),
        ):
            with self.subTest(audio=audio):
                result = state.parse_snapshot(snapshot(audio=audio))
                self.assertIsNone(result["volume_level"])
                self.assertIsNone(result["is_volume_muted"])

    def test_info_strips_unrelated_values_and_duplicate_packages(self):
        info = state.parse_info(
            "noise\n__ATV_MANUFACTURER__\nPhilips\n__ATV_MODEL__\nTV 55\n"
            "__ATV_ANDROID__\n12\n__ATV_NETWORK__\nwlan0\nwlan0\n"
            "__ATV_PACKAGES__\npackage:org.droidtv.playtv\npackage:com.google.android.tv\n"
            "package:org.droidtv.playtv\npackage:com.test/.Component\npackage:android\n"
            "package:bad.input;rm\npackage:bad.input --flag\nno.such.package\n"
        )
        self.assertEqual(info, {
            "manufacturer": "Philips", "model": "TV 55", "android_version": "12",
            "network": "wlan0", "packages": ("com.google.android.tv", "org.droidtv.playtv"),
        })

    def test_platform_features_override_home_and_preserve_android_release(self):
        for feature, expected in (
            ("com.google.android.feature.AMATI_EXPERIENCE", "Google TV"),
            ("amazon.hardware.fire_tv", "Fire TV"),
        ):
            with self.subTest(feature=feature):
                info = state.parse_info(
                    "__ATV_ANDROID__\n9\n__ATV_FIREOS__\nFire OS 7.7.1.3 (PS7713/5443)\n"
                    "__ATV_FEATURES__\nfeature:android.software.leanback\n"
                    f"feature:{feature}=1\n__ATV_PACKAGES__\npackage:com.google.android.tvlauncher\n"
                    "__ATV_HOME__\ncom.google.android.tvlauncher/.Home\n"
                )
                self.assertEqual(info["tv_system"], expected)
                self.assertEqual(info["android_version"], "9")
                if expected == "Fire TV":
                    self.assertEqual(info["fire_os_version"], "7.7.1.3")
                else:
                    self.assertNotIn("fire_os_version", info)

    def test_platform_fallback_with_alternative_home(self):
        for launcher, expected in (
            ("com.google.android.tvlauncher", "Android TV"),
            ("com.google.android.leanbacklauncher", "Android TV"),
            ("com.google.android.apps.tv.launcherx", "Google TV"),
            ("com.amazon.tv.launcher", "Fire TV"),
        ):
            with self.subTest(launcher=launcher):
                info = state.parse_info(
                    f"__ATV_PACKAGES__\npackage:{launcher}\npackage:org.example.home\n"
                    "__ATV_HOME__\norg.example.home/.Home\n"
                )
                self.assertEqual(info["tv_system"], expected)
                self.assertNotIn("fire_os_version", info)
        for flag in ("android.software.leanback", "android.hardware.type.television"):
            info = state.parse_info(f"__ATV_FEATURES__\nfeature:{flag}\n")
            self.assertEqual(info["tv_system"], "Android TV")

    def test_platform_ambiguous_names_and_malformed_versions(self):
        for raw in (
            "__ATV_MODEL__\nGoogle TV\n__ATV_FIREOS__\nFire OS 7.7.1.3",
            "__ATV_FEATURES__\nfeature:example.AMATI_EXPERIENCE\nfeature:amazon.hardware.fire_tv_fake",
            "__ATV_PACKAGES__\npackage:com.amazon.tv.launcher.fake\npackage:com.google.android.videos",
        ):
            info = state.parse_info(raw)
            self.assertNotIn("tv_system", info)
            self.assertNotIn("fire_os_version", info)
        both = ("__ATV_PACKAGES__\npackage:com.google.android.apps.tv.launcherx\n"
                "package:com.google.android.tvlauncher\n")
        self.assertNotIn("tv_system", state.parse_info(both))
        chosen = state.parse_info(both + "__ATV_HOME__\ncom.google.android.tvlauncher/.Home")
        self.assertEqual(chosen["tv_system"], "Android TV")
        for invalid in ("9", "Fire OS 8..1", "Fire OS 7.6.1b", "Fire OS 7\nFire OS 8"):
            info = state.parse_info(
                f"__ATV_FEATURES__\nfeature:amazon.hardware.fire_tv\n__ATV_FIREOS__\n{invalid}"
            )
            self.assertNotIn("fire_os_version", info)

    def test_query_activities_prefers_tv_and_keeps_only_installed_packages(self):
        packages = ("__ATV_PACKAGES__\npackage:com.netflix.ninja\npackage:org.example.app\n"
                    "package:org.example.daemon\npackage:org.example.bad\n")
        query = ("__ATV_LEANBACK__\ncom.netflix.ninja/.Home\ncom.netflix.ninja/.Home2\n"
                 "org.example.bad/.Main; id\ncom.missing/.Home\n"
                 "__ATV_LAUNCHER__\ncom.netflix.ninja/.Main\norg.example.app/org.example.App$Main\n")
        self.assertEqual(state.parse_info(packages + query)["launchers"], {
            "com.netflix.ninja": ("LEANBACK_LAUNCHER", ".Home"),
            "org.example.app": ("LAUNCHER", "org.example.App$Main"),
        })
        self.assertNotIn("home_package", state.parse_info(
            packages + "__ATV_HOME__\nnot.installed/.Activity\norg.example.app/.Bad'"))
        self.assertEqual(state.parse_info(
            packages + "__ATV_HOME__\norg.example.app/.Home")["home_package"], "org.example.app")
        self.assertNotIn("launchers", state.parse_info(
            packages + "__ATV_LEANBACK__\nUnknown command: query-activities\n"))
        empty = "__ATV_LEANBACK__\nNo activities found\n__ATV_LAUNCHER__\nNo activities found\n"
        self.assertEqual(state.parse_info(packages + empty)["launchers"], {})

    def test_no_invented_values_from_missing_or_malformed_sections(self):
        for text in (None, b"", "Permission denied", "__ATV_UPTIME__\nNaN"):
            self.assertTrue(all(v is None for v in state.parse_snapshot(text).values()))
            self.assertEqual(state.parse_info(text)["packages"], ())
        info = state.parse_info("__ATV_MODEL__\n\n__ATV_ANDROID__\n12\n")
        self.assertIsNone(info["model"])
        self.assertEqual(info["android_version"], "12")
        for network in ("eth0\nwlan0", "192.0.2.1", "default via 192.0.2.1 dev eth0"):
            self.assertIsNone(state.parse_snapshot(snapshot(network=network))["network"])

    def test_commands_are_separate_and_fit_older_adb_service_limits(self):
        self.assertNotIn("pm list packages", state.SNAPSHOT_COMMAND)
        self.assertNotIn("pm list features", state.SNAPSHOT_COMMAND)
        self.assertNotIn("query-activities", state.SNAPSHOT_COMMAND)
        self.assertIn("query-activities --components", state.INFO_COMMAND)
        self.assertIn("pm list packages", state.INFO_COMMAND)
        for command in (state.SNAPSHOT_COMMAND, state.INFO_COMMAND):
            self.assertLess(len(("shell:" + command).encode()), 1024)
            self.assertNotIn("input keyevent", command)

    @unittest.skipUnless(Path("/bin/sh").is_file(), "Needs a POSIX shell")
    def test_android_shell_filters(self):
        # Exercise the actual pipelines with mock services, without a TV.
        commands = """
        dumpsys() {
            case "$1" in
                power) echo "mWakefulness=$state" ;;
                window) [ "$focused" = yes ] && echo " mFocusedApp=Window{f14 u0 com.app.one/.Main}" ;;
                activity) echo " topResumedActivity=ActivityRecord{x u0 com.app.two/.Main}" ;;
                audio) echo " - STREAM_MUSIC:
                     Muted: true
                     Max: 100
                     Current: 2 (speaker): 64, 40000000 (default): 100
                     Devices: speaker" ;;
            esac
        }
        getprop() {
            case "$1" in
                ro.build.version.release) echo 9 ;;
                ro.build.version.name) echo 'Fire OS 7.7.1.3 (PS7713/5443)' ;;
                *) echo Property ;;
            esac
        }
        ip() { echo "default via 192.0.2.1 dev eth0 table eth0 src 192.0.2.2"; }
        pm() {
            case "$2" in
                features) echo "feature:android.hardware.wifi"
                          echo "feature:android.software.leanback"
                          echo "feature:$platform" ;;
                packages) echo "package:com.netflix.ninja" ;;
            esac
        }
        cmd() {
            case "$*" in
                *LEANBACK_LAUNCHER*) echo 'com.netflix.ninja/.Home' ;;
                *category.HOME*) echo 'com.netflix.ninja/.Home' ;;
                *) echo 'No activities found' ;;
            esac
        }
        """

        def run(script):
            output = subprocess.check_output(["/bin/sh", "-c", commands + script], timeout=5)
            self.assertNotIn(b"192.0.2.", output)
            return output

        raw_info = run("platform=com.google.android.feature.AMATI_EXPERIENCE; " + state.INFO_COMMAND)
        self.assertNotIn(b"android.hardware.wifi", raw_info)
        self.assertIn(b"__ATV_LAUNCHER__", raw_info)
        info = state.parse_info(raw_info)
        self.assertEqual(info["tv_system"], "Google TV")
        fire = state.parse_info(run("platform=amazon.hardware.fire_tv; " + state.INFO_COMMAND))
        self.assertEqual(fire["tv_system"], "Fire TV")
        self.assertEqual(fire["android_version"], "9")
        self.assertEqual(fire["fire_os_version"], "7.7.1.3")
        self.assertEqual(info["packages"], ("com.netflix.ninja",))
        self.assertEqual(info["launchers"], {"com.netflix.ninja": ("LEANBACK_LAUNCHER", ".Home")})
        self.assertEqual(info["home_package"], "com.netflix.ninja")
        self.assertEqual(info["network"], "eth0")
        for focused, app in (("yes", "com.app.one"), ("no", "com.app.two")):
            data = run(f"state=Awake; focused={focused}; " + state.SNAPSHOT_COMMAND)
            result = state.parse_snapshot(data)
            self.assertEqual(result["app_id"], app)
            self.assertEqual(result["volume_level"], 0.64)
        sleeping = run("state=Dozing; " + state.SNAPSHOT_COMMAND)
        self.assertNotIn(b"__ATV_AUDIO__", sleeping)
        self.assertIs(state.parse_snapshot(sleeping)["on"], False)


if __name__ == "__main__":
    unittest.main()
