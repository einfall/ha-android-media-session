# Android TV – MediaSession & Remote

See what is playing on an Android TV or Google TV, which app is open and which HDMI input is active. Control playback, navigate the TV and adjust the volume of the TV or a separate speaker from Home Assistant.

[Open in Home Assistant Marketplace or HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=einfall&repository=ha-android-media-session&category=integration) · [Deutsche Anleitung](README.de.md) · [Report an issue](https://github.com/einfall/ha-android-media-session/issues)

## Setup

1. Set up [Android Debug Bridge](https://www.home-assistant.io/integrations/androidtv/) in Home Assistant and authorize the connection on the TV. Verify that the player is available. The integration reuses this connection.
2. Open the installation link above. Alternatively add `https://github.com/einfall/ha-android-media-session` as a custom repository of type **Integration**. Install **Android TV - MediaSession & Remote**, then restart Home Assistant Core. For a manual installation copy `custom_components/wohnzimmer_adb` to the same location in the Home Assistant configuration directory.
3. Go to **Settings → Devices & services → Add integration**. Select **Android TV - MediaSession & Remote**. Give the TV a name and choose the existing ADB media player.
4. Optionally select an [Android TV Remote](https://www.home-assistant.io/integrations/androidtv_remote/) for navigation and power, the manufacturer's media player for input selection and a speaker for volume and mute. If you choose a speaker, volume commands always go to that speaker, even when it plays a different source.

Tested with Home Assistant Core 2026.12.2 and a Philips Android TV. Firmware support varies. The internal domain `wohnzimmer_adb` is retained for existing installations. Each TV has its own configuration entry. Existing users should keep the entry and replace only the integration files when updating.

## What you get

| Entity | Use |
| --- | --- |
| Media player | Source, media title, playback controls, volume, mute and artwork when available |
| Remote | Navigation, Home, Back, OK, channel and media keys, digits and app launch |
| Aktive Quelle | Current source, such as HDMI 1, or the foreground app |
| App | Android foreground application |
| Medientitel, Untertitel, MediaSession | Original title, second line and playback state reported by Android |
| Senderlogo oder Cover | Channel logo or cover from a compatible iTV session |
| Sendungsbild oder Hintergrund | Programme image, backdrop or Luma Dock wallpaper preview |

When HDMI is active, the player exposes `hdmi_input` and the numeric `hdmi_port`. For example, a TV can call HDMI 1 `HW5` internally. The integration checks the main Android TV session and hardware port mapping or an explicit source label. A list of connected cables alone is insufficient. Some televisions expose neither. The original Android metadata remains in the `session_*` attributes. An external streaming stick cannot identify an input selected on a separate TV unless that information is available from the TV.

### Remote example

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

The standard Home Assistant controls work immediately. To add the German remote card, copy [wohnzimmer-tv.js](www/wohnzimmer-tv.js) into `/config/www/`. Register `/local/wohnzimmer-tv.js?v=1.2.0` as a JavaScript module in dashboard resources. In a new dashboard, adapt [dashboard.json](dashboard.json) to your entity IDs and app packages. The card is installed separately from the integration.

## Data and limitations

- Session updates normally arrive within 10 seconds. Foreground app and media session can differ. Availability of playback position, duration, artist and titles depends on the app.
- Android's text-based session report does not include bitmap data. Artwork requires an app that exports compatible files. The optional iTV and Luma Dock bridges read previews exported by those apps over ADB. No APK, provider account or streaming service is included. Missing artwork leaves the image entity unavailable.
- The integration uses the Home Assistant ADB integration's internal runtime client. A future Core update may change this interface. The player and remote use fixed key commands. The integration polls locally and does not send viewing data to an external service. Home Assistant may store titles and apps in its history.
- When filing an issue, include the TV model, Android version, Core version and expected behaviour. Remove private titles, network details, access tokens and stream URLs.

## Development

```sh
python -B -m unittest discover -s tests -v
node --check www/wohnzimmer-tv.js
```

The tests simulate the Home Assistant boundary and exercise the session parser, HDMI mapping, remote actions and artwork caches.

## License

[MIT](LICENSE). The public integration icon is [Television from Microsoft Fluent Emoji](https://github.com/microsoft/fluentui-emoji/tree/main/assets/Television), distributed under its [MIT license](THIRD_PARTY_NOTICES.md).
