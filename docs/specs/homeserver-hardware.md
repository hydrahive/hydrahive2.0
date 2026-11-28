# Für den Homeserver gedacht – Hinweis und Hardware-Empfehlungen

> **Status:** FREIGEGEBEN (Till, 28.11.2026: „Zuschnitt passt“, „ja Hinweise bitte rein“, „Hardware kann als Referenz
> stehen, keine internen Informationen bitte“).
> **Anlass:** Till, 28.11.2026: „mehr hervorheben, dass es für einen Homeserver gedacht ist und nur zum Testen auf
> lokalen Maschinen laufen sollte … Hardware-Vorschläge … als Referenz .2 für Homeserver mit allen Möglichkeiten.
> Das volle Potenzial entfaltet sich nur, wenn eigene Hardware im Netzwerk vorhanden ist.“

## 1. Absicht

HydraHive ist eine **Steuerzentrale, die dauerhaft im Heimnetz läuft**: Agenten arbeiten weiter, wenn der Browser zu ist,
Nachtaufträge, Butler-Regeln, Messenger, Sprachassistent und Telefon brauchen einen Rechner, der rund um die Uhr an ist.
Auf Laptop, Mac oder unter WSL läuft HydraHive zum **Ausprobieren**, verliert aber genau diese Stärken (Rechner schläft,
Netz wechselt, keine festen Adressen für Geräte im Haus).

Das soll Nutzer **vor** der Installation erfahren, nicht erst, wenn etwas nicht geht.

## 2. Messwerte unserer Instanzen (28.11.2026, nur lesend erhoben)

Alle Instanzen laufen auf Ubuntu 26.04.1. Werte per `/proc`, `lsblk`, `lspci`, `nvidia-smi`, `systemctl show -p MemoryCurrent`.

| Instanz | Rolle | CPU | RAM | Speicher | GPU | HydraHive-Dienst belegt |
|---|---|---|---|---|---|---|
| **.2** `hydrahive-master` | Haupt-Homeserver, alle Funktionen | Ryzen 9 9900X, 24 Threads | 60 GiB | 3× NVMe (1,9 + 2× 1,8 TB) | RTX 5060 Ti 16 GB + Radeon iGPU | 5,2 GB; Host gesamt 9 GiB belegt, 50 GiB frei; 7 Container laufen |
| **.4** `HydrahiveHome` | Entwicklung | Ryzen 5 4500, 12 Threads | 32 GiB | 2× SSD 512 GB (RAID 1) + 18 TB HDD | Quadro P2200 5 GB (Spracherkennung) | 4,1 GB; 4 Container laufen |
| **VPS** | Föderations-Hub, öffentlich | EPYC (virtuell), 4 vCPU | 16 GB | 200 GB | – | 5,2 GB; 10 GB frei |
| **Workstation** `tills-master-wks` | Rechenknoten, lokale Modelle | Ryzen 9 5900XT, 32 Threads | 78 GiB | NVMe 2 TB + 1 TB | RTX 5060 Ti 16 GB | (HydraHive läuft mit) |
| **hydratest** (Container auf .4) | Testinstanz | 12 Threads (geteilt) | Grenze 16 GiB | geteilt | – | 0,45 GB, ganzer Container 2,6 GB |

Beobachtung: Der Dienst allein braucht im Alltag **0,5–5 GB RAM**, je nach Datenmenge (.2/.4 haben eine 8,5-GB-Sitzungsdatenbank,
hydratest 361 MB Daten). Den Großteil eines Homeservers brauchen nicht HydraHive selbst, sondern **lokale Modelle,
Container, VMs und Medien**.

Nicht gemessen: `hydratest2` auf .2 (2 Kerne, 2 GB) – dort läuft HydraHive derzeit nicht, taugt daher nicht als Beleg für
eine Untergrenze. Mac: einziger Testrechner ist ein Intel-iMac (i5-10600, 16 GB) – Memory `network.mac-testrechner`.

## 3. Feste Grenzen aus dem Code

- **Bilder und Videos lokal** (ComfyUI): NVIDIA-GPU mit mindestens 12 GB Grafikspeicher und 40 GB freiem Platz, sonst
  installiert der Installer das nicht (`installer/modules/72-local-media.sh:19-32`).
- **Spracherkennung lokal** (Whisper im Container): läuft auf der CPU, mit NVIDIA-GPU schneller (.4: P2200, 5 GB reichen).
- **VMs**: QEMU/KVM, also Linux und Virtualisierung (KVM) im BIOS eingeschaltet (`installer/modules/65-vms.sh`).
- **Container**: incus, nur Linux (`installer/modules/70-containers.sh`).
- **Cloud-Modelle** (Claude, ChatGPT, MiniMax …): keine besondere Hardware nötig – gerechnet wird beim Anbieter.

## 4. Ausbaustufen (Vorschlag)

Ableitung aus den Messwerten oben; „empfohlen“ heißt: so laufen unsere Instanzen. Untergrenzen unter Stufe 1 sind
**nicht getestet** und werden nicht genannt.

| Stufe | Für wen | Hardware (Richtwert) | Was geht |
|---|---|---|---|
| **0 – Ausprobieren** | Neugierige | eigener Laptop/Mac/WSL | Chat, Agenten, Projekte mit Cloud-Modellen. Kein Dauerbetrieb, keine Nachtaufträge, Messenger/Telefon/Sprachassistent nur solange der Rechner an ist. **Nur zum Testen.** |
| **1 – Homeserver klein** | Haushalt, nur Cloud-Modelle | 4 Kerne, 16 GB RAM, 200 GB SSD, immer an (Beleg: VPS) | Alles außer lokalen Modellen: Agenten rund um die Uhr, Butler, Messenger, Module, Föderation. |
| **2 – Homeserver Standard** | Haushalt mit Hausautomation, Sprache, Containern | 6–8 Kerne, 32 GB RAM, SSD + große Datenplatte, kleine NVIDIA-GPU optional (Beleg: .4) | Dazu Spracherkennung lokal, Container, Archiv/NAS, Medien. |
| **3 – Homeserver voll** | Alles lokal, auch KI-Bilder/Video und lokale Modelle | 12+ Kerne, 64 GB RAM, NVMe, NVIDIA ab 16 GB (Beleg: .2) | Dazu Bild/Video lokal (ab 12 GB VRAM), lokale Sprachmodelle über Ollama, VMs. |
| **+ Rechenknoten** | Wer mehr GPU-Leistung will | zweiter Rechner mit GPU im Netz (Beleg: Workstation) | Rechenjobs werden an den Knoten verteilt (Compute-Nodes). |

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
3. Darf .2 in öffentlichen Texten als „unser Referenz-Homeserver“ mit Hardware-Eckdaten (ohne Namen/Adresse) genannt werden?

## 8. Abnahme

| # | Prüfung |
|---|---|
| HW1 | README de/en: Homeserver-Kasten unter „Was HydraHive ist“, Link auf die Hardware-Seite |
| HW2 | Hilfe `hardware.md` mit Ausbaustufen und Code-Grenzen, jede Grenze mit Fundstelle belegt; in `pages.py` eingetragen; Wiki-Bau grün, Seite im Wiki und PDF |
| HW3 | Wiki-Startseite und „Was ist HydraHive?“ verlinken die Seite |
| HW4 | Installer-Hinweis auf Laptop (Akku), WSL und Mac, mit Test, kein Abbruch, keine Frage |
| HW5 | Keine internen Namen/Adressen in öffentlichen Texten (Datenschutz-Prüfung des Wiki-Baus grün) |
