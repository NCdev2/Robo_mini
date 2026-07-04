import time
import subprocess
import threading
import base64
import argparse
import httpx
import cv2
import numpy as np
from reachy_mini import ReachyMini
from openai import OpenAI
from openai import APIConnectionError
import speech_recognition as sr

# Parse command-line arguments for configurable features
parser = argparse.ArgumentParser(description="Reachy Mini App with Voice, Vision, and Chat Modes.")
parser.add_argument("--voice", action="store_true", dest="voice", default=True, help="Enable voice interaction mode (default: True).")
parser.add_argument("--chat", action="store_false", dest="voice", help="Disable voice mode and enable text chat mode.")
parser.add_argument("--no-tts", action="store_true", help="Disable text-to-speech audio feedback.")
parser.add_argument("--no-webcam", action="store_true", help="Disable laptop webcam and face tracking.")
parser.add_argument("--no-robot-cam", action="store_true", help="Disable fetching the robot's camera feed.")
parser.add_argument("--gui", action="store_true", dest="gui", default=True, help="Enable the OpenCV preview window (default: True).")
parser.add_argument("--no-gui", action="store_false", dest="gui", help="Disable the OpenCV preview window completely.")
args = parser.parse_args()

# ─────────────────────────────────────────────
# 1. Connect to the simulated Reachy Mini
# ─────────────────────────────────────────────
print("Connecting to Reachy Mini Simulation...")
reachy = ReachyMini()

# ─────────────────────────────────────────────
# 2. LLM Client Setup (llama-server on :8081)
# ─────────────────────────────────────────────
print("Setting up LLM client (pointing to local llama-server on port 8081)...")

try:
    r = httpx.get("http://localhost:8081/health", timeout=3)
    print(f"LLM server is online (status: {r.json().get('status', 'ok')}).")
except Exception:
    print("\n❌ ERROR: Could not reach llama-server on port 8081!")
    print("   Please start it first in a separate terminal window:")
    print("   source reachy_mini_env/Scripts/activate")
    print("   llama-server -hf ggml-org/gemma-4-E4B-it-GGUF -np 2 -c 2048 --port 8081")
    print("   Then wait for 'llama server listening' before running this script.\n")
    raise SystemExit(1)

client = OpenAI(
    base_url="http://localhost:8081/v1",
    api_key="not-needed"
)

# ─────────────────────────────────────────────
# 3. TTS – PowerShell SAPI (never freezes)
# ─────────────────────────────────────────────
def speak(text):
    """Speak text using Windows SAPI via a fresh PowerShell subprocess."""
    # In PowerShell single-quoted strings, single quotes are escaped by doubling them ('')
    safe_text = text.replace("'", "''").replace('"', '')
    ps_command = (
        f"Add-Type -AssemblyName System.Speech; "
        f"$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.Volume = 100; $s.Rate = 0; "
        f"$s.Speak('{safe_text}')"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_command],
            timeout=60, check=False
        )
    except subprocess.TimeoutExpired:
        print("[TTS] Speech timed out, skipping.")
    except Exception as e:
        print(f"[TTS] Error: {e}")

# ─────────────────────────────────────────────
# 4. Camera Vision
# ─────────────────────────────────────────────
# Haar Cascade for face detection (bundled with OpenCV)
face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')

# Open the laptop webcam (device 0)
cap = None
if not args.no_webcam:
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("[Warning] Could not open webcam. Vision features will be disabled.")
        cap = None
    else:
        print("[Webcam] Connected successfully.")
else:
    print("[Webcam] Laptop webcam disabled by user.")

# Shared state for face tracking thread
face_position = {"x": 0.0, "y": 0.0, "detected": False}
tracking_active = False

def capture_frame_as_base64():
    """Capture a single webcam frame and return it as a base64-encoded JPEG string."""
    if cap is None:
        return None
    ret, frame = cap.read()
    if not ret:
        return None
    _, buffer = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    return base64.b64encode(buffer).decode('utf-8')

def face_tracking_loop():
    """Background thread: show Reachy's simulation camera + face tracking from laptop webcam."""
    global tracking_active
    
    # Check if anything is enabled. If not, exit immediately.
    if args.no_robot_cam and (cap is None or args.no_webcam):
        return

    # Frame properties
    frame_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) if cap is not None else 640
    frame_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) if cap is not None else 480
    display_h = 360
    display_w = 480

    while tracking_active:
        panels = []
        headers = []

        # ── Get Reachy's own simulation camera frame ──
        if not args.no_robot_cam:
            reachy_frame = None
            try:
                reachy_frame = reachy.media.get_frame()
            except Exception:
                pass

            if reachy_frame is not None:
                reachy_resized = cv2.resize(reachy_frame, (display_w, display_h))
            else:
                # Placeholder if Reachy camera not available yet
                reachy_resized = np.zeros((display_h, display_w, 3), dtype=np.uint8)
                cv2.putText(reachy_resized, "Reachy camera", (80, display_h // 2 - 15),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (150, 150, 150), 2)
                cv2.putText(reachy_resized, "initializing...", (90, display_h // 2 + 20),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (100, 100, 100), 1)
            
            panels.append(reachy_resized)
            headers.append(("< Reachy's Eyes (Simulation Camera)", 8))

        # ── Get laptop webcam frame for face tracking ──
        if cap is not None:
            ret, laptop_frame = cap.read()
            if ret:
                # Face detection on laptop webcam
                gray = cv2.cvtColor(laptop_frame, cv2.COLOR_BGR2GRAY)
                faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))

                laptop_display = laptop_frame.copy()
                if len(faces) > 0:
                    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
                    cx = x + w // 2
                    cy = y + h // 2
                    cv2.rectangle(laptop_display, (x, y), (x + w, y + h), (0, 255, 0), 2)
                    cv2.circle(laptop_display, (cx, cy), 5, (0, 255, 0), -1)
                    cv2.putText(laptop_display, "Tracking", (x, y - 8),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)

                    norm_x = (cx / frame_w) - 0.5
                    norm_y = (cy / frame_h) - 0.5
                    world_y = -norm_x * 0.6
                    world_z = -norm_y * 0.4 + 0.1
                    face_position["y"] = world_y
                    face_position["z"] = world_z
                    face_position["detected"] = True
                    try:
                        reachy.look_at_world(x=0.6, y=world_y, z=world_z, duration=0.3)
                    except Exception:
                        pass
                else:
                    face_position["detected"] = False
                    cv2.putText(laptop_display, "No face", (10, 35),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 100, 255), 2)

                laptop_resized = cv2.resize(laptop_display, (display_w, display_h))
                panels.append(laptop_resized)
                # Find position based on how many panels we have
                headers.append(("Your Camera (Face Tracking) >", display_w + 20 if len(panels) > 1 else 8))

        # Check if we actually ended up with any panels to display
        if not panels:
            time.sleep(0.1)
            continue

        # ── Build display ──
        if len(panels) == 2:
            # Divider line between panels
            divider = np.zeros((display_h, 4, 3), dtype=np.uint8)
            divider[:] = (60, 60, 60)
            combined = np.hstack([panels[0], divider, panels[1]])
        else:
            combined = panels[0]

        total_w = combined.shape[1]

        # Header bar
        header = np.zeros((32, total_w, 3), dtype=np.uint8)
        header[:] = (30, 30, 30)
        for text, x_pos in headers:
            color = (100, 220, 100) if "Reachy" in text else (100, 180, 255)
            cv2.putText(header, text, (x_pos, 21),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)

        final_display = np.vstack([header, combined])

        # Footer controls bar
        footer = np.zeros((26, total_w, 3), dtype=np.uint8)
        footer[:] = (20, 20, 20)
        cv2.putText(footer, "P = Pause  |  Q = Quit", (8, 18),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (160, 160, 160), 1)
        final_display = np.vstack([final_display, footer])

        cv2.imshow("Reachy's Vision", final_display)

        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            tracking_active = False
            break
        elif key == ord('p'):
            print("[Vision] Paused. Press P again to resume.")
            while True:
                paused_view = final_display.copy()
                overlay = paused_view.copy()
                cv2.rectangle(overlay, (0, 0), (total_w, final_display.shape[0]), (0, 0, 0), -1)
                cv2.addWeighted(overlay, 0.55, paused_view, 0.45, 0, paused_view)
                cv2.putText(paused_view, "PAUSED", (total_w // 2 - 80, final_display.shape[0] // 2),
                            cv2.FONT_HERSHEY_SIMPLEX, 1.8, (255, 255, 255), 3)
                cv2.putText(paused_view, "Press P to resume", (total_w // 2 - 110, final_display.shape[0] // 2 + 50),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 2)
                cv2.imshow("Reachy's Vision", paused_view)
                rk = cv2.waitKey(100) & 0xFF
                if rk == ord('p'):
                    print("[Vision] Resumed.")
                    break
                elif rk == ord('q'):
                    tracking_active = False
                    break

        time.sleep(0.05)  # ~20 FPS

    cv2.destroyAllWindows()




# ─────────────────────────────────────────────
# 5. STT Setup
# ─────────────────────────────────────────────
recognizer = sr.Recognizer()


# ─────────────────────────────────────────────
# 6. Main Interactive Loop
# ─────────────────────────────────────────────
def run_interaction_loop(use_voice, mic_source=None):
    global tracking_active
    
    messages = [
        {"role": "system", "content": (
            "You are the brain of a Reachy Mini robot that can see through a webcam. "
            "You can describe what you see when the user asks. "
            "Provide short, friendly, concise answers."
        )}
    ]
    
    while True:
        if use_voice and mic_source is not None:
            print("--- Listening... ---")
            try:
                audio = recognizer.listen(mic_source, timeout=5, phrase_time_limit=10)
                user_input = recognizer.recognize_google(audio)
                print(f"You said: {user_input}")
            except sr.WaitTimeoutError:
                continue
            except sr.UnknownValueError:
                print("(Could not understand audio, please try again)")
                continue
            except sr.RequestError as e:
                print(f"(Speech recognition service error: {e})")
                continue
        else:
            try:
                user_input = input("You: ")
            except (KeyboardInterrupt, EOFError):
                break
                
        if not user_input.strip():
            continue
            
        if 'quit' in user_input.lower() or 'exit' in user_input.lower():
            break
            
        # Build message — include vision if user asks about seeing/looking and camera is enabled
        vision_keywords = ["see", "look", "watch", "what is", "who is", "describe", "around", "camera", "front"]
        use_vision = cap is not None and any(kw in user_input.lower() for kw in vision_keywords)
        
        if use_vision:
            print("[Vision] Capturing image...")
            img_b64 = capture_frame_as_base64()
            if img_b64:
                messages.append({
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_input},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}}
                    ]
                })
            else:
                messages.append({"role": "user", "content": user_input})
        else:
            messages.append({"role": "user", "content": user_input})
            
        # Send to Gemma
        try:
            response = client.chat.completions.create(
                model="gemma-4-E4B-it",
                messages=messages
            )
        except APIConnectionError:
            print("\n[Warning] Lost connection to llama-server. Skipping this turn.\n")
            continue
        except Exception as e:
            print(f"\n[LLM Error] {e}\n")
            continue
            
        gemma_reply = response.choices[0].message.content
        print(f"\nReachy: {gemma_reply}\n")
        messages.append({"role": "assistant", "content": gemma_reply})
        
        # Nod while speaking (simulation)
        try:
            reachy.look_at_world(x=0.5, y=0, z=0.2, duration=0.4)
            time.sleep(0.3)
            reachy.look_at_world(x=0.5, y=0, z=0, duration=0.4)
        except Exception:
            pass
            
        # Speak reply if TTS is not disabled
        if not args.no_tts:
            speak(gemma_reply)


def main():
    global tracking_active
    
    # Start face-tracking thread only if GUI is enabled and there is something to show
    show_gui = args.gui and (cap is not None or not args.no_robot_cam)
    
    if show_gui:
        tracking_active = True
        tracker = threading.Thread(target=face_tracking_loop, daemon=True)
        tracker.start()
        print("[GUI] Preview started — 'Reachy's Vision' window is open.")
        if cap is not None:
            print("[Face Tracking] Active — Reachy will follow your face!")
    else:
        print("[GUI] Preview window is disabled.")

    print("\n========================================================")
    print("Reachy Mini + Gemma Simulation is Ready!")
    
    gui_status = "ENABLED" if show_gui else "DISABLED"
    use_voice = args.voice
    voice_status = "ENABLED" if use_voice else "DISABLED (Chat-only)"
    tts_status = "ENABLED" if not args.no_tts else "DISABLED"
    webcam_status = "ENABLED" if cap is not None else "DISABLED"
    robot_cam_status = "ENABLED" if not args.no_robot_cam else "DISABLED"
    
    print(f"GUI Preview:   {gui_status}")
    print(f"Voice Mode:   {voice_status}")
    print(f"Speak (TTS):  {tts_status}")
    print(f"Webcam (Face): {webcam_status}")
    print(f"Robot Camera: {robot_cam_status}")
    print("========================================================\n")
    
    if use_voice:
        try:
            with sr.Microphone() as source:
                print("Calibrating microphone for ambient noise... please wait.")
                recognizer.adjust_for_ambient_noise(source, duration=2)
                print("Calibration complete. Speak to Reachy now! (or say 'quit' to exit)\n")
                run_interaction_loop(use_voice=True, mic_source=source)
        except Exception as e:
            print(f"[Warning] Failed to initialize microphone: {e}")
            print("   Falling back to Chat-only (Text) Mode.")
            use_voice = False
            
    if not use_voice:
        print("Chat-only Mode. Type your messages to Reachy below (type 'quit' to exit).\n")
        run_interaction_loop(use_voice=False, mic_source=None)
        
    print("Shutting down...")
    tracking_active = False
    if cap is not None:
        cap.release()


if __name__ == "__main__":
    main()
