# Reachy Mini Robot Simulation — Project Plan

## Overview

This project builds a fully interactive AI-powered robotic simulation using the **Reachy Mini** robot SDK, a local **Gemma LLM** (via llama.cpp), and a **cloud-hosted web dashboard**. The goal is to enable natural voice conversations with a simulated robot, with the option to scale to a full cloud deployment accessible from any browser.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        USER'S BROWSER                           │
│          Firebase Hosting — https://reachy-mini-cloud.web.app   │
│   ┌──────────────────────┐  ┌─────────────────────────────────┐ │
│   │   Live Video Feed    │  │      Real-Time Chat Interface   │ │
│   │  (MJPEG from Oracle) │  │       (Synced via Firestore)    │ │
│   └──────────────────────┘  └─────────────────────────────────┘ │
└───────────────────────┬────────────────────────┬────────────────┘
                        │                        │
            Video Stream│                        │ Chat (Firestore)
                        ▼                        ▼
┌────────────────────────────────┐  ┌────────────────────────────┐
│     Oracle Cloud A1 Instance   │  │   Google Firebase (Free)   │
│       (ARM, 24GB RAM, Free)    │  │                            │
│                                │  │  • Firestore Database      │
│  • server.py (Flask API)       │  │    (Chat History & Logs)   │
│  • llama-server (Gemma LLM)    │  │  • Firebase Hosting        │
│  • reachy-mini-daemon (MuJoCo) │  │    (Web Dashboard)         │
│  • Xvfb (Virtual 3D Display)  │  │                            │
│  • Resource Monitor (Safety)   │  │                            │
└────────────────────────────────┘  └────────────────────────────┘
```

---

## Goals

| # | Goal | Status |
|---|---|---|
| 1 | Run Reachy Mini robot simulation locally (MuJoCo) | ✅ Complete |
| 2 | Connect a local Gemma LLM via llama-server | ✅ Complete |
| 3 | Enable voice input (Speech-to-Text) | ✅ Complete |
| 4 | Enable voice output (Text-to-Speech) | ✅ Complete |
| 5 | Robot head animation during conversation | ✅ Complete |
| 6 | Prevent microphone feedback loop | ✅ Complete (sequential loop) |
| 7 | Build Firebase web dashboard (Frontend) | ✅ Complete |
| 8 | Integrate Firestore real-time chat database | ✅ Complete |
| 9 | Add live 3D simulation video feed to dashboard | ✅ Complete (backend ready) |
| 10 | Oracle Cloud backend setup & deployment scripts | ✅ Complete |
| 11 | Resource limits & graceful auto-shutdown safeguards | ✅ Complete |
| 12 | Deploy web dashboard to Firebase Hosting | 🔜 Pending |
| 13 | Configure Oracle Cloud A1 Instance | 🔜 Pending (awaiting signup) |
| 14 | End-to-end cloud test | 🔜 Pending |

---

## Technology Stack

### Local Simulation
| Component | Technology |
|---|---|
| Robot SDK | `reachy-mini` Python SDK |
| 3D Physics Engine | MuJoCo (via `reachy-mini-daemon`) |
| AI Language Model | Gemma 4 (4-bit quantized) via `llama.cpp` |
| LLM Server | `llama-server` on `localhost:8081` |
| Speech Recognition | `SpeechRecognition` + Google Web Speech API |
| Text-to-Speech | `pyttsx3` (offline, system TTS voices) |
| Package Manager | `uv` + Python virtual environment |
| Terminal | PowerShell (Windows) |

### Cloud Infrastructure
| Component | Technology | Free Tier Limits |
|---|---|---|
| Backend Compute | Oracle Cloud ARM A1 (Ampere) | 4 OCPUs, 24 GB RAM — Always Free |
| Backend API | Flask + Flask-CORS (Python) | — |
| Video Streaming | MJPEG over HTTP (via `mss` + `OpenCV`) | — |
| Headless 3D Render | `Xvfb` virtual X11 display | — |
| Database | Google Cloud Firestore | 1 GB storage, 50k reads/day — Free |
| Frontend Hosting | Firebase Hosting | 10 GB/month bandwidth — Free |
| Frontend Build Tool | Vite (Vanilla JS) | — |

---

## Project File Structure

```
c:\Users\nevel\reachy_mini\
│
├── app.py                      # Local voice-chat app (main entry point)
├── server.py                   # Oracle Cloud backend API + Video Streamer
├── setup_oracle.sh             # One-click Oracle server setup script (bash)
├── requirements_oracle.txt     # Python dependencies for cloud server
│
└── reachy-frontend\            # Web Dashboard (Vite + Firebase)
    ├── index.html              # App entry point HTML
    ├── main.js                 # App logic (Firestore chat, video stream)
    ├── style.css               # Glassmorphism dark-mode styles
    ├── firebase-config.js      # Firebase & Firestore SDK initialization
    ├── firebase.json           # Firebase Hosting + Firestore config
    ├── .firebaserc             # Firebase project alias (reachy-mini-cloud)
    ├── firestore.rules         # Firestore security rules
    └── firestore.indexes.json  # Firestore indexes configuration
```

---

## Backend Safety & Resource Limits

The Oracle Cloud backend (`server.py`) has hard limits to prevent runaway usage on the Always Free tier:

| Resource | Limit | Action if Exceeded |
|---|---|---|
| CPU Usage | 90% | Gracefully shutdown simulation + LLM |
| RAM Usage | 85% | Gracefully shutdown simulation + LLM |
| Disk Space | 90% | Gracefully shutdown simulation + LLM |
| Session Duration | 30 minutes | Gracefully shutdown, refuse new starts |
| Video Frame Rate | ~10 FPS | Fixed cap to reduce CPU and network load |
| Video Resolution | 640 × 360 | Fixed downscale to reduce egress bandwidth |

---

## Phase Roadmap

### Phase 1 — Local (✅ Complete)
- Robot SDK installed
- MuJoCo simulation running
- Gemma LLM running locally via llama-server
- Voice interaction working end-to-end

### Phase 2 — Firebase Frontend (✅ Complete)
- Firebase project `reachy-mini-cloud` created
- Vite web app scaffolded
- Firestore real-time chat database integrated
- Premium glassmorphism UI built
- Video feed container added to dashboard UI

### Phase 3 — Oracle Cloud Backend (🔜 In Progress)
- `server.py` written with resource monitoring
- `setup_oracle.sh` setup script ready
- Video streaming code written
- **Awaiting**: Oracle Cloud A1 instance creation by user

### Phase 4 — Integration & Go-Live (🔜 Pending)
- Upload backend files to Oracle via SCP
- Run `setup_oracle.sh` on the Oracle VM
- Start `server.py` on the VM
- Connect Firebase dashboard to Oracle IP
- Deploy frontend to Firebase Hosting
- Full end-to-end test

---

## Known Issues & Resolutions

| Issue | Root Cause | Resolution Applied |
|---|---|---|
| `'ReachyMini' has no attribute 'head'` | Incorrect SDK API | Replaced with `reachy.look_at_world(x, y, z, duration)` |
| `reachy-mini-daemon: command not found` | venv not activated | Must run `Activate.ps1` before each session |
| Port 8080 conflict | Another process on port | Moved llama-server to port 8081 |
| Terminal input blocked in Git Bash | Windows console encoding issue | Switch to PowerShell or `winpty python app.py` |
| JS syntax error in Vite (`\`...`)| Escaped template literal from file write | Fixed unescaped backticks in main.js |

---

## Credits & References

- [Reachy Mini Python SDK Docs](https://docs.pollen-robotics.com/)
- [MuJoCo Physics Engine](https://mujoco.org/)
- [llama.cpp (GGUF inference)](https://github.com/ggerganov/llama.cpp)
- [Gemma 4 Model (Google)](https://huggingface.co/google/gemma-4)
- [Firebase Free Tier Limits](https://firebase.google.com/pricing)
- [Oracle Always Free Cloud Tier](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
