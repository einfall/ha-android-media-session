# Android TV – MediaSession & Remote

See what is playing on an Android TV or Google TV, which app is open and which HDMI input is active. Control playback, navigate the TV and adjust the volume of the TV or a separate speaker from Home Assistant.

[Open in Home Assistant Marketplace or HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=einfall&repository=ha-android-media-session&category=integration) · [Deutsche Anleitung](README.de.md) · [Report an issue](https://github.com/einfall/ha-android-media-session/issues)

The integration connects directly to each TV over ADB and creates its own media player and remote. No other TV integration is required.

[Setup](#setup) · [Upgrading](#upgrading) · [HDMI devices](#hdmi-devices-and-audio) · [Dashboard card](#optional-dashboard)

<p align="center">
  <a href="https://github.com/einfall/ha-android-media-session/blob/main/docs/android-tv-player.png"><img src="https://raw.githubusercontent.com/einfall/ha-android-media-session/main/docs/android-tv-player.png" width="380" alt="Netflix in the media player with a directional pad, volume buttons and ten app shortcuts"></a>
  <a href="https://github.com/einfall/ha-android-media-session/blob/main/docs/android-tv-activities.png"><img src="https://raw.githubusercontent.com/einfall/ha-android-media-session/main/docs/android-tv-activities.png" width="380" alt="Current activity menu with app logos and Luma Dock selected"></a><br>
  <em>Sample views for version 2.4.3. Launch apps below the directional pad or from the Current activity menu.</em>
</p>

## Setup

1. Turn on the TV and enable network debugging. The integration uses `adb-shell[async]` over TCP, usually on port `5555`. This connection is unencrypted. Use a trusted local network and keep the port off the internet. Android's separate wireless debugging flow with a TLS pairing code is unsupported.
2. Open the installation link above or add `https://github.com/einfall/ha-android-media-session` as a custom repository of type **Integration**. Install **Android TV – MediaSession & Remote** and restart Home Assistant Core. For manual installation, copy `custom_components/wohnzimmer_adb` into the corresponding folder under the Home Assistant configuration directory.
3. Go to **Settings → Devices & services → Add integration** and select **Android TV – MediaSession & Remote**. Enter the TV name, IP address or hostname and ADB port in the form. You can leave all optional fields blank.
4. Submit the form and approve the connection on the TV if prompted. The integration generates its own ADB key locally and reconnects automatically. Repeat for each TV.

Optionally select the manufacturer's media player for input selection and a speaker such as Sonos for volume and mute. Volume commands always go to the selected speaker, even if it is playing something else. If the TV disables ADB in standby, you can enter its MAC address for Wake-on-LAN. Waking depends on the network and TV firmware.

### Remote in the media player

On the TV's device page, open the **media player** under **Controls**. Version 2.2 adds a directional pad with **OK**, **Back**, **Home**, **Menu**, **Volume +**, **Mute** and **Volume −** alongside the usual playback controls, artwork and source selector.

The integration registers the local JavaScript module automatically. No dashboard card is required. The extra buttons use `custom_ui_more_info`, whose support depends on the Home Assistant frontend version.

### Current activity on the remote

Under **Controls**, open the **remote**. **Current activity** shows the app logo beside the current name and in the dropdown when available. Choose an activity to launch it on this TV. The order and activity names used in automations stay unchanged. Missing images and older frontends fall back to text.

### Launch installed apps

Tap an app below the directional pad to open it on that TV. A ring marks the active app. Scroll the grid to see more. On the optional dashboard card, configured favourites appear first and **Alle anzeigen** reveals the remaining apps.

The player attribute `launchable_apps` lists the package, display name and local icon for each tile. The integration checks the TV's launcher entries at connection time and every 15 minutes. It prefers the TV interface when both launch modes exist. On older devices without this query, it uses known installed apps. Apps without a matching logo use initials and may have a shortened package name. The diagnostic package sensor can stay disabled.

### App icons

On Android TV and Google TV, the **App** sensor and the media player show the active app's icon. When a programme image, channel logo or wallpaper is available, the app icon appears next to the app name above the directional pad. Otherwise the player uses the icon as the main image. HDMI keeps its own device artwork.

The [local catalogue](custom_components/wohnzimmer_adb/app_logo.py) includes 50 icons. It covers waipu.tv, Disney+, HBO, HBO Max, Prime Video, Amazon Music, Apple TV, TiviMate, Paramount+, Netflix, YouTube, iTV, Luma Dock and Google TV. The Fire TV home screen appears as **Fire TV**. Each remote only shows apps detected on its own device.

The player attribute `app_icon` contains a local path and is omitted on HDMI, in standby and for unknown apps. There are no online icon requests.

### Upgrading

Update the integration, restart Core and reload Home Assistant in your browser or reopen the Companion app. **Direct connections from 2.0 through 2.3** keep their selected key and entity IDs.

**Version 1.x and bridged connections from 2.0** require manual reconfiguration. Bridge support ended in version 2.1. The integration does not switch or remove entries automatically.

1. Check scripts, automations and dashboards that use the old ADB entities or actions. Move those references to this integration's player and remote where possible.
2. Disable only this TV's original **Android Debug Bridge** entry to avoid competing connections.
3. Choose **Reconfigure** on the existing **MediaSession & Remote** entry. Enter the TV's address and ADB port and approve the new key on the TV.

Reconfiguring in place preserves the entity IDs and the `wohnzimmer_adb` domain. Removing and adding a TV creates a new device. Check the entity IDs in your dashboards and automations afterwards.

## What you get

| Entity | Use |
| --- | --- |
| Media player | Source, media title, playback controls, volume, mute and artwork when available |
| Remote | Navigation, Home, Back, OK, channel and media keys, digits and app launch |
| Aktive Quelle | Current source, such as HDMI 1, or the foreground app |
| HDMI-Gerät, HDMI-Gerätestatus | Device and reported power state on the selected input |
| HDMI 1, HDMI 2, … | One sensor for each reported HDMI input, with separate `active` and `power` attributes |
| HDMI-Audioausgabe | External audio device reported by the TV when system audio or ARC is active |
| App | Android foreground application |
| Medientitel, Untertitel, MediaSession | Title, second line and playback state. On a recognized HDMI input the title and second line show device and port. |
| Senderlogo oder Cover | PlayStation or Fire TV logo for the selected HDMI device, or artwork from compatible iTV sessions |
| Sendungsbild oder Hintergrund | Programme image, backdrop or Luma Dock wallpaper preview |

### Diagnostics

**TV-System** identifies the TV environment from system features and, if necessary, the launcher. Examples include **Android TV 11**, **Google TV (Android 12)** and **Fire TV (Fire OS 7.7.1.3)**. Fire TV falls back to the Android release when the Fire OS version is missing. If the interface is unclear, only the known Android release is shown. The original numeric **Android-Version** sensor stays available for automations and is hidden by default for new devices.

**ADB-Verbindung** shows current connectivity. Some TVs remain connected in standby. When disconnected, the last known system, manufacturer, model, network interface and boot time remain visible across Home Assistant restarts. The `cached` attribute identifies stored readings. Missing details stay unknown until received.

**Letzte ADB-Verbindung** shows when ADB connected. **Letzte Aktualisierung** shows the last successful reading in Home Assistant's local time. It refreshes about once a minute while connected and freezes at the exact last reading on disconnect. The `timestamp` attribute provides an ISO timestamp for automations.

The local diagnostic cache excludes media, images and app lists. Removing a device deletes its cache. Enable **Installierte Apps** to see a live package count and list in its `packages` attribute. This sensor is disabled by default.

When HDMI is active, the player exposes `hdmi_input` and the numeric `hdmi_port`. For example, a TV can call HDMI 1 `HW5` internally. TCL and other TVs can also report a CEC-device input ID such as `HDMI100004`. The integration matches the main Android TV session to the hardware port or the CEC device's reported physical input. An explicit source label may also identify HDMI. A powered CEC device alone is insufficient. Some televisions expose no usable active input information. The player row shows the HDMI input while the App sensor retains the Android activity name. The original Android metadata remains in the `session_*` attributes. An external streaming stick cannot identify an input selected on a separate TV unless that information is available from the TV.

### HDMI devices and audio

The player shows the device name as the title and the input as its second line. It exposes `hdmi_device`, `hdmi_power`, `hdmi_ports`, `hdmi_audio_device`, `hdmi_audio_port`, `system_audio`, `system_audio_muted`, `arc_established` and `earc_enabled` when the firmware supplies them. The eARC setting alone does not confirm an active eARC connection.

The input selected on the TV and the power reported by a device are independent. For a floor plan, check the port sensor's `active` flag together with its `power` attribute. Power values are `on`, `standby`, `turning_on`, `turning_off` and `unknown`. CEC reports can lag behind a device change. A port without a CEC device can still have a cable or an active video signal. The player and **Senderlogo oder Cover** use local PlayStation and Fire TV logos. A truncated CEC name such as `Amazon Fire?T` appears as **Amazon Fire TV** on the port sensor, as the active device and as the media title. The TV cannot report which app is open on an external stick over this connection.

<p align="center">
  <a href="https://github.com/einfall/ha-android-media-session/blob/main/docs/android-tv-device.png">
    <img src="https://raw.githubusercontent.com/einfall/ha-android-media-session/main/docs/android-tv-device.png" width="900" alt="Home Assistant device page with TV controls, HDMI sensors and an activity log">
  </a><br>
  <em>The PlayStation 5 is active on HDMI 1. Audio goes to the Sonos Arc on HDMI 2.</em>
</p>

### Remote example

Use `media_player.select_source` with an app label or package ID to launch it. A leading `!` explicitly stops a supported installed streaming app, for example `!com.netflix.ninja`. For reported HDMI 1–4 inputs without a matching manufacturer source, the integration sends the corresponding HDMI key. Some TVs ignore these keys.

Use the remote entity created by this integration. Replace the example entity ID with yours.

```yaml
action: remote.send_command
target:
  entity_id: remote.android_tv_plus
data:
  command:
    - HOME
    - RIGHT
    - CENTER
  delay_secs: 0.4
```

### Optional dashboard

The standard Home Assistant controls work immediately. To add the German remote card, copy [wohnzimmer-tv.js](www/wohnzimmer-tv.js) into `/config/www/`. Register `/local/wohnzimmer-tv.js?v=2.4.0` as a JavaScript module in dashboard resources. In a new dashboard, adapt [dashboard.json](dashboard.json) to your entity IDs and app packages. The card is installed separately from the integration. **Mehr** shows the port overview.

<p align="center">
  <a href="https://github.com/einfall/ha-android-media-session/blob/main/docs/android-tv-remote.png"><img src="https://raw.githubusercontent.com/einfall/ha-android-media-session/main/docs/android-tv-remote.png?v=2.4.3" width="360" alt="PlayStation 5 on HDMI 1 with Sonos Arc audio and six favourite apps"></a>
  <a href="https://github.com/einfall/ha-android-media-session/blob/main/docs/android-tv-fire-tv.png"><img src="https://raw.githubusercontent.com/einfall/ha-android-media-session/main/docs/android-tv-fire-tv.png" width="360" alt="Fire TV with the launcher highlighted and twelve app shortcuts"></a><br>
  <em>The optional dashboard card with sample data for PlayStation 5 and Fire TV. Tap “Alle anzeigen” to see all apps.</em>
</p>

## Data and limitations

- Session updates normally arrive within 10 seconds. Foreground app and media session can differ. Availability of playback position, duration, artist and titles depends on the app.
- Android's text-based session report does not include bitmap data. Artwork requires an app that exports compatible files. The optional iTV and Luma Dock bridges read previews exported by those apps over ADB. No APK, provider account or streaming service is included. Missing artwork leaves the image entity unavailable.
- The integration polls locally and does not send viewing data to an external service. Home Assistant may store titles and apps in its history.
- When filing an issue, include the TV model, Android version, Core version and expected behaviour. Remove private titles, network details, access tokens and stream URLs.

## Development

```sh
python -B -m unittest discover -s tests -v
node --check www/wohnzimmer-tv.js
node --test tests/test_card.cjs
```

The tests simulate the Home Assistant boundary and exercise the session parser, HDMI mapping, remote actions and artwork caches.

### Publishing updates

Update the stable `X.Y.Z` version in `custom_components/wohnzimmer_adb/manifest.json` and add a matching `## X.Y.Z` section at the top of `CHANGELOG.md` in the same change. Put the German notes first, followed by English. Run `python .github/release.py` to validate the entry locally.

After HACS, Hassfest and the tests pass on main, GitHub Actions publishes the tested commit as a release with that version and just that section. Existing stable releases are left untouched. A manual run on main can retry publication. Installation is a separate step in Home Assistant.

## License

[MIT](LICENSE). The public integration icon is [Television from Microsoft Fluent Emoji](https://github.com/microsoft/fluentui-emoji/tree/main/assets/Television), distributed under its [MIT license](THIRD_PARTY_NOTICES.md).

See [third-party notices](THIRD_PARTY_NOTICES.md) for the PlayStation and app identification images.
