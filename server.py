import os
import sys
import psutil
import time
import subprocess
import threading
import numpy as np
import httpx
from flask import Flask, jsonify, Response, request
from flask_cors import CORS

# Optional imports for video capture (wrapped in try-except for headless server safeties)
try:
    import mss
    import cv2
    HAS_CAPTURE = True
except ImportError:
    HAS_CAPTURE = False

LLM_SERVER_URL = "http://127.0.0.1:8081/v1/chat/completions"
SYSTEM_PROMPT = (
    "You are the brain of a Reachy Mini robot that can see through a camera. "
    "Provide short, friendly, concise answers. Answer questions about the robot's sensors, "
    "its camera view, and its current environment."
)

app = Flask(__name__)
CORS(app)

# Configuration Limits (Always Free tier safeties)
MAX_CPU_PERCENT = 90.0
MAX_RAM_PERCENT = 85.0
MAX_DISK_PERCENT = 90.0
MAX_SESSION_DURATION = 1800  # 30 minutes in seconds

# State Tracking
simulation_process = None
llm_process = None
session_start_time = None
monitoring_active = True

def check_resources():
    """Checks system resources and returns True if healthy, False if limits exceeded."""
    cpu = psutil.cpu_percent(interval=0.5)
    ram = psutil.virtual_memory().percent
    disk = psutil.disk_usage('/').percent
    
    if cpu > MAX_CPU_PERCENT:
        print("[WARNING] CPU limit exceeded!")
        return False
    if ram > MAX_RAM_PERCENT:
        print("[WARNING] RAM limit exceeded!")
        return False
    if disk > MAX_DISK_PERCENT:
        print("[WARNING] Disk space limit exceeded!")
        return False
    return True

def kill_process_gracefully(proc):
    """Kills a process and its children gracefully."""
    if proc is None:
        return
    try:
        parent = psutil.Process(proc.pid)
        for child in parent.children(recursive=True):
            child.terminate()
        parent.terminate()
        gone, alive = psutil.wait_procs(parent.children(recursive=True) + [parent], timeout=3)
        for p in alive:
            p.kill()
    except Exception as e:
        print(f"[Monitor] Error killing process: {e}")

def resource_monitor_loop():
    """Background thread that continuously monitors system health and sessions."""
    global simulation_process, llm_process, session_start_time
    print("[Monitor] Resource monitoring thread started.")
    
    while monitoring_active:
        time.sleep(5)
        if not check_resources():
            print("[CRITICAL] Resource limits exceeded! Shutting down simulation to prevent server lockup.")
            shutdown_servers()
            continue
            
        if session_start_time is not None:
            elapsed = time.time() - session_start_time
            if elapsed > MAX_SESSION_DURATION:
                print(f"[Monitor] Session exceeded limit. Shutting down to save resources.")
                shutdown_servers()

def shutdown_servers():
    global simulation_process, llm_process, session_start_time
    if simulation_process:
        print("[Server] Terminating Reachy simulation...")
        kill_process_gracefully(simulation_process)
        simulation_process = None
    if llm_process:
        print("[Server] Terminating LLM Server...")
        kill_process_gracefully(llm_process)
        llm_process = None
    session_start_time = None

def generate_video_frames():
    """Captures the X11 virtual display and yields JPEG frames for MJPEG streaming."""
    if not HAS_CAPTURE:
        print("[Video] Video capture libraries (mss or cv2) are missing.")
        return

    # Direct capture to display :99 (Xvfb virtual display)
    os.environ["DISPLAY"] = ":99"
    
    # Wait for the window to actually start rendering
    time.sleep(3)
    
    try:
        with mss.mss() as sct:
            # We capture the main virtual monitor
            monitor = sct.monitors[1]
            while simulation_process is not None:
                # Capture frame
                sct_img = sct.grab(monitor)
                img = np.array(sct_img)
                # Convert BGRA to BGR
                frame = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
                # Resize to save bandwidth (Always Free tier egress safeties)
                frame = cv2.resize(frame, (640, 360))
                # Compress as JPEG
                _, buffer = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 60])
                
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
                
                time.sleep(0.1) # ~10 FPS to keep CPU load lightweight
    except Exception as e:
        print(f"[Video] Error capturing frames: {e}")

@app.route('/video_feed')
def video_feed():
    """Endpoint for web dashboard to stream MuJoCo visual display."""
    if simulation_process is None:
        return "Simulation is offline.", 503
    return Response(generate_video_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/chat', methods=['POST'])
def chat():
    payload = request.get_json(silent=True)
    if not payload or 'message' not in payload:
        return jsonify({"error": "Missing 'message' field."}), 400

    user_message = str(payload.get('message', '')).strip()
    if not user_message:
        return jsonify({"error": "Empty message."}), 400

    if llm_process is None:
        return jsonify({"error": "LLM server is not running."}), 503

    try:
        response = httpx.post(
            LLM_SERVER_URL,
            json={
                "model": "gemma-4-E4B-it",
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_message}
                ]
            },
            timeout=60.0
        )
        response.raise_for_status()
        data = response.json()
        reply = data.get('choices', [{}])[0].get('message', {}).get('content')
        if not reply:
            return jsonify({"error": "LLM returned an empty reply."}), 502
        return jsonify({"reply": reply})
    except httpx.RequestError as exc:
        print(f"[Chat] LLM request failed: {exc}")
        return jsonify({"error": "Could not reach local LLM server."}), 503
    except Exception as exc:
        print(f"[Chat] Unexpected error: {exc}")
        return jsonify({"error": "Unexpected chat error."}), 500

@app.route('/status', methods=['GET'])
def get_status():
    cpu = psutil.cpu_percent()
    ram = psutil.virtual_memory().percent
    disk = psutil.disk_usage('/').percent
    return jsonify({
        "status": "online",
        "cpu_usage": f"{cpu}%",
        "ram_usage": f"{ram}%",
        "disk_usage": f"{disk}%",
        "simulation_running": simulation_process is not None,
        "llm_running": llm_process is not None
    })

@app.route('/start', methods=['POST'])
def start_simulation():
    global simulation_process, llm_process, session_start_time
    if not check_resources():
        return jsonify({"error": "Cannot start simulation: Server resources near limit."}), 503
        
    if simulation_process is not None:
        return jsonify({"message": "Simulation is already running."}), 200

    try:
        # Setup environment variable to force MuJoCo to render on virtual display :99
        env = os.environ.copy()
        env["DISPLAY"] = ":99"
        
        # Start virtual framebuffer if not running
        # command: xvfb-run -s "-screen 0 1024x768x24" reachy-mini-daemon --sim --scene minimal
        simulation_process = subprocess.Popen(
            ["xvfb-run", "-s", "-screen 0 1024x768x24", "reachy-mini-daemon", "--sim", "--scene", "minimal"],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        
        # Start LLM server
        llm_process = subprocess.Popen(
            ["llama-server", "-hf", "ggml-org/gemma-4-E4B-it-GGUF", "-np", "1", "-c", "2048", "-fa", "on"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        
        session_start_time = time.time()
        return jsonify({"message": "Simulation and LLM started on virtual display."}), 200
        
    except Exception as e:
        shutdown_servers()
        return jsonify({"error": f"Failed to start servers: {str(e)}"}), 500

@app.route('/stop', methods=['POST'])
def stop_simulation():
    shutdown_servers()
    return jsonify({"message": "Simulation stopped."}), 200

if __name__ == '__main__':
    monitor_thread = threading.Thread(target=resource_monitor_loop, daemon=True)
    monitor_thread.start()
    app.run(host='0.0.0.0', port=5000)
