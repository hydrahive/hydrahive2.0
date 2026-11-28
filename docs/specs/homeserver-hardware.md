# Für den Homeserver gedacht – Hinweis und Hardware-Empfehlungen

> **Status:** FREIGEGEBEN (Till, 28.11.2026: „Zuschnitt passt“, „ja Hinweise bitte rein“, „Hardware kann als Referenz
> stehen, keine internen Informationen bitte“).
> **Anlass:** Till, 28.11.2026: „mehr hervorheben, dass es für einen Homeserver gedacht ist und nur zum Testen auf
> lokalen Maschinen laufen sollte … Hardware-Vorschläge … als Referenz unser Homeserver mit allen Möglichkeiten.
> Das volle Potenzial entfaltet sich nur, wenn eigene Hardware im Netzwerk vorhanden ist.“

## 1. Absicht

HydraHive ist eine **Steuerzentrale, die dauerhaft im Heimnetz läuft**: Agenten arbeiten weiter, wenn der Browser zu ist,
Nachtaufträge, Butler-Regeln, Messenger, Sprachassistent und Telefon brauchen einen Rechner, der rund um die Uhr an ist.
Auf Laptop, Mac oder unter WSL läuft HydraHive zum **Ausprobieren**, verliert aber genau diese Stärken (Rechner schläft,
Netz wechselt, keine festen Adressen für Geräte im Haus).

Das soll Nutzer **vor** der Installation erfahren, nicht erst, wenn etwas nicht geht.

## 2. Referenz-Instanzen (gemessen 28.11.2026, nur lesend)

Alle laufen mit Ubuntu 26.04. Angegeben ist nur die Hardware, keine internen Angaben (Entscheidung §7.3).

| Referenz | CPU | RAM | Speicher | GPU | Speicherbedarf HydraHive-Dienst |
|---|---|---|---|---|---|
| **A – Homeserver voll** | Ryzen 9 9900X, 12 Kerne / 24 Threads | 64 GB (60 GiB nutzbar) | 3× NVMe, zusammen ~5,5 TB | NVIDIA RTX 5060 Ti 16 GB | ~5 GB |
| **B – Homeserver Standard** | Ryzen 5 4500, 6 Kerne / 12 Threads | 32 GB (31 GiB nutzbar) | 2× SSD 512 GB (RAID 1) + 18 TB HDD | NVIDIA Quadro P2200 5 GB | ~4 GB |
| **C – Homeserver klein** | virtueller Server, 4 vCPU | 16 GB | 200 GB SSD | – | ~5 GB |
| **D – Rechenknoten** | Ryzen 9 5900XT, 16 Kerne / 32 Threads | 78 GiB nutzbar | 3 TB NVMe | NVIDIA RTX 5060 Ti 16 GB | – |

Beobachtung: Der Dienst allein braucht im Alltag **0,5–5 GB RAM**, je nach Datenmenge (eine frische Testinstanz kam mit
unter 0,5 GB aus). Den Großteil eines Homeservers brauchen nicht HydraHive selbst, sondern **lokale Modelle, Container,
VMs und Medien**.

Nicht als Beleg genutzt: eine Testinstanz mit 2 Kernen / 2 GB, auf der HydraHive gerade nicht lief, und ein Intel-iMac
(i5, 16 GB) als einziger Mac-Testrechner. Untergrenzen unterhalb von Referenz C sind deshalb nicht belegt.

## 3. Feste Grenzen aus dem Code

- **Bilder und Videos lokal** (ComfyUI): NVIDIA-GPU mit mindestens 12 GB Grafikspeicher und 40 GB freiem Platz, sonst
  installiert der Installer das nicht (`installer/modules/72-local-media.sh:19-32`).
- **Spracherkennung lokal** (Whisper im Container): läuft auf der CPU, mit NVIDIA-GPU schneller (Referenz B: 5 GB Grafikspeicher reichen).
- **VMs**: QEMU/KVM, also Linux und Virtualisierung (KVM) im BIOS eingeschaltet (`installer/modules/65-vms.sh`).
- **Container**: incus, nur Linux (`installer/modules/70-containers.sh`).
- **Cloud-Modelle** (Claude, ChatGPT, MiniMax …): keine besondere Hardware nötig – gerechnet wird beim Anbieter.

## 4. Ausbaustufen (Vorschlag)

Ableitung aus den Messwerten oben; „empfohlen“ heißt: so laufen unsere Instanzen. Untergrenzen unter Stufe 1 sind
**nicht getestet** und werden nicht genannt.

| Stufe | Für wen | Hardware (Richtwert) | Was geht |
|---|---|---|---|
| **0 – Ausprobieren** | Neugierige | eigener Laptop/Mac/WSL | Chat, Agenten, Projekte mit Cloud-Modellen. Kein Dauerbetrieb, keine Nachtaufträge, Messenger/Telefon/Sprachassistent nur solange der Rechner an ist. **Nur zum Testen.** |
| **1 – Homeserver klein** | Haushalt, nur Cloud-Modelle | 4 Kerne, 16 GB RAM, 200 GB SSD, immer an (Referenz C) | Alles außer lokalen Modellen: Agenten rund um die Uhr, Butler, Messenger, Module, Föderation. |
| **2 – Homeserver Standard** | Haushalt mit Hausautomation, Sprache, Containern | 6–8 Kerne, 32 GB RAM, SSD + große Datenplatte, kleine NVIDIA-GPU optional (Referenz B) | Dazu Spracherkennung lokal, Container, Archiv/NAS, Medien. |
| **3 – Homeserver voll** | Alles lokal, auch KI-Bilder/Video und lokale Modelle | 12+ Kerne, 64 GB RAM, NVMe, NVIDIA ab 16 GB (Referenz A) | Dazu Bild/Video lokal (ab 12 GB VRAM), lokale Sprachmodelle über Ollama, VMs. |
| **+ Rechenknoten** | Wer mehr GPU-Leistung will | zweiter Rechner mit GPU im Netz (Referenz D) | Rechenjobs werden an den Knoten verteilt (Compute-Nodes). |

**Leitsatz:** Das volle Potenzial entfaltet HydraHive erst mit eigener Hardware im Netzwerk – Homeserver, GPU,
Rechenknoten, Geräte im Haus.

## 5. Wo es steht

1. **README** (de/en), direkt unter „Was HydraHive ist“: Kasten „Gedacht für einen Homeserver“ (3 Sätze) + Link auf die
   Hardware-Seite.
2. **Neue Hilfe-Seite** `frontend/src/i18n/help/de/hardware.md` („Hardware und Ausbaustufen“) mit Tabelle aus §4 und den
   Grenzen aus §3 → erscheint automatisch im Wiki und im PDF (Seite in `scripts/wiki/pages.py` eintragen).
3. **Wiki-Startseite** (`scripts/wiki/texts/Home.md`) und **„Was ist HydraHive?“**: ein Satz + Link.
4. **Installer**: Läuft er auf einem Laptop (Akku vorhanden), unter WSL oder auf dem Mac, steht vor dem Start eine Zeile
   „HydraHive ist für einen dauerhaft laufenden Homeserver gedacht – hier zum Ausprobieren“. Kein Abbruch, keine Frage.

In Hilfe und README stehen die Ausbaustufen und je Stufe die **Hardware einer echten Referenz-Instanz** (CPU-Klasse,
RAM, Speicher, GPU). Interne Informationen – Rechnernamen, Adressen, Rollen, Containerlisten, Auslastung – stehen
**nicht** in öffentlichen Texten (§7.3, Datenschutz-Prüfung des Wiki-Baus).

## 6. Nicht-Ziele

- Keine Kaufempfehlung für Händler oder einzelne Modelle außer der Größenordnung (z. B. „NVIDIA ab 16 GB“).
- Keine Prüfung der Hardware beim Start und keine Sperre – nur Hinweis.
- Keine Mindestwerte unterhalb dessen, was wir betrieben haben.

## 7. Entscheidungen (Till, 28.11.2026)

1. Stufen-Zuschnitt wie in §4.
2. Installer-Hinweis (§5.4) **ja**.
3. Die Hardware der Referenz-Instanzen darf öffentlich stehen (CPU-Klasse, RAM, Speicher, GPU) – **ohne interne
   Informationen**: keine Rechnernamen, Adressen, Rollen-Bezeichnungen, Containerlisten, Belegungen, Projektnamen.

## 7a. Ursprüngliche Fragen

1. Stufen-Zuschnitt so, oder anders schneiden (z. B. Stufe 1 und 2 zusammen)?
2. Installer-Hinweis (§5.4) gewünscht, oder reicht README/Hilfe?
3. Darf unser Haupt-Homeserver in öffentlichen Texten als Referenz mit Hardware-Eckdaten genannt werden?

## 8. Abnahme

| # | Prüfung |
|---|---|
| HW1 | README de/en: Homeserver-Kasten unter „Was HydraHive ist“, Link auf die Hardware-Seite |
| HW2 | Hilfe `hardware.md` mit Ausbaustufen und Code-Grenzen, jede Grenze mit Fundstelle belegt; in `pages.py` eingetragen; Wiki-Bau grün, Seite im Wiki und PDF |
| HW3 | Wiki-Startseite und „Was ist HydraHive?“ verlinken die Seite |
| HW4 | Installer-Hinweis auf Laptop (Akku), WSL und Mac, mit Test, kein Abbruch, keine Frage |
| HW5 | Keine internen Namen/Adressen in öffentlichen Texten (Datenschutz-Prüfung des Wiki-Baus grün) |
