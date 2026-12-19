# Android TV – MediaSession & Fernbedienung

Die Integration zeigt die laufende App, den Medientitel und den aktiven HDMI-Eingang in Home Assistant an. Über die Fernbedienung steuerst du Wiedergabe, Navigation und Ton.

## Einrichtung

1. Richte zuerst [Android Debug Bridge](https://www.home-assistant.io/integrations/androidtv/) in Home Assistant ein. Bestätige die Verbindung am Fernseher und prüfe, ob der ADB-Player erreichbar ist.
2. [Öffne das Repository im Marktplatz oder in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=einfall&repository=ha-android-media-session&category=integration). Du kannst es auch über `https://github.com/einfall/ha-android-media-session` als benutzerdefiniertes Repository vom Typ **Integration** hinzufügen. Installiere die Integration und starte Home Assistant Core neu.
3. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen**. Wähle **Android TV - MediaSession & Remote**, gib dem Gerät einen Namen und wähle den ADB-Player.
4. Optional kannst du Android TV Remote, einen TV-Medienplayer des Herstellers für die Eingangswahl und einen Lautsprecher für Lautstärke und Stumm auswählen. Ein zugeordneter Lautsprecher wird auch dann geregelt, wenn er gerade eine andere Quelle abspielt.

Die Integration verwendet die bestehende ADB-Verbindung. Für ein manuelles Update ersetze den Ordner `custom_components/wohnzimmer_adb` und starte Core neu. Behalte den vorhandenen Eintrag. Der interne Ordnername bleibt aus Kompatibilitätsgründen erhalten.

## Aktive Quelle

Bei einem erkannten Eingang zeigt der Player zum Beispiel **HDMI 1**. Die Attribute `hdmi_input` und `hdmi_port` enthalten die Bezeichnung und die Nummer. Der Sensor **Aktive Quelle** lässt sich in Automationen verwenden. **App** liefert weiterhin den Namen der Android-App. Die ursprünglichen Sitzungsdaten bleiben unter `session_*` verfügbar.

Einzelne Fernseher melden nur eine Liste der vorhandenen Anschlüsse. Wenn der aktive Anschluss nicht eindeutig erkennbar ist, zeigt die Integration keine HDMI-Nummer an. Ein externer Google-TV-Stick kennt den gewählten Anschluss des Fernsehers meist nicht.

## Bilder und Fernbedienung

Das Senderlogo, Cover und Sendungsbild erfordern einen kompatiblen Bildexport der abgespielten App. Bei Luma Dock kann **Sendungsbild oder Hintergrund** das Vorschaubild anzeigen, auch wenn die Sitzung `none` meldet. Bei fehlenden Bildern bleibt die jeweilige Entität nicht verfügbar. Dieses Repository enthält ausschließlich die Home-Assistant-Integration, Tests und die optionale Karte.

Für die Zusatzkarte kopiere [wohnzimmer-tv.js](www/wohnzimmer-tv.js) nach `/config/www/`. Registriere `/local/wohnzimmer-tv.js?v=1.2.0` als JavaScript-Modul. Verwende [dashboard.json](dashboard.json) in einem neuen Dashboard und passe die beiden Entitäten und die App-Pakete an. Die Karte wird separat installiert.

Home Assistant kann App-Namen und Titel im Verlauf speichern. Entferne persönliche Daten, Tokens, Netzwerkadressen und Stream-URLs aus Fehlerberichten.
