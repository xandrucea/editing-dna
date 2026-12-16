# Architektur – v0.0.1

## Entscheidung

Lokale Browseranwendung, Python-Standardbibliothek statt Framework. In der kleinen Anfangsversion ist das ausreichend und vermeidet zusätzliche Paketinstallation auf Intel-macOS. FFprobe erledigt die eigentliche Container-/Track-Inspektion. Keine generative KI.

```
Browser (HTML/CSS/JS)
  └── JSON API (127.0.0.1)
        ├── Environment: lokale Versions-/Abhängigkeitsprüfung
        ├── Native Picker: macOS choose file (nur auf Benutzeraktion)
        └── Media: Pfadprüfung → FFprobe → strukturierte Metadaten
```

Die Oberfläche sendet ausschließlich einen lokalen Pfad oder die Anforderung zum nativen Dateidialog, kein Video und keine Audiodatei. HTTP-Server und Medienlogik sind getrennt. FFprobe wird ohne Shell und mit Timeout gestartet. Zulässige Mediencontainer und Protokoll `file` sind eingeschränkt. Kein statischer Dateizugriff außerhalb der fest definierten UI-Routen. Nur Loopback, Host-/Origin-/Token-Prüfung bei POST, restriktive Content-Security-Policy, eine aktive Dateiabfrage. Kein Schutz gegen andere vollständig vertrauenswürdige lokale Programme beabsichtigt; Server nicht im Netzwerk veröffentlichen. Keine Originaldateien werden geschrieben.

Rohdaten zu Zeiten und Zeitbasen werden nicht interpretiert: FFprobe-Strings wie 25/1, 1/12800 oder 2026-12-15T10:00:01.000000Z bleiben erhalten. Die UI formatiert nur eine Anzeige. BWF-Zeitfelder ohne Zeitzone bleiben roh; Dateisystemzeiten werden als solche bezeichnet. Kein Frame-/Sample-Modell in diesem Schritt.

## Später – ausschließlich entsprechend TODO.md

Für Index/SQLite, Medienidentität, Audio-Matching, Sessions, Operationsmodell, Cut Replay und FCPXML sind separate Module vorgesehen; noch keine Platzhalter-Endpunkte, Datenbanktabellen, native Extension oder Implementierungen dafür. Die spätere Logik kann auf die unabhängige Metadatenfunktion aufbauen. Ein Wechsel zu FastAPI oder SwiftUI ist möglich, wenn es einen konkreten Grund gibt. Kein Rendering und keine generierte Timeline in v0.0.1.

## Entwicklungsumgebung

Linux x86_64, Python 3.12.16, FFmpeg/FFprobe 7.1.6. Ziel Intel-Mac mit macOS Sequoia; tatsächliche Zielumgebung noch zu prüfen. Ausführung im Browser (inkl. Safari) und nativer Dateidialog müssen auf dem Mac bestätigt werden. Keine Final-Cut-SDK-Funktion verwendet oder getestet.
