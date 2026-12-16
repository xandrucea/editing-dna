# Changelog

## v0.0.1 – 2026-12-16

Status: Implementierung in der Linux-Entwicklungsumgebung abgeschlossen; macOS-Abnahme offen.

### Implementiert
- Lokale Browser-Oberfläche: einzelne Medien per absolutem Pfad, synthetischen Beispielen oder macOS-Dateidialog auswählen.
- FFprobe read-only: Container, Video-/Audiospuren, Dauer, Dateigröße, Auflösung, Bildrate, Zeitbasis, Abtastrate, Kanäle, Zeitangaben mit Herkunft und Rohmetadaten.
- Lokaler Start, Abhängigkeits-/Systemprüfung, verständliche Fehlermeldungen, begrenzte Abfragezeit sowie nur eine aktive Abfrage.
- Synthetisches Testset mit vier Kamera-Aufnahmen, langer DJI-ähnlicher WAV, simuliertem Screen Recording, konvertierter Variante, Datei ohne Ton, defekter Datei und XML-Testfall; 6h Geräteuhrdifferenz im Manifest und Medienmetadaten.
- Zentrale TODO.md aus v1.2 fortgeschrieben. Lokales Git, kein Remote, keine Automatisierung.

### Tatsächlich getestet
- Linux x86_64, Python 3.12.16, FFprobe 7.1.6: **12/12 unittest-Tests bestanden**.
- Reale synthetische Medien wurden via FFprobe gelesen. SHA-256, Größe und Änderungszeit unverändert, auch schreibgeschützte Testdatei mit Unicode-Pfad. Keine fremden Medien gelesen.
- HTTP-Endpunkte, Host-/Origin-/Token-Prüfungen und parallele Abfrageblockade getestet.
- CLI-Start über start.command auf dynamischem Port und HTTP-Statusabfrage bestanden.
- Python-Kompilierung, JavaScript-Syntax (node --check) und Shell-Syntax (bash -n) geprüft.
- Browser-Smoke-Test vorbereitet, aber nicht ausgeführt bis zur UI: Chromium-Launcher war vorhanden, das eigentliche Binary fehlte. Kein visueller Browser-Test bestätigt.
- macOS, Intel-iMac, native Dateiauswahl, Safari, reale DJI-Aufnahmen, externe NTFS-/ExFAT-Platten und Final Cut Pro nicht getestet. Native Abnahme anhand README.md nachholen.

### Bewusst nicht umgesetzt
SQLite, Festplattenscan, Wiederverknüpfung, XML-Import/-Export, Synchronisation, Proxys, Videoanalyse und Cut Replay bleiben in den geplanten Arbeitspaketen. Der Screen-Recording-Test ist eine synthetische Simulation, XML wurde nicht in Final Cut validiert.

Nächster Schritt: zuerst lokale Abnahme v0.0.1; danach v0.0.2 Medienindex/Festplatten/Grundlage für Cut Replay (Denkstärke Mittel).
