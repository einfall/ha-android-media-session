# Android TV – MediaSession & Remote

See what is playing on an Android TV or Google TV, which app is open and which HDMI input is active. Control playback, navigate the TV and adjust the volume of the TV or a separate speaker from Home Assistant.

[Open in Home Assistant Marketplace or HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=einfall&repository=ha-android-media-session&category=integration) · [Deutsche Anleitung](README.de.md) · [Report an issue](https://github.com/einfall/ha-android-media-session/issues)

Version 2.0 can connect directly to each TV. You can use it without the Android Debug Bridge and Android TV Remote integrations.

[Setup](#setup) · [Upgrading from 1.x](#upgrading-from-1x)

<p align="center">
  <a href="https://github.com/einfall/ha-android-media-session/blob/main/docs/android-tv-device.png">
    <img src="https://raw.githubusercontent.com/einfall/ha-android-media-session/main/docs/android-tv-device.png" width="900" alt="Home Assistant device page with TV controls, HDMI sensors and an activity log">
  </a><br>
  <em>The PlayStation 5 is active on HDMI 1. Audio goes to the Sonos Arc on HDMI 2.</em>
</p>

<p align="center">
  <a href="https://github.com/einfall/ha-android-media-session/blob/main/docs/android-tv-remote.png">
    <img src="https://raw.githubusercontent.com/einfall/ha-android-media-session/main/docs/android-tv-remote.png" width="360" alt="Android TV remote with navigation, volume controls, app shortcuts and an input selector">
  </a><br>
  <em>The optional remote card shown with sample data for a PlayStation 5 on HDMI 1 and a Sonos Arc.</em>
</p>

## Setup

1. Enable network debugging on the TV. Direct mode uses `adb-shell[async]` over TCP, usually on port `5555`. This connection is unencrypted. Use a trusted local network and keep the port off the internet. Android's separate wireless debugging flow with a TLS pairing code is unsupported. See the [ADB setup notes](https://www.home-assistant.io/integrations/androidtv/).
2. Open the installation link above or add `https://github.com/einfall/ha-android-media-session` as a custom repository of type **Integration**. Install **Android TV – MediaSession & Remote** and restart Home Assistant Core. For manual installation, copy `custom_components/wohnzimmer_adb` into the corresponding folder under the Home Assistant configuration directory.
3. Go to **Settings → Devices & services → Add integration**, select **Android TV – MediaSession & Remote** and choose **Direct ADB**. Enter a name, the TV's IP address or hostname and its ADB port. Approve the connection prompt on the TV. The integration generates a private key locally and reconnects automatically. Repeat for each TV.

Optionally select the manufacturer's media player for input selection and a speaker such as Sonos for volume and mute. Volume commands always go to the selected speaker, even if it is playing something else. If the TV disables ADB in standby, you can enter its MAC address for Wake-on-LAN. Waking depends on the network and TV firmware.

### Upgrading from 1.x

Update the integration and restart Core. Existing entries keep using [Android Debug Bridge](https://www.home-assistant.io/integrations/androidtv/) and, if selected, [Android TV Remote](https://www.home-assistant.io/integrations/androidtv_remote/). You can stay in this mode.

1. Before switching, check scripts, automations and dashboards for references to the original ADB entities or actions. Move them to the new player and remote where possible.
2. Disable only this TV's original Android Debug Bridge entry to avoid competing connections. Keep it for rollback.
3. Choose **Reconfigure** on the existing **MediaSession & Remote** entry and select direct mode. Check the host and port. If you previously used Home Assistant's default ADB key, you can reuse `androidtv_adbkey` to keep that authorization. Otherwise approve the new key on the TV.

Reconfiguring in place preserves the integration's entity IDs and the `wohnzimmer_adb` domain. To switch back, re-enable the original ADB entry and reconfigure the same MediaSession & Remote entry to use it.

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
| Senderlogo oder Cover | PlayStation logo for a recognized console, or artwork from compatible iTV sessions |
| Sendungsbild oder Hintergrund | Programme image, backdrop or Luma Dock wallpaper preview |

In direct mode, diagnostics show ADB connection status, last connection time, manufacturer, model, Android version, network interface and last boot time. Enable **Installierte Apps** to see a package count and the list in its `packages` attribute. This sensor is disabled by default.

When HDMI is active, the player exposes `hdmi_input` and the numeric `hdmi_port`. For example, a TV can call HDMI 1 `HW5` internally. The integration checks the main Android TV session and hardware port mapping or an explicit source label. A list of connected cables alone is insufficient. Some televisions expose neither. The original Android metadata remains in the `session_*` attributes. An external streaming stick cannot identify an input selected on a separate TV unless that information is available from the TV.

### HDMI devices and audio

The player shows the device name as the title and the input as its second line. It exposes `hdmi_device`, `hdmi_power`, `hdmi_ports`, `hdmi_audio_device`, `hdmi_audio_port`, `system_audio`, `system_audio_muted`, `arc_established` and `earc_enabled` when the firmware supplies them. The eARC setting alone does not confirm an active eARC connection.

The input selected on the TV and the power reported by a device are independent. For a floor plan, check the port sensor's `active` flag together with its `power` attribute. Power values are `on`, `standby`, `turning_on`, `turning_off` and `unknown`. CEC reports can lag behind a device change. A port without a CEC device can still have a cable or an active video signal. The PlayStation image is a local identification icon, not game artwork.

### Remote example

In direct mode, use `media_player.select_source` with an app label or package ID to launch it. A leading `!` explicitly stops a supported installed streaming app, for example `!com.netflix.ninja`. For reported HDMI 1–4 inputs without a matching manufacturer source, the integration sends the corresponding HDMI key. Some TVs ignore these keys.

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

The standard Home Assistant controls work immediately. To add the German remote card, copy [wohnzimmer-tv.js](www/wohnzimmer-tv.js) into `/config/www/`. Register `/local/wohnzimmer-tv.js?v=1.3.0` as a JavaScript module in dashboard resources. In a new dashboard, adapt [dashboard.json](dashboard.json) to your entity IDs and app packages. The card is installed separately from the integration. **Mehr** shows the port overview.

## Data and limitations

- Session updates normally arrive within 10 seconds. Foreground app and media session can differ. Availability of playback position, duration, artist and titles depends on the app.
- Android's text-based session report does not include bitmap data. Artwork requires an app that exports compatible files. The optional iTV and Luma Dock bridges read previews exported by those apps over ADB. No APK, provider account or streaming service is included. Missing artwork leaves the image entity unavailable.
- Only the legacy mode uses Home Assistant's internal ADB client, which may change in a future Core update. The integration polls locally and does not send viewing data to an external service. Home Assistant may store titles and apps in its history.
- When filing an issue, include the TV model, Android version, Core version and expected behaviour. Remove private titles, network details, access tokens and stream URLs.

## Development

```sh
python -B -m unittest discover -s tests -v
node --check www/wohnzimmer-tv.js
node --test tests/test_card.cjs
```

The tests simulate the Home Assistant boundary and exercise the session parser, HDMI mapping, remote actions and artwork caches.

## License

[MIT](LICENSE). The public integration icon is [Television from Microsoft Fluent Emoji](https://github.com/microsoft/fluentui-emoji/tree/main/assets/Television), distributed under its [MIT license](THIRD_PARTY_NOTICES.md).

The PlayStation identification image is a third-party brand asset. See [third-party notices](THIRD_PARTY_NOTICES.md).
