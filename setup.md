# Reachy Mini — Local Setup & Run Guide

> **All commands below are for PowerShell. Do NOT use Git Bash for these steps.**
> `reachy-mini-daemon` and other tools only exist inside the venv, so you must activate it first in every window.

---

## Prerequisites

Make sure you have completed initial install. The virtual environment is at:
`C:\Users\nevel\reachy_mini\reachy_mini_env\`

---

## Step-by-Step: Running Locally (3 Terminal Windows)

### 🖥️ Window 1 — LLM Server (llama-server)

Open a new **PowerShell** window and run:

```powershell
cd C:\Users\nevel\reachy_mini
.\reachy_mini_env\Scripts\Activate.ps1
llama-server -hf ggml-org/gemma-4-E4B-it-GGUF -np 2 -c 2048 --port 8081
```

Wait until you see: `llama server listening` before proceeding.

---

### 🤖 Window 2 — 3D Simulation Daemon

Open a **second PowerShell** window and run:

```powershell
cd C:\Users\nevel\reachy_mini
.\reachy_mini_env\Scripts\Activate.ps1
reachy-mini-daemon --sim --scene minimal
```

Wait until the daemon is fully started (no more log output) before proceeding.

---

### 🎤 Window 3 — Reachy App (Voice, Vision & Chat Configurable)

Open a **third PowerShell** window and run. You can configure which features to run to optimize execution speed or match your environment capabilities:

```powershell
cd C:\Users\nevel\reachy_mini
.\reachy_mini_env\Scripts\Activate.ps1
python app.py [OPTIONS]
```

#### Available Run Options:

*   **Default Full Mode** (Voice + Vision + Dual Camera Preview):
    ```powershell
    python app.py
    ```
*   **Chat-Only (Text input/output, no mic/speakers)**:
    ```powershell
    python app.py --chat
    ```
*   **No GUI Window (Saves CPU, high-speed conversation loop)**:
    ```powershell
    python app.py --no-gui
    ```
*   **No Webcam (Disables laptop camera / face-tracking only)**:
    ```powershell
    python app.py --no-webcam
    ```
*   **No Robot Camera View (Disables robot's eye feed simulation)**:
    ```powershell
    python app.py --no-robot-cam
    ```
*   **No Voice Output (Mute responses, text only)**:
    ```powershell
    python app.py --no-tts
    ```

*Combine them for maximum speed (e.g. Chat mode with GUI disabled):*
```powershell
python app.py --chat --no-gui
```

---

## 🌐 Web Dashboard (Optional)

```powershell
cd C:\Users\nevel\reachy_mini\reachy-frontend
npm run dev
```

---

## ⚠️ Common Mistakes & Fixes

| Mistake | Fix |
|---|---|
| Using `source reachy_mini_env/Scripts/activate` | That's bash syntax. In PowerShell use `.\reachy_mini_env\Scripts\Activate.ps1` |
| `reachy-mini-daemon: command not found` | Venv not activated. Run `Activate.ps1` first in that window |
| `--scene minimal~` (tilde at end) | Remove the `~`. Use exactly `--scene minimal` |
| `ModuleNotFoundError: No module named 'httpx'` | Venv not activated. Run `Activate.ps1` first |
| `HTTP 403` WebSocket error | Daemon not ready yet, or wrong scene name — restart with `--scene minimal` |
| LLM connection refused | llama-server not started yet, or wrong port — must be on port 8081 |
