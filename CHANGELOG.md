## 2.5.2

### Deutsch

- Der Fernseher erkennt Fire TV über HDMI-CEC auch bei gekürzten Namen wie `Amazon Fire?T`. Der Mediaplayer und „Senderlogo oder Cover“ zeigen das Fire-TV-Logo.
- Beim direkten Wechsel zwischen PlayStation und Fire TV wechselt das Logo mit dem aktiven HDMI-Eingang.
- Wer bereits den Commit `45e1b96` installiert hat, nutzt schon denselben Integrationscode. Mit diesem ersten Release wechselt die Versionsanzeige nach der Installation zur Versionsnummer.

### English

- Recognize Fire TV devices on HDMI, including the truncated CEC label `Amazon Fire?T`. Use the bundled Fire TV logo for the player and cover image.
- Refresh the image when switching directly between PlayStation and Fire TV inputs.

## 2.5.1

- Recognize Android TV CEC device input IDs on TCL and other TVs that expose the selected HDMI input without a linked hardware session. Match the main TV session to the reported physical CEC input.
- Show the selected HDMI input in the media player's app-name field. The App sensor and package ID still report the underlying Android activity.

## 2.5.0

- Identify Android TV, Google TV and Fire TV under **TV-System**. Show the underlying Android release or the Fire OS version when available.
- Keep the last known device details across ADB disconnects and Home Assistant restarts. **Letzte Aktualisierung** shows the last successful reading in local time. Connection status, playback and controls stay live.
- Preserve the original numeric Android version entity for automations.

## 2.4.3

- Show local app icons in the remote's current activity field and dropdown. Preserve the existing activity list and the Home Assistant power switch.
- Keep activity names visible if a logo is missing. Fall back to the standard selector on older frontends without the dropdown components.

## 2.4.2

- Add HBO Max, HBO, DAZN, F1 TV, RTL+, Zattoo and discovery+ to the local icon catalogue.
- Recognize more Amazon Music, Disney+, Apple TV and Paramount+ packages on Android and Fire TV. Use the Apple TV app logo.
- Use the same icon for an installed app in the remote, the foreground app sensor and the media player. Programme artwork still takes precedence.

## 2.4.1

- Start the activity advertised by each installed app. The default launcher tile now sends Home.
- Add 16 local icons, including ARTE, ARD, ZDF, Joyn, VLC and Amazon Music. Recognize waipu.tv on Fire TV and hide known setup and registration activities from the app grid.

## 2.4.0

- Launch installed apps by tapping a tile below the directional pad on the TV's media player or on the optional dashboard remote. The current app is highlighted. Apps without a bundled icon show initials.
- Discover TV and standard launcher entries per device. Prefer the TV interface when an app offers both. Older devices can fall back to installed packages in the catalogue.
- Identify the Fire TV launcher and its logo, plus Fire OS variants of YouTube, Prime Video and Apple TV. The Fire TV update screen has its own label.
- To update the optional dashboard card, replace the file and use `/local/wohnzimmer-tv.js?v=2.4.0`.

## 2.3.0

- Show a local icon for the active Android TV or Google TV app. The App sensor and the media player's `app_icon` attribute follow foreground changes. The 24 bundled logos include Google TV, YouTube, Netflix, Prime Video, iTV and Luma Dock.
- Keep programme artwork and wallpaper previews. When an app has no cover, use its icon as the media player image. Clear the app icon on HDMI and in standby.
- Update the optional dashboard card to show the icon beside the title. Replace the card file and change its resource URL to `/local/wohnzimmer-tv.js?v=2.3.0` if you use it.

## 2.2.0

- Open the TV's media player in Home Assistant to use the directional pad, OK, Back, Home, Menu, volume and mute alongside the existing controls. The integration loads the remote automatically on frontends that support `custom_ui_more_info`.
- Restart Core after updating, then reload Home Assistant in your browser or reopen the Companion app. The separate dashboard card remains optional and unchanged.

## 2.1.0

- Set up each TV in a single form. The integration connects directly over ADB, generates its own key for new TVs and provides its own remote entity.
- Direct entries from 2.0 keep their selected key and entity IDs. The optional dashboard card is unchanged.
- Bridge support has ended. After updating and restarting Core, [reconfigure existing bridge entries](README.md#upgrading) to preserve their entity IDs. The integration does not switch or remove entries automatically.

## 2.0.0

- Connect directly to each Android TV over TCP ADB with local key generation, automatic reconnection and optional Wake-on-LAN. Direct mode works without Home Assistant's Android Debug Bridge or Android TV Remote integrations.
- Control apps, playback, volume and supported HDMI inputs directly. Keep an optional speaker or manufacturer player for audio and source selection.
- Inspect connection status, device details and boot time. The installed package sensor is disabled by default.
- Restart Core after upgrading. Existing entries keep their current connection. Follow the [migration guide](README.md#upgrading) to switch in place and preserve entity IDs. The optional dashboard module is unchanged.

## 1.3.0

- Identify devices by HDMI-CEC and show the selected device and port on the player, with a local PlayStation logo for supported consoles.
- Add one sensor per reported HDMI input, separate power and selection attributes, and audio output, ARC and eARC information where available.
- Show device status and the port overview on the remote. Update the optional JavaScript module to `/local/wohnzimmer-tv.js?v=1.3.0`. Restart Home Assistant Core after upgrading the integration.

## 1.2.0

- Show the active HDMI input in the media player, a dedicated source sensor and the optional remote card. Preserve the original session title as an attribute.
- Read Android TV media sessions using the existing Home Assistant ADB connection. Control navigation, playback, volume and mute from one device.
- Expose compatible app artwork as native image entities. The optional artwork bridges require a matching export from the TV app.
- Keep existing configuration entries and entity IDs. Restart Home Assistant Core after installing. Update the optional dashboard module to `/local/wohnzimmer-tv.js?v=1.2.0`.
