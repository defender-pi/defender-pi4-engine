# this is node cam program used to stream while using a webcam on win/linux camera machine


import argparse
import sys
import socket
import struct
import cv2
import numpy as np
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from instrumentation.python.camera_profiler import (
    CameraProfiler,
    CameraStage,
)

# --- CLI ARGUMENT PARSING ---
parser = argparse.ArgumentParser(description="DEFENDER Edge Camera Client")
parser.add_argument('--wsl', action='store_true', help="Route traffic to WSL (127.0.0.1) instead of the Pi")
parser.add_argument('--ip', type=str, help="Manually override the target IP address")
parser.add_argument('--profile', action='store_true', help="Enable optional camera/network profiling")
args = parser.parse_args()

camera_profiler = CameraProfiler.from_env(enabled=args.profile)
camera_profiler.start()

# --- NETWORK CONFIGURATION ---
PORT = 8888

# Determine the target IP based on the flags provided
if args.ip:
    TARGET_IP = args.ip
    print(f"[*] ENGINE MODE: Custom IP Override -> {TARGET_IP}:{PORT}")
elif args.wsl:
    TARGET_IP = '127.0.0.1'
    print(f"[*] ENGINE MODE: WSL Local Testing -> {TARGET_IP}:{PORT}")
else:
    TARGET_IP = '100.122.74.118'  # Default Prod IP
    print(f"[*] ENGINE MODE: Raspberry Pi (Tailscale) -> {TARGET_IP}:{PORT}")


# --- INFERENCE CONFIGURATION ---
TARGET_SIZE = 416
CLASS_NAMES = {0: "Buffalo", 1: "Elephant", 2: "Rhino", 3: "Zebra"}
COLORS = [(255, 255, 0), (0, 69, 255), (0, 215, 255), (0, 255, 0)] # BGR format

def recvall(sock, n):
    """Safely pulls exact byte counts from the TCP stream to prevent buffer splitting."""
    data = bytearray()
    while len(data) < n:
        packet = sock.recv(n - len(data))
        if not packet:
            return None
        data.extend(packet)
    return bytes(data)

def connect_to_target():
    """Hacker-style persistent connection loop. Never dies on a network drop."""
    while True:
        try:
            print(f"[*] Attempting to connect to DEFENDER Engine ({TARGET_IP}:{PORT})...")
            client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            client.settimeout(5.0) 
            client.connect((TARGET_IP, PORT))
            client.settimeout(None) 
            print("[+] Connected to Inference Engine!")
            camera_profiler.record_reconnection()
            return client
        except Exception as e:
            camera_profiler.record_connection_failure()
            print(f"[-] Connection failed ({e}). Retrying in 3 seconds...")
            time.sleep(3)

# --- HARDWARE SETUP ---
cap = cv2.VideoCapture(0)
time.sleep(1.0) # Hardware warmup

# --- MAIN SURVIVAL LOOP ---
while True:
    client_socket = connect_to_target()
    prev_frame_time = 0

    try:
        while True:
            frame_id = camera_profiler.begin_frame()
            frame_start_ns = camera_profiler.start_frame()
            with camera_profiler.measure(
                CameraStage.CAMERA_CAPTURE, frame_id
            ):
                ret, frame = cap.read()
            
            if not ret or frame is None: 
                camera_profiler.record_failed_capture(frame_id)
                continue

            frame = cv2.flip(frame, 1)
            start_time = time.time()

            # 1. Compress and Prepare Frame
            with camera_profiler.measure(
                CameraStage.FRAME_RESIZE, frame_id
            ):
                frame_resized = cv2.resize(
                    frame, (TARGET_SIZE, TARGET_SIZE)
                )
            with camera_profiler.measure(
                CameraStage.JPEG_ENCODING, frame_id
            ):
                _, img_encoded = cv2.imencode(
                    '.jpg',
                    frame_resized,
                    [int(cv2.IMWRITE_JPEG_QUALITY), 80],
                )
                data = img_encoded.tobytes()
            camera_profiler.record_jpeg_size(len(data), frame_id)

            # 2. Push Frame to Engine
            transaction_start_ns = camera_profiler.start_transaction()
            with camera_profiler.measure(
                CameraStage.TCP_TRANSMISSION, frame_id
            ) as timer:
                client_socket.sendall(struct.pack("<I", len(data)) + data)
            camera_profiler.record_tcp_send_bytes(
                timer.duration_seconds if timer else 0.0,
                len(data),
            )
            camera_profiler.record_submission(frame_id)

            # 3. Pull Telemetry Count
            with camera_profiler.measure(
                CameraStage.COUNT_RECEPTION, frame_id
            ) as timer:
                count_data = recvall(client_socket, 4)
            camera_profiler.record_response_wait(
                timer.duration_seconds if timer else 0.0,
                frame_id,
            )
            if not count_data: 
                print("[!] Engine disconnected. Dropping back to reconnect loop.")
                camera_profiler.record_connection_failure()
                camera_profiler.record_interrupted_transaction(frame_id)
                break 
            
            obj_count = struct.unpack("<i", count_data)[0]

            if obj_count < 0 or obj_count > 1000:
                print(f"[!] Network glitch: Invalid count {obj_count}. Skipping frame.")
                camera_profiler.record_invalid_response(frame_id)
                continue

            # 4. Pull Bounding Boxes
            if obj_count > 0:
                bytes_needed = obj_count * 24
                with camera_profiler.measure(
                    CameraStage.BOX_RECEPTION, frame_id
                ):
                    det_data = recvall(client_socket, bytes_needed)
                if not det_data:
                    camera_profiler.record_connection_failure()
                    camera_profiler.record_interrupted_transaction(frame_id)
                    break

                for i in range(obj_count):
                    chunk = det_data[i*24 : (i+1)*24]
                    x, y, w, h, label_idx, prob = struct.unpack("<ffffif", chunk)
                    
                    # 5. Draw Local Diagnostics
                    color = COLORS[label_idx % len(COLORS)]
                    label_text = f"{CLASS_NAMES.get(label_idx, 'Unknown')} {int(prob*100)}%"
                    
                    cv2.rectangle(frame_resized, (int(x), int(y)), (int(x+w), int(y+h)), color, 2)
                    cv2.putText(frame_resized, label_text, (int(x), int(y)-5), 
                                cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1)

            camera_profiler.record_detection_count(obj_count, frame_id)
            camera_profiler.record_transaction_end(
                transaction_start_ns, frame_id
            )

            # --- HUD & DIAGNOSTICS ---
            with camera_profiler.measure(
                CameraStage.DISPLAY_PROCESSING, frame_id
            ):
                end_time = time.time()
                latency_ms = (end_time - start_time) * 1000 
                
                new_frame_time = time.time()
                fps = 1 / (new_frame_time - prev_frame_time) if (new_frame_time - prev_frame_time) > 0 else 0
                prev_frame_time = new_frame_time

                cv2.rectangle(frame_resized, (0, 0), (160, 40), (0, 0, 0), -1)
                cv2.putText(frame_resized, f"FPS: {int(fps)}", (10, 20), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
                cv2.putText(frame_resized, f"Lat: {int(latency_ms)}ms", (10, 35), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)

                cv2.imshow("DEFENDER Local Feed", frame_resized)
                
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    camera_profiler.stop()
                    cap.release()
                    client_socket.close()
                    cv2.destroyAllWindows()
                    exit()

            camera_profiler.record_frame_processing(
                frame_start_ns, frame_id
            )
            camera_profiler.record_frame_completed(frame_id)

    except (ConnectionResetError, BrokenPipeError, struct.error) as e:
        print(f"[!] Stream interrupted: {e}")
        camera_profiler.record_connection_failure()
        camera_profiler.record_interrupted_transaction(frame_id)
        client_socket.close()

