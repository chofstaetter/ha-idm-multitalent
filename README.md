# iDM Multitalent 002 — Home Assistant Integration

Lokale Home-Assistant-Integration für ältere **iDM-Wärmepumpen** (z. B. iDM TERRA) mit **Multitalent 002**-Steuerung über **RS-422** und eine beliebige **RS-422-zu-Ethernet-Bridge** (Raw-TCP).

> **English summary:** Local-polling Home Assistant custom integration (HACS-ready, zero external Python dependencies) for older **iDM** heat pumps with the **Multitalent 002** controller via its 4-pin RS-422 jack on the **back of the display unit** (`19200 8E1`, Raw TCP bridge). Supports live sensors, binary status/fault flags, climate control, writable setpoints (opt-in, read-only by default), and 7 bundled firmware register maps.

---

## Haftungsausschluss / Wichtiger Hinweis

Diese Integration ist privat entstanden und wird im Rahmen von **Best-Effort / „as-is“** unter der MIT-Lizenz geteilt.
- **Nutzung auf eigene Gefahr:** Schreibbefehle an die Wärmepumpe sind standardmäßig **deaktiviert** (`allow_write: false`) und müssen bewusst in den Optionen aktiviert werden.
- Alle schreibbaren Register werden vor dem Senden gegen definierte `min`/`max`-Grenzen geprüft.

---

## Funktionsumfang

- **100 % lokal, keine Cloud, keine externen Python-Abhängigkeiten** (`requirements: []`, reine `asyncio`-Standardbibliothek)
- **Einrichtung über die UI (Config Flow, Optionen & Neu konfigurieren)** – Deutsch & Englisch; IP/Port jederzeit über `⋮ → Neu konfigurieren` ohne Verlust von Entitäten oder Historie änderbar
- **Schnelles Multi-Block-Polling:**
  - Sensor-Sweep (`07, 0B, 0C, 0D`) in ca. 2–3 Sekunden (Standardintervall: 20 s)
  - Einstellungs-Sweep (`03, 04, 05, 06, 08, 09, 0A`) alle 3 Zyklen (~60 s) sowie sofort nach jedem Schreibbefehl
- **Sicheres Schreiben (`0161`):** Validierte Grenzwerte + doppeltes Senden im 1,0-s-Abstand (erforderlich, damit Multitalent 002 Werte übernimmt) + sofortiges Rücklesen
- **7 mitgelieferte Firmware-Datenblöcke** (aus `zloe/ioBroker.idm-multitalent_002`):
  - **`S_H726100`** *(live verifiziert inkl. Schreiben & Kennlinie `fn=5`)*
  - `EVR752101`, `idm701100`, `idm711100`, `idm712100`, `idm722100`, `idm750100` *(enthalten, Rückmeldungen willkommen)*

---

## Verkabelung & Hardware (RS-422)

![iDM Multitalent 002 RS-422 Verkabelung & Pinbelegung](docs/wiring_rs422.svg)

### 1. Der richtige Anschluss an der Wärmepumpe

> **Wichtigste Stolperfalle:** Das serielle Protokoll (`0160` / `0171` / `0172` / `0161`) spricht **ausschließlich über die 4-polige Modularbuchse auf der Rückseite des Bedienteils (`Multitalent 002`)** — **nicht** über die mit `RS422` beschriftete Buchse auf der Hauptplatine (`Interfaceboard 02`)!

Stecker: **RJ10 (4P4C)** (alternativ die mittleren 4 Pins 2–5 eines 6-poligen RJ11/RJ12).

### 2. Pinbelegung (Blick von vorn auf die vergoldeten Kontakte, Rastnase OBEN, links → rechts)

| RJ10-Pin | Signal (Bedienteil) | Typische Telefonkabel-Farbe* | RS-422-Konverter (generisch) | Beispiel W&T Com-Server++ (58665, Sub-D 9) |
| :---: | :---: | :---: | :---: | :---: |
| **1** | `Tx−` | Gelb | `TxD A (−)` / `T−` | **Pin 1** |
| **2** | `Tx+` | Grün | `TxD B (+)` / `T+` | **Pin 6** |
| **3** | `Rx−` | Rot | `RxD A (−)` / `R−` | **Pin 2** |
| **4** | `Rx+` | Schwarz | `RxD B (+)` / `R+` | **Pin 7** |
| — | `GND / Schirm` | Gehäusemasse / PE-Schiene WP | `GND` / `SG` | **Pin 5** |

*\*Kabelfarben sind bei Telefonkabeln nicht genormt – immer mechanisch am Stecker zählen (Kontakte zu dir, Rastnase oben, 1 bis 4 von links nach rechts).*

### 3. Serielle Einstellungen am RS-422-Ethernet-Konverter

Funktioniert mit jedem Konverter, der **RS-422 (4-Draht Vollduplex)** als **Raw-TCP-Server** bereitstellt (z. B. Wiesemann & Theis Com-Server++, Elfin EW11/EW11A, USR-TCP232, Waveshare RS232/485/422 TO ETH, oder USB-RS422-Adapter + `ser2net`):

| Parameter | Wert |
|---|---|
| **Schnittstelle** | RS-422 (4-Draht Vollduplex) |
| **Baudrate** | `19200` |
| **Datenbits** | `8` |
| **Parität** | `Even (E)` |
| **Stoppbits** | `1` (`19200 8E1`) |
| **Flusskontrolle (Flow Control)** | `None` |
| **TCP-Modus** | Raw-TCP-Server (z. B. Port `8000`, ohne Paket-Header / Telnet-Optionen) |

### 4. Praxis-Beispiel: Wiesemann & Theis Com-Server++ (Art.-Nr. 58665)

- **Interne DIL-Schalter (RS-422 4-Draht-Master):**
  - `SW1–SW4 = OFF`, **`SW5 = ON`**, **`SW6 + SW7 = ON`** *(120 Ω Terminierung + Fail-Safe)*, `SW8 = OFF`
- **Konfiguration (bei `.xpl`-Firmware per Telnet auf Port `1111`):**
  - Port 0 auf `19200, E, 8, 1, N`, `Local Port: 8000`, `Activ. Packet Options: 0` → `SAVE Setup`

### 5. Typische Fehlerbilder beim Aufbau

- **Keine Antwort auf Init (`0160`):**
  1. Prüfen, ob wirklich die Buchse **auf der Rückseite des Bedienteils** angeschlossen ist.
  2. Prüfen, ob Parität auf **Even (`8E1`)** steht (nicht `8N1`).
  3. Manche Konverter definieren `TX`/`RX` aus Sicht der Gegenstelle → einfach die beiden Aderpaare tauschen (**Paar `1/2` ↔ Paar `3/4`**, Polarität `+`/`−` pro Paar beibehalten).
- **Sporadische Checksummen-Fehler:** `GND`/Schirm an WP-Gehäusemasse anklemmen und bei Kabelverlängerung (z. B. Cat5/Cat6) jeweils `Tx−/Tx+` sowie `Rx−/Rx+` auf ein verdrilltes Aderpaar legen.
- **Nur eine TCP-Verbindung gleichzeitig:** Viele Raw-TCP-Brücken akzeptieren nur 1 Client gleichzeitig. Für manuelle Tests die HA-Integration kurz deaktivieren.

---

## Installation in Home Assistant

### Option A: Über HACS (empfohlen)

1. In Home Assistant **HACS** öffnen → oben rechts Menü (`⋮`) → **Benutzerdefinierte Repositories**
2. Repository-URL eintragen: `https://github.com/chofstaetter/ha-idm-multitalent` · Kategorie: **Integration** → **Hinzufügen**
3. **„iDM Multitalent 002“** herunterladen
4. Home Assistant **neu starten**

### Option B: Manuell

1. Den Ordner `custom_components/idm_multitalent` nach `<config>/custom_components/idm_multitalent` kopieren.
2. Home Assistant **neu starten**.

### Einrichtung

1. **Einstellungen → Geräte & Dienste → Integration hinzufügen → „iDM Multitalent 002“**
2. Parameter eintragen:
   - **IP-Adresse / Hostname:** IP deines RS-422-Ethernet-Konverters
   - **TCP-Port:** z. B. `8000`
   - **Abfrage-Intervall:** z. B. `20` Sekunden (`10–300`)
   - **HA-Raumtemperatur-Sensor (optional):** z. B. `sensor.wohnzimmer_temperatur` – wird im Thermostat (`climate`) als Ist-Temperatur angezeigt, falls das iDM-Bedienteil im Heizraum montiert ist (`Raumeinfluss = 0`)
   - **Schreibbefehle erlauben:** standardmäßig **aus** (nur lesend); erst aktivieren, wenn alle Sensorwerte plausibel ankommen

---

## Enthaltene Entitäten (44 Entitäten unter einem Gerät `iDM Wärmepumpe`)

| Plattform | Entitäten |
|---|---|
| **`climate`** | **Heizkreis A** (Betriebsarten `Automatik`, `Dauer-Nennbetrieb`, `Dauer-Sparbetrieb`, `Konstanttemperatur`, `Kühlen`, `Aus`; Zieltemperatur & optional externer Raumfühler) |
| **`sensor`** | Außentemperatur, Speichertemperatur, Zapftemperatur, WP-Vorlauf, WP-Rücklauf, Vorlauf HK A, Soll-Vorlauf HK A, Heißgastemperatur, Sole-Austrittstemperatur, Raumtemperatur Bedienteil (Diagnose), Ladepumpe (%), Pumpe HK A (%), Plattentauscherpumpe (%), Kennlinie HK A, Steuerungs-Uhrzeit |
| **`binary_sensor`** | Kompressor Stufe 1 & 2, Solepumpe, Zirkulationspumpe, Sommerbetrieb, EVU-Sperrzeit, Mischer A auf/zu, HG-Mischer auf/zu, Externer Kontakt, Störungen (Sammelmelder, Übertemperatur, Fühlerdefekt, Hochdruck, Niederdruck, Thermorelais, Sole zu kalt, Spreizung zu hoch, Verhältnis Std/Imp) |
| **`number`** *(schreibbar)* | Warmwasser Sollwert (`35–60 °C`), HK A Nenntemperatur Tag (`15–28 °C`), HK A Spartemperatur Nacht (`12–24 °C`), HK A Kennlinie (`1–20`), Sommer-Winter-Umschalttemperatur (`5–25 °C`) |
| **`select`** *(schreibbar)* | Heizkreis A Betriebsart, Warmwasser Betriebsart (`Nach Ladeprogramm` / `Dauernd ein (Boost)` / `Dauernd aus`) |
| **`switch`** *(schreibbar)* | Warmwasser Vorrangschaltung |

---

## Technische Details & Tests

- **Protokoll-Eigenheiten auf `S_H726100`:**
  - Framing: `STX (0x02)` + ASCII-Hex-Payload + `ETX (0x03)` + 3-stellige dezimale Checksumme `(sum(payload) % 256)` + `EOT (0x04)`.
  - Eine Multi-Block-Anforderung (`0171`) über `N` Blöcke wird mit `01F1` + `N × 00` quittiert (z. B. `01F100000000` für 4 Blöcke), Schreibbefehle (`0161`) mit `01E100` / `01E10000`.
- **Unit- & Async-Loopback-Tests:**
  ```bash
  python3 -m unittest discover -s tests -v
  ```

---

## Danksagung & Lizenz

- Vielen Dank an **[zloe/ioBroker.idm-multitalent_002](https://github.com/zloe/ioBroker.idm-multitalent_002)** (MIT-Lizenz) für die hervorragende Reverse-Engineering-Arbeit am Multitalent-002-Protokoll und die Datenblock-Definitionen (`datablocks/*.json`).
- Veröffentlicht unter der **MIT-Lizenz** (siehe [LICENSE](LICENSE)).
