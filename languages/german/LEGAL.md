# ASOP Overlay — Rechtliches & Compliance

Diese Seite sammelt jede rechtliche, lizenzrechtliche und datenschutzbezogene Offenlegung für ASOP Overlay an einem Ort. Sollte hier etwas im Widerspruch zu den neben der ausführbaren Datei mitgelieferten Dateien `LICENSE` oder `NOTICE` stehen, sind diese Dateien maßgeblich.

## Star Citizen / Cloud Imperium — Anerkennung

ASOP Overlay ist ein **inoffizielles Community-Werkzeug** für Star Citizen. Es wird nicht von Cloud Imperium Games (CIG) oder Roberts Space Industries (RSI) entwickelt, unterstützt, gesponsert oder ist in irgendeiner Weise mit ihnen verbunden. ASOP Overlay fällt unter CIGs „Made by the Community“-Richtlinien für von Fans erstellte Inhalte und Werkzeuge.

**Star Citizen®**, **Roberts Space Industries®** und **Cloud Imperium®** sind eingetragene Marken der Cloud Imperium Rights LLC und der Cloud Imperium Rights Ltd. Alle Star-Citizen-Spieldaten, einschließlich des Inhalts von `Data.p4k`, Schiffs- und Komponentenmodelle, Gegenstandsnamen, Missionstext und Hintergrundgeschichte, sind geistiges Eigentum der Cloud Imperium Rights LLC.

ASOP Overlay verbreitet keine Inhalte von CIG oder RSI weiter. Die App liest Dateien aus **deiner eigenen lizenzierten Star-Citizen-Installation** auf deinem lokalen Rechner und schreibt benutzerdefinierte Strings zurück in dieselbe Installation. Kein CIG-eigener Inhalt verlässt deinen Computer über ASOP Overlay.

## Smart-Citizen-Lizenz

ASOP Overlay ist Open-Source-Software, lizenziert unter der **Apache-Lizenz, Version 2.0**. Eine Kopie der Lizenz erhältst du unter [apache.org/licenses/LICENSE-2.0](https://www.apache.org/licenses/LICENSE-2.0). Der vollständige Lizenztext liegt der `LICENSE`-Datei neben der ausführbaren Datei bei, und der Quellcode ist im [GitHub-Repository](https://github.com/Harvey-Ryan/citizen-uplink-integration) verfügbar.

Sofern nicht durch geltendes Recht gefordert oder schriftlich vereinbart, wird die unter der Lizenz vertriebene Software **„WIE BESEHEN“ ohne jegliche ausdrückliche oder stillschweigende Gewährleistungen oder Bedingungen** bereitgestellt. Die genauen Berechtigungen und Einschränkungen findest du in der Lizenz.

## Gebündelte Drittanbieter-Software

ASOP Overlay liefert die folgende Drittanbieter-Software in seinem Installationsprogramm mit. Der vollständige Zuschreibungstext für jede findet sich in der Datei `NOTICE` neben der ausführbaren Datei.

- **unp4k / unforge** — Unter `assets/unp4k/` als `unp4k.exe` und `unforge.exe` enthalten. Ein schnellerer Build des ursprünglichen Projekts [dolkensp/unp4k](https://github.com/dolkensp/unp4k) mit paralleler Extraktion. Wird zum Entpacken von `Data.p4k` und zum Umwandeln von DataForge-Entitätsdateien in XML verwendet. Lizenziert unter der **MIT-Lizenz**.
- **PyQt6** — Oberflächen-Framework von Riverbank Computing. Verwendet unter der **GNU General Public License v3 (GPL-3.0)** für nicht-kommerzielle Verbreitung; eine kommerzielle Lizenzierung ist ebenfalls von Riverbank erhältlich. ASOP Overlay ist ein kostenloses, quelloffenes Community-Werkzeug und erfüllt die Bedingungen der GPL-3.0.
- **lxml** — XML-Parsing-Bibliothek von lxml.de. Verwendet unter der **BSD-3-Clause-Lizenz**.

Die Python-Standardbibliothek und andere von PyInstaller mitgelieferte Laufzeitabhängigkeiten unterliegen ihren eigenen Lizenzen; siehe die Python Software Foundation License unter [docs.python.org/3/license.html](https://docs.python.org/3/license.html).

## Datenschutz & Datenverarbeitung

ASOP Overlay ist eine **lokale Desktop-Anwendung**. Sie überträgt weder deine Änderungen, deine `user.ini`, deine `base.ini`, deine Anpassungen noch sonstige Inhalte von deinem Computer an einen Server, außer dem, was du für ASOP einschaltest.

### Was auf deinem Computer bleibt

Alles. Deine Lokalisierungsbearbeitungen, Sicherungen, Anwendungseinstellungen und der DataForge-Cache leben ausschließlich auf deiner lokalen Festplatte:

- **Einstellungen** — Windows-Registry unter `HKEY_CURRENT_USER\Software\ASOP\ASOP Overlay` bei der Standardinstallation, oder `config.json` neben der ausführbaren Datei beim portablen Build.
- **Benutzerbearbeitungen + Sicherungen** — standardmäßig `Dokumente\ASOP Overlay\{Kanal}\` (konfigurierbar im Konfiguration-Tab; der portable Build verwendet stattdessen `<exe-Verzeichnis>\data\`).
- **DataForge-XML-Cache** — `%LOCALAPPDATA%\ASOP Overlay\{Kanal}\cache\dataforge\`.
- **Absturzprotokolle + manuelle Protokollexporte** — `Dokumente\ASOP Overlay\logs\` (oder das portable Äquivalent), nur geschrieben, wenn die App abstürzt oder du im Protokoll-Tab auf *Exportieren* klickst.

### Was über das Netzwerk läuft

ASOP Overlay stellt ausgehende Netzwerkanfragen nur in diesen Fällen:

- **Update-Prüfung** — Eine kleine Anfrage an ASOPs Update-Feed (`asop.f919.org`), um die installierte Version mit der neuesten zu vergleichen. Sie liefert eine signierte Beschreibung der Version (Versionsnummer, Download-Link, Größe, Prüfsumme); von deinem Rechner wird nichts gesendet.
- **Sprach-Downloads** — Wenn du zu einer nicht-englischen Sprache wechselst, lädt ASOP Overlay die von der Community übersetzte `global.ini` dieser Sprache von der konfigurierten URL herunter (standardmäßig das GitHub-Repository [Dymerz/StarCitizen-Localization](https://github.com/Dymerz/StarCitizen-Localization) für einige Sprachen, andere Sprachen verwenden ihre eigene konfigurierte Quelle — siehe `languages/sources.json`). Der Download wird lokal zwischengespeichert; nichts von deinem Rechner wird gesendet.
- **Benutzerdefinierte Remote-Quellen** — Wenn du im Konfiguration-Tab eine Datenquelle konfiguriert hast, die auf eine `http(s)://`-URL verweist, ruft ASOP Overlay diese URL beim Aktualisieren von Quelldateien ab. Standardmäßig gilt dies nur für die GitHub-Raw-URL-Form der `global`-Quelle; die Standardkonfiguration liest seit v1.0 stattdessen `base.ini` aus deiner lokalen Data.p4k-Extraktion.
- **ASOP-Scan-Signaturen** — Nur wenn *ASOPs aktuelle Signaturliste verwenden* eingeschaltet ist (Overlay-Tab): Beim Start des Overlays, höchstens einmal pro Stunde, lädt ASOP Overlay die Liste der Mining-Signaturen und ihre Korrekturen von ASOP (`asop.f919.org`). Von deinem Rechner wird nichts gesendet.
- **ASOP-Konto** — Nur nachdem du dich im Bereich *ASOP Terminal* des Overlay-Tabs angemeldet hast; siehe *Die ASOP-Verbindung* unten.

### Das Smart-Citizen-Overlay

Das Overlay ist aus, bis du es startest. Während es läuft, bleibt alles, was es liest, auf deinem Computer:

- **Bildschirm** — es nimmt einen kleinen Bereich um die Anzeige des Bergbau-Scanners auf, um die Signalzahl zu lesen. Die Aufnahmen werden im Speicher gelesen und nicht gespeichert.
- **Game.log** — es liest das Log von Star Citizen, um Baupläne zu finden, die du erhältst.
- **Windows** — es fragt Windows, welches Fenster im Vordergrund ist und ob der Mauszeiger sichtbar ist, damit die Schublade deine Klicks beim Zielen zum Spiel durchlässt.
- **Tastenkürzel der Schublade** — nur wenn du eins festlegst. Während Star Citizen im Vordergrund ist, fragt es Windows, ob die Taste des Kürzels gedrückt ist, und die Tasten Strg, Alt, Umschalt und Win nur dann, wenn sie es ist. Es fragt nach keiner anderen Taste und empfängt nie, was du tippst.

Es liest nie den Speicher des Spiels, hängt sich nie ins Spiel ein und schleust nichts ein, und es sendet nie Eingaben an das Spiel.

### Die ASOP-Verbindung

ASOP (`asop.f919.org`) ist ein eigener Dienst für Star-Citizen-Organisationen. ASOP Overlay spricht nur mit ihm, nachdem du dich im Overlay-Tab angemeldet hast, und nur für die Schalter, die du dort einschaltest:

- **Anmeldung** — du bestätigst einen Code auf der ASOP-Website. Danach behält ASOP Overlay ein Anmelde-Token, für deinen Windows-Benutzer verschlüsselt (Windows DPAPI), im Ordner `asop` deines Datenordners. Es landet nie in deinen Einstellungen, einem Einstellungs-Export oder dem Protokoll. **Abmelden** löscht es hier und bei ASOP; du kannst das Gerät auch auf ASOPs Seite „Desktop-Apps“ abmelden.
- **Meine Blaupausen mit ASOP teilen** — sendet die Namen deiner besessenen Blaupausen und wann sich jede geändert hat an dein ASOP-Konto. Mitglieder deiner Server, die deine Events sehen können, sehen sie; du kannst sie bei ASOP für jeden Server ausblenden.
- **ASOP-Hinweise im Overlay anzeigen** — fragt ASOP, während das Overlay läuft, einmal pro Minute nach deinen Hinweisen und meldet, welche angezeigt wurden.
- **Fehlerberichte an ASOP senden** — wenn in ASOP Overlay ein Fehler auftritt oder es abstürzt, gehen die Fehlermeldung, die Stelle in der App, an der er passiert ist (der Python-Traceback, mit deinem Windows-Benutzernamen aus den Dateipfaden entfernt), und die Version der App an dein ASOP-Konto, damit er behoben werden kann. Nie deine Dateien, Einstellungen oder die Protokolldatei. ASOP behält sie 90 Tage; auf seiner Seite *Deine Daten* kannst du sie sehen und löschen.

Sonst geht nichts an ASOP: weder deine Änderungen noch Einstellungen, Spieldateien oder Protokolle.

### Was ASOP Overlay **nicht** tut

- Keine Telemetrie, Analyse oder Nutzungsberichte jeglicher Art.
- Keine personenbezogenen Daten werden erfasst, gespeichert oder übertragen.
- Keine Hintergrund-Daten-Uploads.
- Keine automatische Absturzmeldung an einen Remote-Server — Absturzprotokolle werden **nur lokal** unter `Dokumente\ASOP Overlay\logs\` geschrieben. Wenn du eines für einen Fehlerbericht teilen möchtest, kopierst und fügst du die Datei selbst ein.
- Keine Konten, keine Anmeldung, keine Remote-Identität.
- Die einzige Ausnahme davon ist die optionale ASOP-Verbindung: eine ASOP-Anmeldung, und nur was du dort einschaltest (siehe *Die ASOP-Verbindung*).

Wenn du ein Verhalten entdeckst, das dem oben Gesagten widerspricht, melde es bitte an ASOP.

## KI-Nutzungserklärung

Teile des Quellcodes von ASOP Overlay wurden mit Unterstützung von **Claude**, Anthropics KI-Programmierassistent, geschrieben. Generierter Code wird **von einem menschlichen Maintainer geprüft und freigegeben, bevor er zusammengeführt wird** — die KI committet nicht direkt und wird wie jeder andere Code-Beitrag behandelt: gelesen, getestet und nur nach seinen Verdiensten akzeptiert.

Im Einzelnen:

- KI-Unterstützung beschleunigt die Entwicklung von Generatoren, Klassifikatoren, Refactorings und Tests; mit KI-Hilfe erstellte Commits tragen einen `Co-Authored-By: Claude`-Vermerk in ihrer Commit-Nachricht, sodass die Historie überprüfbar ist.
- Alle Star-Citizen-Spieldaten-Parsing-Logik, Missionsklassifikation und String-Verarbeitungsregeln werden von den menschlichen Maintainern entworfen und gegen echte DataForge-Cache-Beispiele validiert.
- Einige der Oberflächen- und Dokumentationsübersetzungen von ASOP Overlay sind KI-generierte Platzhalter, bis menschliche Übersetzungen eintreffen. Sie werden pro Sprache und pro String in `languages/TRANSLATIONS.md` verfolgt und ersetzt, sobald menschliche Übersetzungen eintreffen. Vorhandene menschliche Übersetzungen werden niemals von der KI verändert.
- **Die Anwendung selbst enthält keine KI- oder Machine-Learning-Funktionen.** ASOP Overlay bündelt kein Modell, ruft zur Laufzeit keinen KI-Dienst auf und überträgt deine Bearbeitungen oder Star-Citizen-Spieldaten nicht an einen KI-Anbieter.

## Rechtliche Anliegen melden

Wenn du glaubst, dass ASOP Overlay ein Urheberrecht, eine Marke oder ein anderes Recht verletzt, das du hältst — oder wenn du eine Frage dazu hast, wie die App mit deinen Daten umgeht — wende dich an die ASOP-Maintainer.
