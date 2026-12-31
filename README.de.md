# Android TV – MediaSession & Fernbedienung

Die Integration zeigt die laufende App, den Medientitel und den aktiven HDMI-Eingang in Home Assistant an. Über die Fernbedienung steuerst du Wiedergabe, Navigation und Ton.

Die Integration verbindet sich per ADB direkt mit jedem Fernseher und legt einen eigenen Mediaplayer und eine Fernbedienung an. Du brauchst keine weitere TV-Integration.

[Einrichtung](#einrichtung) · [Umstieg](#umstieg) · [HDMI-Geräte](#geräte-und-ton-über-hdmi-cec) · [Dashboard-Karte](#bilder-und-fernbedienung)

<p align="center">
  <a href="https://github.com/einfall/ha-android-media-session/blob/main/docs/android-tv-player.png"><img src="https://raw.githubusercontent.com/einfall/ha-android-media-session/main/docs/android-tv-player.png" width="380" alt="Netflix im Mediaplayer mit Steuerkreuz, Lautstärketasten und zehn App-Kacheln"></a>
  <a href="https://github.com/einfall/ha-android-media-session/blob/main/docs/android-tv-activities.png"><img src="https://raw.githubusercontent.com/einfall/ha-android-media-session/main/docs/android-tv-activities.png" width="380" alt="Geöffnete Liste „Aktuelle Aktivität“ mit App-Logos und ausgewähltem Luma Dock"></a><br>
  <em>Beispielansichten für Version 2.4.3. Starte Apps unter dem Steuerkreuz oder über „Aktuelle Aktivität“.</em>
</p>

## Einrichtung

1. Schalte den Fernseher ein und aktiviere das Netzwerk-Debugging. Die Integration nutzt `adb-shell[async]` über TCP, meist auf Port `5555`. Die Verbindung ist unverschlüsselt. Nutze sie nur in einem vertrauenswürdigen Heimnetz und gib den Port nicht im Internet frei. Die separate TLS-Kopplung von Android mit Zahlencode wird nicht unterstützt.
2. [Öffne das Repository im Marktplatz oder in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=einfall&repository=ha-android-media-session&category=integration). Alternativ kannst du `https://github.com/einfall/ha-android-media-session` als benutzerdefiniertes Repository vom Typ **Integration** hinzufügen. Installiere die Integration und starte Home Assistant Core neu. Für eine manuelle Installation kopierst du `custom_components/wohnzimmer_adb` in den entsprechenden Ordner im Konfigurationsverzeichnis.
3. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen**. Wähle **Android TV – MediaSession & Remote**. Gib dem Fernseher einen Namen und trage seine IP-Adresse oder seinen Hostnamen sowie den ADB-Port ein. Alle optionalen Felder kannst du leer lassen.
4. Sende das Formular ab und bestätige die Verbindungsanfrage, falls sie am Fernseher erscheint. Die Integration erzeugt lokal ihren eigenen ADB-Schlüssel und verbindet sich nach einem Abbruch automatisch neu. Wiederhole die Einrichtung für jeden Fernseher.

Optional kannst du den TV-Medienplayer des Herstellers für die Eingangswahl und einen Lautsprecher wie Sonos für Lautstärke und Stummschaltung zuordnen. Der gewählte Lautsprecher wird auch dann geregelt, wenn er gerade eine andere Quelle abspielt. Schaltet der Fernseher ADB im Standby ab, kannst du seine MAC-Adresse für Wake-on-LAN hinterlegen. Ob er sich damit einschalten lässt, hängt von Netzwerk und Firmware ab.

### Fernbedienung im Mediaplayer

Öffne auf der Geräteseite des Fernsehers unter **Steuerung** den **Mediaplayer**. Ab Version 2.2 findest du dort ein Steuerkreuz mit **OK** und die Tasten **Zurück**, **Home**, **Menü**, **Lauter**, **Stumm** und **Leiser**. Cover, Wiedergabe und Quellenwahl bleiben im selben Fenster.

Die Integration registriert das lokale JavaScript-Modul automatisch. Du brauchst dafür keine zusätzliche Dashboard-Karte. Ob die Tasten angezeigt werden, hängt davon ab, ob deine Home-Assistant-Oberfläche `custom_ui_more_info` unterstützt.

### Aktuelle Aktivität der Fernbedienung

Öffne unter **Steuerung** die **Fernbedienung**. Im Feld **Aktuelle Aktivität** und in der aufgeklappten Liste erscheint neben dem Namen das verfügbare App-Logo. Die Auswahl startet die App auf diesem Fernseher. Die Reihenfolge und die Namen für Automationen bleiben erhalten. Fehlt ein Bild oder unterstützt die Oberfläche das Menü mit Bildern noch nicht, bleibt der Name lesbar.

### Installierte Apps starten

Tippe unter dem Steuerkreuz auf eine App, um sie direkt auf diesem Fernseher zu öffnen. Ein Rahmen markiert die aktive App. Scrolle für weitere Apps durch die Liste. Auf der optionalen Dashboard-Karte stehen die eingerichteten Favoriten zuerst. Über **Alle anzeigen** erreichst du die übrigen Apps.

Die Integration fragt beim Verbindungsaufbau und danach alle 15 Minuten ab, welche Apps der Fernseher starten kann. Gibt es eine TV- und eine Mobilansicht, öffnet sie die TV-Ansicht. Auf älteren Geräten ohne diese Abfrage erscheinen die erkannten installierten Apps aus dem Katalog. Bei fehlendem Logo siehst du Initialen, bei unbekannten Apps gegebenenfalls einen gekürzten Paketnamen. Das Attribut `launchable_apps` enthält die Kacheln. Der Diagnosesensor **Installierte Apps** darf deaktiviert bleiben.

### App-Symbole

Auf Android TV und Google TV zeigt der Sensor **App** das Logo der aktiven App. Bei laufender Sendung oder aktivem Hintergrund steht es neben dem App-Namen über dem Steuerkreuz. Das große Bild bleibt erhalten. Fehlt ein Cover, zeigt der Mediaplayer dort das App-Logo. Bei HDMI hat das Bild des angeschlossenen Geräts Vorrang.

Der [lokale Katalog](custom_components/wohnzimmer_adb/app_logo.py) enthält 50 Symbole. Dazu gehören waipu.tv, Disney+, HBO, HBO Max, Prime Video, Amazon Music, Apple TV, TiviMate, Paramount+, Netflix, YouTube, iTV, Luma Dock und Google TV. Die Startseite von Amazon erscheint als **Fire TV** mit Logo. Die Fernbedienung zeigt pro Gerät nur die dort erkannten Apps.

Das Attribut `app_icon` des Mediaplayers liefert den lokalen Pfad. Bei HDMI, im Standby und für unbekannte Apps entfällt das Attribut. Die Logos benötigen keinen Internetzugriff.

### Umstieg

Aktualisiere die Integration und starte Core neu. Lade danach Home Assistant im Browser neu oder öffne die Companion App erneut. **Direkte Verbindungen aus den Versionen 2.0 bis 2.3** behalten ihren gewählten Schlüssel und ihre Entitäts-IDs.

**Einträge aus Version 1.x und Verbindungen über die ADB-Integration aus Version 2.0** musst du manuell umstellen. Seit Version 2.1 unterstützt die Integration ausschließlich direkte Verbindungen. Sie stellt keine Einträge automatisch um und löscht sie auch nicht.

1. Prüfe, welche Skripte, Automationen und Dashboards noch Entitäten oder Aktionen der bisherigen ADB-Integration verwenden. Stelle sie nach Möglichkeit auf den Player und die Fernbedienung dieser Integration um.
2. Deaktiviere nur den Eintrag dieses Fernsehers unter **Android Debug Bridge**, damit keine zwei Verbindungen konkurrieren.
3. Wähle beim bestehenden Eintrag von **MediaSession & Remote** die Option **Neu konfigurieren**. Gib die Adresse und den ADB-Port ein und bestätige den neuen Schlüssel am TV.

Beim Neukonfigurieren bleiben die Entitäts-IDs und der interne Name `wohnzimmer_adb` erhalten. Wenn du den TV entfernst und wieder hinzufügst, legt Home Assistant ein neues Gerät an. Prüfe danach die Entitäts-IDs in deinen Dashboards und Automationen.

### Diagnose

**TV-System** zeigt zum Beispiel **Android TV 11**, **Google TV (Android 12)** oder **Fire TV (Fire OS 7.7.1.3)**. Die Integration prüft Systemmerkmale und bei Bedarf den Launcher. Fehlt bei Fire TV die Fire-OS-Version, steht dort die Android-Basisversion. Bei unklarer Oberfläche erscheint nur die bekannte Android-Version. Der bisherige Sensor **Android-Version** bleibt für Automationen erhalten und ist bei neu eingerichteten Geräten standardmäßig ausgeblendet.

**ADB-Verbindung** zeigt, ob das Gerät gerade erreichbar ist. Manche Fernseher bleiben im Standby verbunden. Bei **Getrennt** bleiben die zuletzt empfangenen Angaben zu System, Hersteller, Modell, Netzwerkschnittstelle und Systemstart sichtbar, auch nach einem Neustart von Home Assistant. Das Attribut `cached` kennzeichnet gespeicherte Werte. Vor der ersten Messung bleiben fehlende Angaben unbekannt.

**Letzte ADB-Verbindung** zeigt den Verbindungsaufbau. **Letzte Aktualisierung** zeigt Datum und Uhrzeit der letzten erfolgreichen Abfrage in der Zeitzone von Home Assistant. Die Anzeige aktualisiert sich bei bestehender Verbindung etwa einmal pro Minute und bleibt bei einer Trennung auf der letzten erfolgreichen Messung stehen. Für Automationen enthält das Attribut `timestamp` den ISO-Zeitstempel.

Der lokale Diagnosespeicher enthält keine Medien, Bilder oder App-Listen. Beim Entfernen des Geräts wird er gelöscht. Der standardmäßig deaktivierte Sensor **Installierte Apps** zählt bei bestehender Verbindung die Pakete und listet sie im Attribut `packages` auf.

## Aktive Quelle

Mit `media_player.select_source` startest du eine App über ihren bekannten Namen oder die Paket-ID. Ein vorangestelltes `!` beendet eine installierte, unterstützte Streaming-App, zum Beispiel `!com.netflix.ninja`. Für gemeldete Eingänge von HDMI 1 bis 4 ohne passende Herstellerquelle sendet die Integration die jeweilige HDMI-Taste. Manche Fernseher ignorieren diese Tasten.

Bei einem erkannten Eingang zeigt der Player zum Beispiel **HDMI 1**. Die Attribute `hdmi_input` und `hdmi_port` enthalten die Bezeichnung und die Nummer. TCL-Geräte können eine CEC-Geräte-ID wie `HDMI100004` anstelle eines Hardware-Tokens melden. Die Integration ordnet die tatsächlich ausgewählte TV-Sitzung dem gemeldeten physischen Anschluss zu. Ein eingeschaltetes CEC-Gerät allein reicht zur Erkennung nicht aus. Der Sensor **Aktive Quelle** lässt sich in Automationen verwenden. **App** liefert weiterhin den Namen der Android-App, beispielsweise Live-TV bei HDMI. Die ursprünglichen Sitzungsdaten bleiben unter `session_*` verfügbar.

Einzelne Fernseher melden nur eine Liste der vorhandenen Anschlüsse. Wenn der aktive Anschluss nicht eindeutig erkennbar ist, zeigt die Integration keine HDMI-Nummer an. Ein externer Google-TV-Stick kennt den gewählten Anschluss des Fernsehers meist nicht.

## Geräte und Ton über HDMI-CEC

Bei erkannter Konsole zeigt der Player etwa **PlayStation 5** als Titel und **HDMI 1** als zweite Zeile. Die Sensoren **HDMI-Gerät**, **HDMI-Gerätestatus** und **HDMI-Audioausgabe** melden Gerät, Betriebszustand und das aktive externe Audiosystem. Die ursprünglichen Sitzungsdaten bleiben in den Attributen erhalten. Die Fernbedienung listet unter **Mehr** die erkannten Anschlüsse auf.

Jeder gemeldete Eingang erhält einen eigenen Sensor. Dessen Attribut `active` zeigt, ob der Anschluss gerade ausgewählt ist. `power` ist der letzte vom Gerät gemeldete CEC-Zustand. Eine eingeschaltete Konsole kann auch im Hintergrund weiterlaufen. CEC-Meldungen können verzögert sein. Ein Anschluss ohne CEC-Meldung kann belegt sein. `arc_established` beschreibt die gemeldete ARC-Verbindung. `earc_enabled` zeigt nur die Einstellung.

<p align="center">
  <a href="https://github.com/einfall/ha-android-media-session/blob/main/docs/android-tv-device.png">
    <img src="https://raw.githubusercontent.com/einfall/ha-android-media-session/main/docs/android-tv-device.png" width="900" alt="Geräteseite in Home Assistant mit TV-Steuerung, HDMI-Sensoren und Aktivitätsverlauf">
  </a><br>
  <em>Die PlayStation 5 ist an HDMI 1 aktiv. Der Ton läuft über die Sonos Arc an HDMI 2.</em>
</p>

Beispiel für einen Grundriss mit einem Gerät namens „Android TV Plus“ und einer Konsole an HDMI 1. Passe die Entitäts-ID an dein Gerät an.

```jinja
{{ is_state('sensor.android_tv_plus_hdmi_1', 'PlayStation 5')
   and is_state_attr('sensor.android_tv_plus_hdmi_1', 'active', true)
   and is_state_attr('sensor.android_tv_plus_hdmi_1', 'power', 'on') }}
```

## Bilder und Fernbedienung

Das Senderlogo, Cover und Sendungsbild erfordern einen kompatiblen Bildexport der abgespielten App. Bei Luma Dock kann **Sendungsbild oder Hintergrund** das Vorschaubild anzeigen, auch wenn die Sitzung `none` meldet. Bei fehlenden Bildern bleibt die jeweilige Entität nicht verfügbar. Dieses Repository enthält ausschließlich die Home-Assistant-Integration, Tests und die optionale Karte.

Bei einer erkannten PlayStation oder einem Fire TV zeigen der Mediaplayer und **Senderlogo oder Cover** das lokal gespeicherte Logo des ausgewählten HDMI-Geräts. Einen gekürzten CEC-Namen wie `Amazon Fire?T` zeigen der HDMI-Anschluss, **HDMI-Gerät** und **Medientitel** als **Amazon Fire TV** an. Welche App auf dem Stick läuft, erfährt der Fernseher darüber nicht.

Für die Zusatzkarte kopiere [wohnzimmer-tv.js](www/wohnzimmer-tv.js) nach `/config/www/`. Registriere `/local/wohnzimmer-tv.js?v=2.4.0` als JavaScript-Modul. Verwende [dashboard.json](dashboard.json) in einem neuen Dashboard und passe die beiden Entitäten und die App-Pakete an. Die Karte wird separat installiert.

<p align="center">
  <a href="https://github.com/einfall/ha-android-media-session/blob/main/docs/android-tv-remote.png"><img src="https://raw.githubusercontent.com/einfall/ha-android-media-session/main/docs/android-tv-remote.png?v=2.4.3" width="360" alt="PlayStation 5 an HDMI 1, Ton über Sonos Arc und sechs App-Favoriten"></a>
  <a href="https://github.com/einfall/ha-android-media-session/blob/main/docs/android-tv-fire-tv.png"><img src="https://raw.githubusercontent.com/einfall/ha-android-media-session/main/docs/android-tv-fire-tv.png" width="360" alt="Fire TV mit markierter Startseite und zwölf App-Kacheln"></a><br>
  <em>Die optionale Dashboard-Karte mit Beispieldaten für PlayStation 5 und Fire TV. „Alle anzeigen“ öffnet die vollständige App-Liste.</em>
</p>

Home Assistant kann App-Namen und Titel im Verlauf speichern. Entferne persönliche Daten, Tokens, Netzwerkadressen und Stream-URLs aus Fehlerberichten.
