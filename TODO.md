# Editing DNA – zentrale Projekt-TODO

**Plan v1.2 · aktualisiert 16.12.2026 · Stand v0.0.1: Implementierung und Linux-Tests abgeschlossen; Mac-Abnahme offen**

Dieser konsolidierte Plan ersetzt die Projekt-TODO v1.0 und die separate Cut-Replay-Ergänzung v1.1 als Arbeitsgrundlage. Er wurde aus dem bisherigen Gespräch und der Cut-Replay-Ergänzungsdatei rekonstruiert. Fortschritt wird unten pro Arbeitspaket gepflegt. Nur diese TODO im Repository fortschreiben; technische Details dürfen in Dokumentation stehen, aber keine zweite konkurrierende Aufgabenliste anlegen.

## 0. Arbeitsweise für ChatGPT Work

- [ ] Vorhandenes Repository und Code prüfen. Privates GitHub-Repository nur nach Freigabe anlegen oder verbinden; keine öffentlichen Deployments oder tägliche Automatisierung.
- [ ] Diese Datei als `TODO.md` im Projekt führen, dazu `README.md`, `CHANGELOG.md` und bei Bedarf `docs/architecture.md`.
- [ ] Je Work-Durchlauf nur das erste offene Arbeitspaket umsetzen; kleine reproduzierbare Änderungen, Tests, Abnahmekriterien, offene Fehler und nächsten Schritt dokumentieren. Nur tatsächlich abgeschlossene Aufgaben abhaken. Git-Versionierung nutzen; keine Originalmedien, persönlichen Archivpfade, Zugangsdaten, Datenbanken oder Caches committen.
- [ ] Zielumgebung prüfen. Cloud-Tests ersetzen keine Tests auf dem Mac mit Final Cut Pro. Wenn lokaler Zugriff fehlt, Installationspaket/Code und konkrete lokale Testanweisungen bereitstellen; nicht getestete Kriterien offen lassen.
- [ ] Denkstärke: Mittel für klar begrenzte Module, Hoch für FCPXML, Synchronisation, deterministische Schnittlogik und native Integration; Extra Hoch nur bei begründetem Bedarf. Keine KI-API im Betrieb, solange mathematische Verfahren genügen.

## 1. Produktziel und Meilensteine

**v0.1.0 – erster nutzbarer Projektvorbereiter:** lokale Festplatten/Ordner katalogisieren, Video-, DJI-Mikrofon- und Bildschirmaufnahmen finden, passende Medien vorschlagen, Zuordnungen bestätigen, Filmprojekt zusammenstellen und als bearbeitbares FCPXML-Projekt an Final Cut übergeben. Bildschirmaufnahmen werden abhängig von vorhandener Evidenz automatisch oder manuell synchronisiert. Final Cut erzeugt bei Bedarf zunächst selbst Proxys. Der erste Entwicklungsschritt ist v0.0.1, nicht das gesamte MVP.

**v0.2 – technische Schnittassistenz und Cut Replay:** Aufnahmen analysieren, Vorschläge für Kürzungen, Entfernen von Bereichen, Schnitte und Geschwindigkeitsänderungen erzeugen; jeden Schritt speichern, sichtbar abspielen, pausieren, prüfen und korrigieren. Fehlerarchiv ab der ersten Replay-Version. Export geprüfter Schnittstände an Final Cut.

**v0.3–0.4 – Medienidentität, optionale eigene Proxys, persönliches Schnittprofil:** Konvertierungen zuverlässig wiedererkennen, alte Schnitte und Feedback auswerten, Referenzen dauerhaft sammeln.

**v0.5–1.0 – eigener Editor:** mehrspurige Timeline, manuelle Werkzeuge, Wiedergabe/Rendering, optionale KI und tiefere Final-Cut-Integration. Final Cut bleibt zunächst Werkzeug für Feinschnitt; kein vollständiger Ersatz als Voraussetzung.

## 2. Architektur und Schutz der Medien

- Lokale macOS-Anwendung: zunächst Browser-Oberfläche (localhost) und Python-Backend, z. B. FastAPI; SQLite. Kernlogik von UI und Final-Cut-Brücke trennen, damit später SwiftUI/native App möglich ist. Kein Netcup/öffentlicher Server erforderlich; standardmäßig nur 127.0.0.1. Eingaben/Pfade validieren, XML ohne externe Entitäten parsen.
- FFmpeg/ffprobe für Metadaten, Dekodierung, Audio und optional Proxy-Erzeugung; NumPy/SciPy für Audiovergleich; OpenCV für Bewegungsanalyse. Audalign evaluieren, nicht ungeprüft voraussetzen.
- Intel-iMac17,1 mit OpenCore/macOS Sequoia und externe Laufwerke (NTFS lesend, ExFAT) berücksichtigen; tatsächliche Umgebung, Python/FFmpeg-Verfügbarkeit, freier Speicher und Final-Cut-Version prüfen.
- Originale ausschließlich lesend öffnen. Keine Datei umbenennen, löschen, verschieben oder Metadaten überschreiben; keine direkte Manipulation von Final-Cut-Mediatheken. Nur in gewählten Arbeits-/Cache-Ordnern schreiben. Dateiverknüpfungen statt unnötiger Kopien; keine Videokopie pro Projekt/Operation.
- Index und Analyseergebnisse persistent und versioniert speichern, inkrementell aktualisieren; CPU-/Worker-Limit, Fortschritt, Pause an sicheren Grenzen, Abbruch, Wiederaufnahme und Fehlerliste. Kein vollständiges Dekodieren aller Archivdateien beim ersten Scan.
- Datenmodell: Volume, Dateiinstanz, logische Aufnahme, Medienvariante, Tracks, Medienzuordnung/Offset, Session, Projekt/Clip, Analyse, Operation, Projektversion, Feedback und Export. Audio-Zuordnung ist eine Beziehung, keine gemeinsame Datei-ID. Zeitangaben mit Herkunft/Zeitzonenstatus, unbekannte Zeiten nicht erfinden. Frame-/samplegenaue rationale Zeitwerte; Quellzeit und Timelinezeit getrennt.
- Schnittentscheidungen nichtdestruktiv als Operationen protokollieren (siehe v0.0.2/0.0.6). FCPXML für Datenaustausch, keine vollständige öffentliche Live-Timeline-API voraussetzen. Navigation und tatsächliche Bearbeitung unterscheiden.

## 3. Entwicklung bis zum ersten Release

### v0.0.1 – Lokaler Start und Testmaterial

- [x] Minimalen lokalen Startweg, Abhängigkeitsprüfung, Installationsanleitung und einfache Oberfläche erstellen. Keine vollständige Archivverwaltung oder KI in diesem Durchlauf.
- [x] Tatsächliche macOS-/Final-Cut-Version, XML-Version (wenn verfügbar), Mac-Architektur, DJI-Modell und typische Medienformate erfassen bzw. lokale Prüfschritte dokumentieren.
- [x] Kleines Testset vorbereiten: 3–5 Videos mit Kameraton, 1–2 DJI-WAVs (eine lange Aufnahme mit mehreren Videoausschnitten), 1 Screen Recording, 1 konvertierte Videodatei, 1 alte FCPXML-Datei. Zusätzlich gleiche Dateinamen mit unterschiedlichem Inhalt, fehlender Ton und Zeitversatz. Echte Medien bleiben lokal; synthetische Fixtures zulässig.
- [x] Fehlerfälle und erwartete Ergebnisse als Testmanifest festhalten. Datei auswählen, Medieninformationen auslesen und anzeigen.
- **Abnahme:** Anwendung startet lokal, Testdaten auswählbar, Medieninformationen korrekt, Installationsanleitung und Tests dokumentiert. Bei fehlendem Mac-Zugriff lokale Abnahme offen lassen.
- [ ] **Lokale Mac-Abnahme (noch offen):** README-Schritte auf Alex' Intel-Mac ausführen, native Dateiauswahl und Browseroberfläche prüfen, echte MOV/MP4/DJI-WAV sowie externe Festplatte testen. Tatsächliche macOS-, FFprobe- und Final-Cut-Version sowie DJI-Modell nachtragen. Erst danach v0.0.2 beginnen.
- **Nachweis 16.12.2026:** Code, Startskript, Testmanifest und synthetische Fixtures erstellt. 12/12 automatisierte Linux-Tests bestanden; JS-/Shell-Syntax geprüft. Chromium-Browsertest wegen fehlendem Binary nicht gelaufen. macOS/Final Cut nicht getestet. Keine späteren Module begonnen. Siehe CHANGELOG.md.

### v0.0.2 – Medienindex, Festplatten und Grundlage für Cut Replay

- [ ] Benutzergewählte Ordner und Volumes rekursiv scannen; Videos, Audio, Screen-Recording-Kandidaten, XML/FCPXML/FCPXMLD und Final-Cut-Backups erkennen. `.fcpbundle` als Paket katalogisieren, interne Medien nur nach Freigabe lesen; Caches und Symlink-Schleifen vermeiden.
- [ ] Metadaten via ffprobe: Pfad, Name, Größe, Format, Dauer, Auflösung, Orientierung, Bildrate, Tracks, Zeitangaben, Timecode soweit vorhanden.
- [ ] Volume-Identität (UUID soweit vorhanden, sonst nachvollziehbare Ersatzidentität), Pfad, Online-/Offline-Status und Scanzeit speichern; gleichnamige Volumes nicht verwechseln. Manuelles Scannen, später Erkennung neu angeschlossener Datenträger mit Opt-in; Offline-Einträge behalten und inkrementell aktualisieren.
- [ ] Archivansicht mit Suche/Filtern nach Typ, Datum, Volume und Verfügbarkeit; benötigte Offline-Festplatte anzeigen.
- [ ] Geräteprofile mit Zeitkorrektur je Gerät/Zeitraum: DJI vermuteter Versatz 6 h, Richtung noch unbekannt; Originalzeit und korrigierte Zeit getrennt, Sommerzeit/UTC/Geräteuhr unterscheiden.
- [ ] Cut-Replay-Grundlage: Datenmodell für unveränderliches Änderungsprotokoll, Ausgangszustand, Projektversionen, stabile Clip-/Operations-IDs vorsehen. Noch keine Replay-Oberfläche.
- **Abnahme:** Zwei Laufwerke katalogisieren, eines abziehen/wieder verbinden; kein Verlust und kein unnötiger Vollscan; NTFS lesend. Schema-Migrationen und persistente IDs testen.

### v0.0.3 – FCPXML-Import und Wiederverknüpfung

- [ ] Alte FCPXML/XML-Pakete lesend importieren: Quellen, Timelines, Start-/Endzeiten, Rollen, relevante Metadaten; XML-Versionen explizit behandeln.
- [ ] Alte `.fcpbundle` und automatische Backups katalogisieren; zunächst XML aus einer Kopie in Final Cut exportieren lassen, proprietäre Datenbanken nicht direkt bearbeiten.
- [ ] Quelldateien anhand ursprünglichen Pfads, Dateiname ohne Endung, Dauer, Bildrate und weiterer Metadaten suchen. Auch konvertierte MOV/MP4-Versionen als Kandidaten; nicht allein nach Namen zuordnen.
- [ ] Hash bei Bedarf für bytegleiche Duplikate; Inhaltsfingerabdrücke später ausbauen. XML allein erlaubt ohne Original/Proxy/Referenz keinen sicheren Bildvergleich.
- [ ] Status: bestätigt, wahrscheinlich, mehrdeutig, offline, fehlt. Unsichere Treffer manuell bestätigen; alte XML nie überschreiben.
- **Abnahme:** Altes Projekt importieren, verschobene Datei wiederfinden, falsche gleichnamige Datei nicht automatisch zuordnen, Offline-Quelle anzeigen.

### v0.0.4 – DJI Audio Matching und Synchronisation

- [ ] Kameraton und DJI-WAVs auf gemeinsames Vergleichsformat dekodieren (z. B. mono/reduzierte Abtastrate); Originalspuren unberührt lassen.
- [ ] Kandidatensuche anhand Zeitüberlappung inkl. möglicher ±6 h Geräteabweichung; Zeitfilter bei unzuverlässigen Konvertierungsmetadaten erweitern/überspringen.
- [ ] Audio-Fingerabdruck für Kandidaten, Kreuzkorrelation oder vergleichbares Verfahren für exakte Offsets. Score als Heuristik, nicht als ungeprüfte Wahrscheinlichkeit.
- [ ] Mehrere kurze Videos zu langer WAV, mehrere DJI-Dateien je Video, segmentierte Aufnahmen, Sender und Kanäle berücksichtigen. Gerätezeitkorrektur anhand mehrerer eindeutiger Matches ableiten.
- [ ] Drift langer Aufnahmen messen und bei Überschreiten einer Toleranz warnen/manuelle Korrektur ermöglichen; keine Originale resamplen. Fehlender Kameraton, Musik, unterschiedliche Mikrofonpositionen, leise/mehrdeutige Signale behandeln; keine erzwungene Zuordnung.
- [ ] Trefferliste mit Hörprobe, Offset, Bestätigung/Ablehnung und persistenter Speicherung. Fingerabdrücke cachen, nur relevante Dateien analysieren.
- **Abnahme:** Mehrere Videos einer langen WAV zuordnen, auch bei 6 h Zeitversatz und umkodierter Datei mit erhaltenem Ton; Testsignal/Hörprobe. Ziel bei geeigneten kurzen Clips höchstens ein Frame Restversatz; schwierige/lange Fälle dokumentieren.

### v0.0.5 – Screen Recordings und Sessions

- [ ] Bildschirmaufnahmen anhand Metadaten/Dateinamen als Kandidaten klassifizieren, manuelle Kennzeichnung erlauben; Auflösung allein genügt nicht.
- [ ] Video, Audio und Bildschirmaufnahmen zu Sessions gruppieren (Zeitüberlappung, Ordner, Geräte, Audio-Matches, manuell). Gemeinsamen Ton/Timecode zur Synchronisation nutzen; sonst nur grobe Vorschläge und manueller Offset anhand Referenzereignis.
- [ ] Überlappungen und nicht abgedeckte Zeitbereiche visualisieren. Zeitgleiche Quellen als separate Spuren, nicht nacheinander aneinanderhängen.
- **Abnahme:** Kamera + DJI + Screen Recording als Session, sichere/unsichere Zuordnungen getrennt, manuelle Synchronisation persistent.

### v0.0.6 – Projektzusammenstellung und Operationshistorie

- [ ] Projektname, Format, Bildrate und Quellenauswahl; Archiv und Projekt klar trennen. Vorschläge nach Datum/Ordner/Session/Suche, einzeln oder gesammelt auswählen, abwählen, Reihenfolge ändern, manuelle In-/Out-Bereiche.
- [ ] Originale und konvertierte Varianten anbieten, bevorzugte Qualität wählen; kleinere Konvertierung nicht automatisch als kompatiblen Proxy behandeln. Bestätigte DJI-Spuren übernehmen; Kameraton getrennt erhalten (optional stumm), Screen Recording als separate Bildquelle.
- [ ] Einfache Session-/Timeline-Vorschau mit zeitlich korrekter Ausrichtung und Warnungen bei fehlenden Medien.
- [ ] Operationen typisieren: Synchronisieren, Zuordnen, Split, Trim, Entfernen, Verschieben, Geschwindigkeit ändern, Tonspur ändern. Pro Operation Reihenfolge, Zeitstempel, Quellmedien-ID, Quellzeitbereich, Timelineposition vor/nach Änderung, Parameter, Begründung, Analyse-/Algorithmusversion, Messwerte, Status, Abhängigkeiten speichern.
- [ ] Zustände deterministisch rekonstruieren, Checkpoints bei Bedarf; Retiming/Ripple-Edits berücksichtigen. Akzeptieren/Ablehnen und Korrekturen als neue Entscheidungen speichern; abhängige Folgeoperationen neu berechnen oder Konflikte markieren.
- **Abnahme:** Projekt aus mehreren Sessions speichern, wieder öffnen, Quellen wechseln; mindestens fünf Operationen vorwärts/rückwärts rekonstruieren; gleiches Ergebnis nach Neustart, keine zusätzlichen Videokopien.

### v0.0.7 – FCPXML-Export und Final-Cut-Import

- [ ] Kleine gültige XML mit lokaler Quelle erzeugen, manuell importieren. Kompatible FCPXML-Version aus lokalen Referenzexporten bestimmen und DTD validieren.
- [ ] Event, Projekt, Sequenz und Referenzen; file-URLs korrekt kodieren, stabile UUIDs, exakte Zeitwerte/Quellenstart/Bildrate/Audio-Rollen. DJI als Sync-Clip oder verbundenes Audio nach echtem Importtest; Bildschirm als verbundenes Video, Multicam später.
- [ ] Benutzer wählt Session-Reihenfolge. Neues Projekt statt Überschreiben; Originale referenzieren statt rendern. Fehlende Medien melden, Offline-Export nur bewusst erlauben. XML speichern, optional später dokumentierte Übergabe an Final Cut; Speicher-/Importverhalten real testen.
- [ ] Bestimmten Projektzustand als neues FCPXML-Projekt mit Versionskennung exportieren; Marker mit stabiler Operationsreferenz. Entfernte Quellbereiche bleiben im Tool nachvollziehbar. Geschwindigkeitsänderungen über kompatible FCPXML-Zeitabbildung testen, Audio/Video-Sync prüfen.
- [ ] Roundtrip: aus Final Cut XML exportieren und relevante Zeiten, Medien, Rollen, Sync vergleichen.
- **Abnahme:** Zwei Zustände als separate Projekte in installierter Final-Cut-Version importiert und abspielbar, Video/DJI/Screen Recording korrekt synchron, keine unbemerkt fehlenden Medien. Syntaktische XML-Validierung allein genügt nicht.

### v0.0.8 – Proxy-Workflow, Brückentest und Release

- [ ] Proxy-Bedarf je Projekt: keine / Final Cut erzeugt nach Import Proxys. In Final Cut Transcode Media/Proxy-Medien, Speicherort/Qualität, Wechsel zwischen Original und Proxy und Ausgabe aus Originalmaterial testen. DJI-WAV normalerweise unverändert. Keine pauschale Transkodierung des Archivs.
- [ ] Reduzierte Dekodierauflösung für spätere Analyse vorbereiten, ohne dauerhafte Proxys zu verlangen.
- [ ] Separater kleiner Machbarkeitstest einer nativen macOS Workflow Extension: aktives Projekt identifizieren, Playhead lesen/setzen, mit localhost kommunizieren. Nicht als Voraussetzung für MVP erzwingen. Navigation ist keine Live-Bearbeitung der Timeline; Teststatus dokumentieren.
- [ ] Gesamttest von Scan bis echtem Final-Cut-Projekt; Fehlerbehebung, Anleitung, DB-Sicherung, reproduzierbare Installation, CPU/Speicher messen.
- [ ] v0.1.0 erst freigeben, wenn MVP-Abnahmen erfüllt sind; Einschränkungen im Changelog vermerken.

## 4. Nach dem MVP

### v0.2 – Technische Medienanalyse und Editing DNA – Cut Replay

#### 4.1 Technische Analyse ohne generative KI

- [ ] Motion Analyzer an einzelnen Clips: globale Kamerabewegung, Rotation und abrupte Richtungsänderungen über Optical Flow/Feature Tracking und robusten Transformationsfit; FFmpeg vidstabdetect optional evaluieren. Gewollte Schwenks von Verwacklung unterscheiden; unsichere Fälle markieren. Ausreichende zeitliche Abtastrate trotz räumlich reduzierter Dekodierung.
- [ ] Lokale Motivbewegung nach Kamerakompensation, Stillstand, geringe Aktivität, lange Pausen mit einstellbaren Schwellwerten; ruhige Aufnahmen nicht automatisch schlecht bewerten.
- [ ] Schärfe (Laplace-Varianz), Helligkeit, Schwarzbilder, Szenenwechsel, Audiopegel/Sprechpausen. Messwerte und kreative Bewertungen trennen.
- [ ] Analysewerte versioniert speichern, auf Timeline visualisieren, Schwellwerte ohne erneute Dekodierung ändern; Nutzer überschreibt Vorschläge. FCPXML-Export von Favoriten/Ablehnungen, Keywords, Markern und ausgewählten Bereichen testen; Rohschnitt-Timeline erzeugen.

#### 4.2 Cut Replay – beobachtbarer, reproduzierbarer Schnittprozess

- [ ] Automatische Schnittvorschläge als Operationsliste erzeugen (Trim, Split, Entfernen, Geschwindigkeitsänderung, Verschieben usw.). Messwerte/Begründung je Operation speichern. Keine generative KI als Voraussetzung.
- [ ] Minimalistische mehrspurige Timeline mit Clip-Blöcken, Audio, Markern, Playhead und aktuellem Arbeitsschritt entwickeln.
- [ ] Automatisches Abspielen der gespeicherten Operationen: Play/Pause, Einzelschritt vor/zurück, Anfang/Ende, Scrubber, 0,25× bis 4× Ablaufgeschwindigkeit. Ablaufgeschwindigkeit ist unabhängig von der Clip-Wiedergabegeschwindigkeit. Ohne erneute Medienanalyse abspielen.
- [ ] Modi: vollautomatisch, begleitet beobachten, nach jedem Schritt auf Bestätigung warten, bereits aufgezeichneten Ablauf erneut ansehen.
- [ ] Vorher/Nachher-Vorschau je Operation, betroffenen Quellbereich abspielen, Begründung und Längenänderung anzeigen. Lange Analyse-/Renderaufgaben mit Fortschritt, Pause an sicheren Grenzen und Abbruch.
- [ ] Änderungen akzeptieren, ablehnen oder anpassen; Folgeoperationen konsistent neu berechnen oder Konflikte anzeigen. Geprüfte Version über FCPXML exportieren.
- **Abnahme:** Testclip analysieren, kürzen, teilen, beschleunigen; Ablauf ohne erneute Analyse pausieren, rückwärts navigieren, bei mehreren Geschwindigkeiten abspielen; Ergebnis mit gespeichertem Projektzustand vergleichen. Technische Treffer an echten Clips und falsch markierte Bereiche erfassen.

#### 4.3 Fehlerarchiv und Feedback (bereits ab v0.2)

- [ ] „Problem markieren“ während Replay: Operation, Quellzeitbereich, Timelineposition, Grenzwerte, Algorithmusversion und Begründung automatisch speichern.
- [ ] Optionale Vorher-/Nachher-Frames bzw. kurze Ausschnitte lokal sichern, Kommentar und gewünschtes Verhalten erfassen (z. B. gewollter Schwenk); auf vorhandene Medien verweisen, keine ungefragten Kopien.
- [ ] Fälle nach Kategorie, Algorithmusversion und Projekt filtern; kompaktes Markdown/JSON-Paket mit optionalen Frames exportieren, damit Alex Fälle gezielt im Chat/Work zur Verbesserung bereitstellen kann.
- [ ] Bestätigte Fälle als Regressionstests verwenden; Änderungen an Schwellwerten/Algorithmen gegen alte Fälle prüfen. Keine automatische Modellanpassung oder Datenübertragung voraussetzen.
- **Abnahme:** Absichtlich falschen Schnitt markieren, dokumentieren, korrigieren und später reproduzierbar testen.

#### 4.4 Synchronisierter Review in Final Cut (nach erfolgreichem Brückentest)

- [ ] Kleine Swift-basierte Workflow Extension als Brücke zum lokalen Tool ausbauen. Playhead bidirektional synchronisieren; Zielprojekt/Projektversion prüfen. Beim nächsten Replay-Schritt passende Stelle im geöffneten, dazugehörigen Projekt anzeigen; bei unpassender Version warnen.
- [ ] Entfernte Bereiche über Original-/Vorher-Vorschau im Tool anzeigen. Finale oder ausgewählte Zwischenversion via FCPXML übergeben; nicht bei jedem Schritt ungefragt neue Projekte erzeugen.
- [ ] Live-Steuerung über macOS-Bedienungshilfen nur separat und optional prüfen, falls gewünscht; nicht als Voraussetzung und nie an Originalprojekten.
- **Grenze:** Der tatsächliche animierte Zustandswechsel findet zuerst in Editing DNA statt; Final Cut zeigt die passende Position und importierte Zustände. Keine Zusage, dass die geöffnete Final-Cut-Timeline live alle Schnitte/Retimings nachvollzieht. Native Brücke muss praktisch getestet werden.

### v0.3 – Robuste Medienidentität und optionale eigene Proxys

- [ ] Audio-/visuelle Fingerabdrücke für Original, konvertierte Versionen und Duplikate auf anderen Platten ausbauen. Zeitliche Abdeckung, Crop, Speed, gekürzte Versionen unterscheiden; Analyse nicht blind übertragen. Keine sichere Inhaltszuordnung ohne Referenz.
- [ ] Eigene Proxy-Erzeugung via FFmpeg erst nach Nutzenprüfung: ProRes Proxy/H.264, wählbare Auflösung, Cache, Speicherlimit, Abbruch, Integritätsprüfung, keine Überschreibung.
- [ ] FCPXML `media-rep` für Original und Proxy mit stabiler Asset-ID. Zeitbasis, Bildrate, Dauer, Orientierung, Audio prüfen; echte Import-/Relink-Tests. Fehlende Originale später wiederverknüpfen, sofern kompatibel.
- [ ] Proxy-Löschung nur mit ausdrücklicher Bestätigung, ausschließlich selbst erzeugte Cache-Dateien; niemals Originale/als Original genutzte Konvertierungen.
- **Abnahme:** Original und kompatibler Proxy funktionieren mit Wechsel und Wiederverknüpfung; beschädigte/inkompatible Proxys erkannt.

### v0.4 – Editing DNA: aus alten Filmen lernen

- [ ] Alte XML-Projekte und Backups desselben Films katalogisieren und vergleichen. Mit Rohmedien tatsächliche Szenenauswahl bewerten, ohne Quellen nur Schnittstruktur.
- [ ] Schnittlängen, Übergänge, Geschwindigkeit, Audio-Rollen, Überlappungen, wiederkehrende Strukturmerkmale; Stilprofile je Filmtyp und Zeitraum. Genutzte/nicht genutzte Bereiche mit technischer Analyse abgleichen; keine kreativen Absichten aus Korrelationen ableiten.
- [ ] Korrekturen aus Cut Replay und revidierten Final-Cut-XMLs als Feedback/Referenzen speichern. Fehlerarchiv ausbauen, Regressionstests nutzen; kein Modelltraining voraussetzen.
- **Abnahme:** Einige vollständig verknüpfte Referenzprojekte sinnvoll vergleichen; Datenlücken sichtbar, Feedback reproduzierbar.

### v0.5 – Eigene einfache Schnittoberfläche

- [ ] Native oder Browser-UI nach Wiedergabetests entscheiden. Mehrspurige synchrone Vorschau, Playhead, Zoom, Trimmen, Split, Verschieben, Undo/Redo, Audioauswahl, Projektpersistenz; nichtdestruktive Timeline mit exakter Zeitbasis.
- [ ] Technische Vorschläge/Replay integrieren; Kamera/Bildschirm als Quellen wechseln. Optional Multicam, Driftkorrektur, Tastenkürzel, Proxy-Wiedergabe und einfache Videoausgabe aus Originalmedien via FFmpeg.
- [ ] FCPXML weiter unterstützen. Umfang von Effekten, Titeln, Farbkorrektur und professionellem Rendering separat entscheiden.

### v0.6+ – Optionale KI und erweiterte Integration

- [ ] Nur bei konkretem Mehrwert lokale Spracherkennung, semantische Suche und Bild-/Inhaltsklassifikation prüfen, Kosten und Hardwarebedarf messen.
- [ ] Optional KI-Chat für kreative Rohschnittvorschläge mit Stilreferenzen und manueller Freigabe; Datenübertragung nur nach ausdrücklicher Zustimmung, kein eigenes Modelltraining voraussetzen.
- [ ] MCP/weitere native Integration erst bei stabilen Kernfunktionen und FCPXML-Roundtrip. Bis v1.0 anhand realer Arbeitsabläufe weiterentwickeln.

## 5. Offene Entscheidungen/Risiken

- [ ] DJI-Modell, Richtung/Konstanz des 6-h-Versatzes anhand echter Dateien prüfen; Screen-Recording-Ton/Timecode klären. Ohne gemeinsame Referenz keine garantierte Synchronisierung.
- [ ] XML-Version und Arten alter Backups klären; ggf. manueller XML-Export. Konvertierungen auf Datum, Audio, Zeitbasis, Bildrate prüfen.
- [ ] Cache-/Projektspeicher und Schreibrechte bestimmen; NTFS nur lesend. Index/Audiomatching-Geschwindigkeit am Intel-Mac messen, Ressourcenlimits festlegen.
- [ ] Fehlende Originale, mehrere Kopien, gleichnamige Dateien bestätigen; endgültigen Namen, UI, Repository und Lizenz gemeinsam festlegen.
- [ ] Final-Cut-Playhead-Brücke und FCPXML-Import am echten Mac prüfen; keine Live-Timeline-Manipulation als zugesicherte Funktion.

## 6. Technische Referenzen (vor Umsetzung aktuelle Dokumentation prüfen)

- Apple FCPXML: https://developer.apple.com/documentation/professional-video-applications/fcpxml-reference
- Creating FCPXML Documents: https://developer.apple.com/documentation/professional-video-applications/creating-fcpxml-documents
- Content and Metadata Exchanges: https://developer.apple.com/documentation/professional-video-applications/content-and-metadata-exchanges-with-final-cut-pro
- sync-clip: https://developer.apple.com/documentation/professional-video-applications/sync-clip
- media-rep: https://developer.apple.com/documentation/professional-video-applications/media-rep
- asset: https://developer.apple.com/documentation/professional-video-applications/asset
- Final Cut Pro Benutzerhandbuch (Proxy/Optimized Media): https://support.apple.com/guide/final-cut-pro/welcome/mac
- FFmpeg: https://ffmpeg.org/documentation.html
- OpenCV: https://docs.opencv.org/
- SciPy: https://docs.scipy.org/doc/scipy/
- Audalign (Kandidat): https://github.com/benfmiller/audalign

## 7. Startprompt für Work

> Verwende die beigefügte Editing-DNA-Projekt-TODO v1.2 als einzige verbindliche Aufgabenliste. Prüfe, ob bereits ein Repository oder Code existiert. Beginne ausschließlich mit v0.0.1 (lokaler Start und Testmaterial) bzw. dem ersten noch offenen Arbeitspaket, falls bereits Fortschritt vorhanden ist. Entwickle eine kleine, lokal auf macOS startbare Anwendung mit reproduzierbarer Installation und Medienmetadaten-Anzeige. Berücksichtige die spätere modulare Architektur, einschließlich Cut Replay, aber implementiere die späteren Module noch nicht. Verwende keine KI-API im Betrieb. Lasse Originalmedien unverändert und verwende für automatisierte Tests nur geeignete lokale oder synthetische Testdateien. Übernimm diesen Plan als TODO.md, pflege README.md und CHANGELOG.md und sichere Änderungen nachvollziehbar. Lege kein neues entferntes Repository ohne Freigabe an. Wenn du nicht auf meinen Mac oder Final Cut zugreifen kannst, erstelle die nötigen lokalen Testschritte und kennzeichne sie als offen. Beende den Durchlauf mit dem Ergebnis, Teststatus, Anleitung für mich und nächstem Arbeitspaket samt empfohlener Denkstärke. Keine tägliche Automatisierung und keine späteren Module vorziehen.
