# System

## What is this?

The System tab is your **diagnostics center**. Here you see at a glance whether everything is running, how many resources are used, and where data lives. Auto-refreshes every 10 seconds.

## What can I do here?

- **Health status** — DB, LLM, workspaces, disk
- **Live stats** — agents, projects, sessions, messages, tool calls, DB size
- **Paths** — where data, config, and DB live
- **Uptime** — since when the backend has been running

## Key terms

- **Health check** — automatic test per service. Green = OK, red = problem.
- **Compactions** — number of executed session compactions
- **Tool-call success rate** — how many tool calls succeeded

## Health checks in detail

| Check | What's tested | What to do if red |
|---|---|---|
| **DB** | SQLite file readable/writable | Check disk space, file permissions |
| **LLM** | LLM config exists + default model + provider | LLM tab → set config |
| **Workspaces** | `data/workspaces/` writable | Permissions, disk space |
| **Disk** | >5% free | Clean up or larger disk |

## Step by step

### When something doesn't work

1. Open the **System tab**
2. Check the health bar at the top — all four green?
3. If red: detail text gives a hint
4. Check backend log: `tail -f /tmp/hh2-backend.log`
5. If still problems → restart backend via `dev-start.sh`

### Load extra models

In the **Extensions** tab, the local image and video card (once installed) lists **Extra models**, for example Hunyuan3D 2.1 for the 3D workshop. Each model shows its size and licence text. Tick **Licence read** and click **Download**. After you confirm the size, HydraHive downloads exactly this model and verifies its checksum. Nothing is downloaded without your click. Only admins can do this.

### Turn on Blender for 3D and rendering

The **Extensions** tab has a **3D / Blender** card. It lets agents build 3D scenes and render images with no interface and no cloud. The card shows your graphics card and whether installation is possible.

- **Requirements:** an NVIDIA graphics card with at least 5 GB of graphics memory and about 6 GB of free disk space. Otherwise the button is **locked** and the card tells you why. With little graphics memory, large scenes can still fail.
- **Install:** click **Install** and confirm. HydraHive downloads Blender 4.5 LTS from blender.org (about 380 MB), verifies the checksum and starts it once as a test. The log follows along.
- **Afterwards:** agents with the “Images, music, video” area get the `blender_run` tool. It runs in a sandbox without network access and writes only to the agent's workspace.
- **One graphics card for both:** Blender and local image/video generation (ComfyUI) never run at the same time. A render waits until the other job is done.
- **Remove:** click **Remove**. The program is deleted and updates will not install it again. While it is switched on, updates keep it current. Admins only.

### Watch storage usage

- **DB size** — grows with every message. Slow at thousands of messages (DB VACUUM coming later).
- **Tool calls** — many tool calls benefit from compaction (Chat → Compact button)

## Common errors

- **DB red with `disk full`** — disk full, free space
- **LLM red with `No default model`** — LLM tab → pick model, save
- **Workspaces red with `Directory missing`** — backend started without write rights, restart with correct ENV vars

## Tips

- **Delete old sessions** when no longer needed — shrinks the DB
- **System tab as first stop** when there are issues — usually the answer is visible there
- **Auto-refresh leverages itself** — multiple browser tabs on System don't track anything extra, one tab is enough
