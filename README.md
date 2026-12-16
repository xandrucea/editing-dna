# Editing DNA 0.0.1

Lokaler Medieninspektor für macOS als erster Baustein von Editing DNA. Diese Version liest die technischen Informationen **einer ausgewählten Datei** mit FFprobe aus. Kein Archivscan, keine Datenbank, kein automatisches Matching und kein Final-Cut-Import – diese Aufgaben bleiben in der zentralen TODO.md.

## Schnellstart auf deinem Mac

1. ZIP entpacken (in einen normalen, beschreibbaren Ordner, nicht auf eine schreibgeschützte NTFS-Platte).
2. Im Terminal in den entpackten Ordner `Editing-DNA` wechseln. Tipp: `cd ` eingeben, den Ordner vom Finder ins Terminal ziehen und Enter drücken.
3. Voraussetzungen prüfen:

   ```sh
   python3 --version
   ffprobe -version
   ffmpeg -version
   ```

   Benötigt: Python **3.9 oder neuer** mit Standardbibliothek und FFprobe. FFmpeg wird zusätzlich zum *Erzeugen* eigener synthetischer Testmedien benötigt; im ZIP liegen bereits Testmedien. Keine Python-Pakete, kein API-Key, kein Server im Internet. Wenn Homebrew bereits eingerichtet ist und die Werkzeuge fehlen, kannst du sie z. B. mit `brew install python ffmpeg` installieren. Die Kompatibilität der jeweiligen Homebrew-Version mit deinem macOS bitte lokal prüfen. Falls Homebrew nicht installiert ist, siehe https://brew.sh/; keine Systeminstallation wird automatisch ausgeführt.
4. Starten:

   ```sh
   bash start.command
   ```

   Alternativ `python3 -m editing_dna.server`. Der Browser öffnet sich normalerweise automatisch. Falls nicht, öffne **http://127.0.0.1:8765**. Falls Port belegt: `bash start.command --port 8766`.
5. Beenden mit **Ctrl+C** im Terminal. Das Browserfenster allein beendet den Prozess nicht.

`start.command` ist auch als Finder-Startdatei gedacht. Wenn macOS die Ausführung blockiert, nutze den Terminal-Befehl oben; keine Sicherheitseinstellungen deaktivieren.

## Benutzung und erster Abnahmetest

Die Seitenleiste enthält die mitgelieferten **synthetischen** Testmedien.

- Kamera IMG_0001.MOV anklicken: 3 s, 480 × 270, 25 fps, Video + Audio.
- DJI · durchgehende Tonspur: 18 s, Audio ohne Video, 48 kHz mono. Die Container-Zeit zeigt 16:00:00, die Kameradatei 10:00:01 UTC. Die synthetische Gerätegrundzeit weicht +6 h ab, und der Clip beginnt eine Sekunde später. Noch keine Synchronisation oder Zeitkorrektur.
- Screen Recording: simulierte Bildschirmaufnahme mit gemeinsamer Tonspur; 640 × 360.
- Konvertiertes MP4: 320 × 180, Audio vorhanden, ursprüngliche Aufnahmezeit im Container absichtlich entfernt. Der angezeigte Dateisystemzeitpunkt ist **kein Beleg für die Aufnahmezeit**.
- Gleichnamige Kamera-Datei aus einem anderen Ordner: anderer Inhalt; in dieser Version werden die Dateien nicht verknüpft.
- Video ohne Ton: Status VIDEO OHNE AUDIO.
- Defekte Datei: verständliche Fehlermeldung. Der letzte erfolgreich gelesene Datensatz bleibt sichtbar.
- Die alte synthetische FCPXML ist als zukünftiger Testfall aufgeführt, noch nicht importierbar.
- Auf macOS „Datei auswählen“ anklicken; dies öffnet einen nativen Dateidialog via osascript. Falls dieser nicht funktioniert oder der Ordner nicht freigegeben ist, das Pfadfeld benutzen.
- Für eine eigene Datei: Im Finder markieren, **⌥⌘C** kopiert den absoluten Pfad. Einfügen und „Untersuchen“ klicken (keine Anführungszeichen um den Pfad). Teste eine MOV-Datei, eine MP4 und eine echte DJI-WAV, idealerweise auch eine Datei auf einer angeschlossenen externen Festplatte. Nur einzeln ausgewählte Dateien werden untersucht.
- Kontrolliere, ob die Metadaten und die Systemeinstellungen angezeigt werden. Entferne eine ausgewählte Test-Festplatte nur nach sicherem Auswerfen; ein nicht mehr erreichbarer Dateipfad muss eine Fehlermeldung liefern. Es wird in dieser Version noch kein gespeicherter Plattenindex geführt.

Bitte keine echten Archivdateien für Git oder ChatGPT hochladen, sofern du das nicht ausdrücklich möchtest.

## Zielumgebung erfassen (noch offen)

Im Projektordner:

```sh
python3 -m editing_dna.environment
```

Das Skript zeigt Betriebssystem, Architektur, Python-, FFmpeg-/FFprobe-Version, freien Speicher und die Version einer Final-Cut-Installation an den üblichen App-Pfaden. Wenn Final Cut nicht erkannt wird: im Programm „Über Final Cut Pro“ öffnen und Version notieren. Für die spätere XML-Integration aus einem **Testprojekt** eine XML-Datei exportieren und im Texteditor die Versionsangabe im FCPXML-Element prüfen. XML nicht mit Editing DNA importieren; das ist v0.0.3. DJI-Modell und typische Dateiformate bitte ebenfalls notieren. Diese Angaben wurden in der Cloud nicht verifiziert.

## Automatisierte Tests

Aus dem Projektordner:

```sh
python3 -m unittest discover -s tests -v
```

Die 12 Tests prüfen Metadaten aller synthetischen Medien, identische SHA-256-Prüfsummen und Dateigrößen/Änderungszeiten vor und nach Zugriff, schreibgeschützte Datei mit Unicode-Pfad, fehlende/ungültige Dateien, Zeitherkunft, Namenskollisionen, HTTP-API, lokale Zugriffsbeschränkung und eine einzelne parallel ausführbare Abfrage.

Falls `fixtures/` nicht vorhanden ist, die Daten lokal generieren:

```sh
python3 scripts/generate_fixtures.py
```

Hierfür sind FFmpeg mit libx264, AAC und PCM erforderlich. Das Skript überschreibt keinen vorhandenen fixtures-Ordner. Die enthaltene FCPXML ist ein synthetischer Parser-Testfall, **kein in Final Cut validiertes Projekt**. Sie referenziert absichtlich einen nicht erreichbaren Testpfad. Das Datenmanifest `fixtures/manifest.json` enthält Sollwerte und zukünftige Audio-Matching-Referenzen. Der Generator erzeugt keine echten Medien eines Nutzers.

Optional: `scripts/smoke_browser.py` ist ein Entwickler-Browsertest mit Playwright/Chromium, nicht Teil der Laufzeitabhängigkeiten. In der Cloud fehlte ein funktionsfähiges Chromium-Binary, weshalb dieser Test offen ist.

## Was wird gespeichert?

Keine Datenbank in v0.0.1. Die Metadaten werden lediglich im Browser angezeigt und nach einem Neustart nicht gespeichert. Dateien bleiben an ihren vorhandenen Pfaden. FFprobe liest Container- und Spurinformationen; es wird kein Videomaterial gerendert oder umkodiert. Das Betriebssystem kann beim normalen Lesen die Zugriffszeit aktualisieren. Die App bindet ausschließlich an 127.0.0.1, lädt keine externen Ressourcen, besitzt keine Upload-Funktion und speichert keine privaten Dateipfade in Git.

## Projektstruktur

- `editing_dna/media.py`: read-only-Mediendatei-Validierung und FFprobe-Metadaten
- `editing_dna/environment.py`: Abhängigkeiten und lokale Systeminformationen
- `editing_dna/server.py`: lokale HTTP-Schnittstelle mit Einzeldatenabfrage
- `editing_dna/static/`: Browser-Oberfläche
- `scripts/generate_fixtures.py`: synthetisches Testmaterial
- `fixtures/`: generiertes Testset (im ZIP enthalten, in Git ignoriert)
- `tests/`: automatisierte Tests
- `docs/architecture.md`: technische Abgrenzung
- `TODO.md`: einziger verbindlicher Entwicklungsplan
- `CHANGELOG.md`: Umsetzung und tatsächlicher Teststatus

Der ZIP-Ordner enthält ein bereits initialisiertes lokales Git-Repository mit Commit und Tag v0.0.1. Es gibt kein entferntes Repository. Mit `git status` und `git log --oneline` kannst du den Zustand überprüfen.

## Weiterentwicklung

Vor v0.0.2 zuerst die lokale Mac-Abnahme aus TODO.md abschließen. Für die nächste ChatGPT-Sitzung den Ordner (ohne private Medien) oder die unveränderte ZIP bereitstellen. Nicht erneut bei null anfangen: aktuelle TODO, Changelog und vorhandenen Code prüfen.
