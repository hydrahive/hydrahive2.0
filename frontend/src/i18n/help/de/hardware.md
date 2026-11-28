# Hardware und Ausbaustufen – welcher Rechner für welchen Einsatz

HydraHive ist eine Steuerzentrale, die **dauerhaft im Heimnetz läuft**: Agenten arbeiten weiter, wenn der Browser zu ist, und Nachtaufträge, Butler-Regeln, Messenger, Sprachassistent und Telefon brauchen einen Rechner, der rund um die Uhr an ist. Auf einem Laptop, einem Mac oder unter WSL kannst du HydraHive **ausprobieren**, verlierst aber genau diese Stärken. Diese Seite zeigt, welche Hardware zu welchem Einsatz passt. Als Maßstab dienen echte Instanzen, die so laufen.

Das volle Potenzial entfaltet HydraHive erst mit eigener Hardware im Netzwerk: Homeserver, GPU, Rechenknoten, Geräte im Haus.

## So findest du deine Stufe

1. Frage dich, ob der Rechner **immer an** ist. Wenn nicht, ist es Stufe 0.
2. Wenn du nur Cloud-Modelle (Claude, ChatGPT, MiniMax …) nutzt, reicht **Stufe 1**.
3. Wenn Hausautomation, Spracherkennung, Container oder Medien dazukommen, nimm **Stufe 2**.
4. Wenn auch Bilder, Videos und Sprachmodelle lokal laufen sollen, brauchst du **Stufe 3**.
5. Mehr GPU-Leistung bekommst du mit einem **Rechenknoten** zusätzlich.

## Was du damit machen kannst

### Die Ausbaustufen

| Stufe | Für wen | Hardware (Richtwert) | Was geht |
|---|---|---|---|
| **0 – Ausprobieren** | Neugierige | eigener Laptop, Mac oder WSL | Chat, Agenten und Projekte mit Cloud-Modellen. Kein Dauerbetrieb, keine Nachtaufträge. Messenger, Telefon und Sprachassistent nur, solange der Rechner an ist. **Nur zum Testen.** |
| **1 – Homeserver klein** | Haushalt, nur Cloud-Modelle | 4 Kerne, 16 GB RAM, 200 GB SSD, immer an (Referenz C) | Alles außer lokalen Modellen: Agenten rund um die Uhr, Butler, Messenger, Module, Föderation. |
| **2 – Homeserver Standard** | Haushalt mit Hausautomation, Sprache und Containern | 6–8 Kerne, 32 GB RAM, SSD plus große Datenplatte, kleine NVIDIA-GPU optional (Referenz B) | Dazu Spracherkennung lokal, Container, Archiv und Medien. |
| **3 – Homeserver voll** | Alles lokal, auch KI-Bilder und Video sowie lokale Modelle | 12 und mehr Kerne, 64 GB RAM, NVMe, NVIDIA ab 16 GB (Referenz A) | Dazu Bilder und Videos lokal (ab 12 GB Grafikspeicher), lokale Sprachmodelle über Ollama, VMs. |
| **+ Rechenknoten** | Wer mehr GPU-Leistung will | zweiter Rechner mit GPU im Netz (Referenz D) | Rechenjobs werden an den Knoten verteilt, Container können dort laufen (siehe Compute-Nodes). |

„Richtwert“ heißt: So laufen unsere Instanzen. Werte unterhalb von Stufe 1 sind nicht getestet und werden deshalb nicht genannt.

### Die Referenz-Instanzen

Angegeben ist nur die Hardware der echten Instanzen.

| Referenz | Prozessor | RAM | Speicher | GPU |
|---|---|---|---|---|
| **A – Homeserver voll** | Ryzen 9 9900X, 12 Kerne / 24 Threads | 64 GB | 3× NVMe, zusammen etwa 5,5 TB | NVIDIA RTX 5060 Ti, 16 GB |
| **B – Homeserver Standard** | Ryzen 5 4500, 6 Kerne / 12 Threads | 32 GB | 2× SSD mit 512 GB (gespiegelt) plus 18 TB Festplatte | NVIDIA Quadro P2200, 5 GB |
| **C – Homeserver klein** | virtueller Server, 4 vCPU | 16 GB | 200 GB SSD | keine |
| **D – Rechenknoten** | Ryzen 9 5900XT, 16 Kerne / 32 Threads | 78 GB nutzbar | 3 TB NVMe | NVIDIA RTX 5060 Ti, 16 GB |

Gemessen wurde am 28.11.2026. Der HydraHive-Dienst allein braucht im Alltag **0,5 bis 5 GB RAM**, je nach Datenmenge. Eine frische Testinstanz kam mit unter 0,5 GB aus. Den größten Teil eines Homeservers brauchen nicht HydraHive selbst, sondern **lokale Modelle, Container, VMs und Medien**.

## Gut zu wissen

Diese Grenzen sind fest im Installer eingebaut:

- **Bilder und Videos lokal** (ComfyUI): Du brauchst eine NVIDIA-GPU mit mindestens 12 GB Grafikspeicher und 40 GB freien Platz. Sonst wird das Modul nicht installiert (`installer/modules/72-local-media.sh`).
- **Spracherkennung lokal** (Whisper in einem Container): Der Installer richtet sie für den Prozessor ein (Standardmodell „small“, Rechengenauigkeit int8). Eine Grafikkarte ist dafür nicht nötig (`installer/modules/55-voice.sh`).
- **VMs**: QEMU/KVM. Das geht nur unter Linux, und die Virtualisierung (KVM) muss im BIOS eingeschaltet sein (`installer/modules/65-vms.sh`).
- **Container**: incus, eingerichtet vom Linux-Installer (`installer/modules/70-containers.sh`). Auf dem Mac sind Container nur optional über eine zusätzliche Linux-VM (Colima) möglich, die dauerhaft Arbeitsspeicher kostet (`installer/install-mac.sh`).
- **Cloud-Modelle**: Dafür ist keine besondere Hardware nötig, gerechnet wird beim Anbieter.
- **Rechenknoten**: Ein Knoten ist ein freigegebener Ubuntu-Rechner, der sich von sich aus mit HydraHive verbindet (siehe **Compute-Nodes**).

Es gibt **keine Prüfung der Hardware** beim Start und keine Sperre. Auf einem Laptop, unter WSL und auf dem Mac zeigt der Installer vor dem Start nur einen Hinweis, dass HydraHive dort zum Ausprobieren läuft (`installer/lib/homeserver-hint.sh`).

*Stand: Hardware-Referenzen gemessen am 28.11.2026.*
