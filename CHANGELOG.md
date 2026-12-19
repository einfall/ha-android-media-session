## 1.3.0

- Identify devices by HDMI-CEC and show the selected device and port on the player, with a local PlayStation logo for supported consoles.
- Add one sensor per reported HDMI input, separate power and selection attributes, and audio output, ARC and eARC information where available.
- Show device status and the port overview on the remote. Update the optional JavaScript module to `/local/wohnzimmer-tv.js?v=1.3.0`. Restart Home Assistant Core after upgrading the integration.

## 1.2.0

- Show the active HDMI input in the media player, a dedicated source sensor and the optional remote card. Preserve the original session title as an attribute.
- Read Android TV media sessions using the existing Home Assistant ADB connection. Control navigation, playback, volume and mute from one device.
- Expose compatible app artwork as native image entities. The optional artwork bridges require a matching export from the TV app.
- Keep existing configuration entries and entity IDs. Restart Home Assistant Core after installing. Update the optional dashboard module to `/local/wohnzimmer-tv.js?v=1.2.0`.
