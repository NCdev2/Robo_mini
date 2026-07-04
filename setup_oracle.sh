#!/usr/bin/env bash

# Exit immediately if a command exits with a non-zero status
set -e

echo "========================================="
echo "  Setting up Reachy Simulation Backend  "
echo "========================================="

# 1. Update OS package lists
echo "[1/4] Updating package lists..."
sudo apt-get update -y

# 2. Install headless X-Server (Xvfb) and OpenGL/GUI support libraries
echo "[2/4] Installing virtual display server and OpenGL dependencies..."
sudo apt-get install -y \
    xvfb \
    libgl1-mesa-dri \
    libgl1-mesa-glx \
    libglew2.2 \
    libosmesa6 \
    libxrender1 \
    libxext6 \
    libxtst6 \
    libxi6 \
    python3-pip \
    python3-venv \
    ffmpeg

# 3. Create virtual environment
echo "[3/4] Creating python virtual environment..."
python3 -m venv reachy_env
source reachy_env/bin/activate

# 4. Install dependencies
echo "[4/4] Installing Python packages..."
pip install --upgrade pip
pip install -r requirements_oracle.txt

# Download model weights for llama.cpp server
echo "[Bonus] Downloading Gemma 2B model weights..."
mkdir -p models
wget -O models/gemma-2b-it.gguf https://huggingface.co/ggml-org/gemma-1.1-2b-it-GGUF/resolve/main/gemma-1.1-2b-it.gguf || echo "Failed to auto-download model. Please place it in models/ manualy."

echo ""
echo "========================================="
echo "  Setup Completed Successfully!          "
echo "  To start the server, run:              "
echo "  source reachy_env/bin/activate         "
echo "  python server.py                       "
echo "========================================="
