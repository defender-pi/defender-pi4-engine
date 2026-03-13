

import time
import json
import os
import socket
import subprocess
from flask import Flask, Response, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

# --- SYSTEM PATHS & TUNING ---
FRAME_PATH = "/dev/shm/frame.jpg"
DATA_PATH = "/dev/shm/data.json"
TARGET_FPS = 30
FRAME_INTERVAL = 1.0 / TARGET_FPS

# Global cache to protect the frontend from half-written JSON reads
last_valid_json = None 

def get_local_ip():
    """Dynamically grabs the active local LAN/Wi-Fi IP address."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

def get_tailscale_ip():
    """Grabs the static Tailscale IP for secure remote access."""
    try:
        ip = subprocess.check_output(['tailscale', 'ip', '-4']).decode('utf-8').strip()
        return ip
    except Exception:
        return "Offline"

def generate_frames():
    """Aggressively polls RAM disk for frames, validates them, and paces network delivery."""
    last_mtime = 0
    last_yield_time = 0

    while True:
        try:
            if not os.path.exists(FRAME_PATH):
                time.sleep(0.05)
                continue

            current_mtime = os.path.getmtime(FRAME_PATH)

            # 1. Stale Stream Protection (Backend AI crashed/stopped)
            if time.time() - current_mtime > 3.0:
                time.sleep(0.5)
                continue

            # 2. CPU-Safe Micro-Polling
            if current_mtime == last_mtime:
                time.sleep(0.005) # 5ms sleep: Yields core to AI, wakes up instantly on write
                continue

            # 3. Burst Smoothing & FPS Pacing
            time_since_last = time.time() - last_yield_time
            if time_since_last < FRAME_INTERVAL:
                time.sleep(FRAME_INTERVAL - time_since_last)

            # 4. Read File
            with open(FRAME_PATH, "rb") as f:
                frame = f.read()

            # 5. Cryptographic-style Tearing Prevention (Verify JPEG Magic Numbers)
            if frame and frame.startswith(b'\xff\xd8') and frame.endswith(b'\xff\xd9'):
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
                
                last_mtime = current_mtime
                last_yield_time = time.time()

        except Exception as e:
            print(f"[STREAM ERROR] {e}")
            time.sleep(0.1)

@app.route('/')
def index():
    return "DEFENDER Edge API is running! Target /stream and /data"

@app.route('/stream')
def stream():
    # Cache-busting headers are handled by the multipart boundaries, but this ensures a clean pipe
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/data')
def data():
    global last_valid_json
    try:
        if not os.path.exists(DATA_PATH):
            return jsonify(last_valid_json)

        with open(DATA_PATH, "r") as f:
            content = f.read()

        # JSON Parse Validation: If the file is half-written, this throws a JSONDecodeError
        # protecting the frontend dashboard from crashing on bad data.
        parsed_data = json.loads(content)
        last_valid_json = parsed_data 
        
        response = jsonify(parsed_data)
        # Prevent browser caching of telemetry
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        return response
        
    except json.JSONDecodeError:
        # File was caught mid-write! Return the last known good state.
        return jsonify(last_valid_json)
    except Exception as e:
        print(f"[DATA ERROR] {e}")
        return jsonify(last_valid_json)

if __name__ == '__main__':
    local_ip = get_local_ip()
    ts_ip = get_tailscale_ip()
    
    print("\n==================================================")
    print(" 🛡️  DEFENDER Edge API Engine Active")
    print("==================================================")
    print(" [LOCAL LAN] - Low Latency On-Site Access:")
    print(f" Stream: http://{local_ip}:5000/stream")
    print(f" Data:   http://{local_ip}:5000/data")
    print("--------------------------------------------------")
    print(" [TAILSCALE] - Secure Remote Over-the-Air Access:")
    print(f" Stream: http://{ts_ip}:5000/stream")
    print(f" Data:   http://{ts_ip}:5000/data")
    print("==================================================\n")
    
    app.run(host='0.0.0.0', port=5000, threaded=True)