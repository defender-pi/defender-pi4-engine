"""
benchmark_pytorch.py  -  YOLO PyTorch inference server.

Mirrors the Defender Pi architecture:
  - Listens on a TCP socket for JPEG frames from the Windows camera client
  - Runs YOLO inference on each frame
  - Returns detection count + bounding boxes back to the client
  - Logs per-frame latency, FPS, CPU, RAM

Usage:
    python benchmark_pytorch.py --model v11nano
    python benchmark_pytorch.py --model v26nano --port 8888 --log logs/pytorch_v26.log
"""

import argparse
import logging
import socket
import struct
import sys
import time

import cv2
import numpy as np
import psutil
from ultralytics import YOLO

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from config import log_system_info, setup_logger

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

parser = argparse.ArgumentParser(
    description="YOLO PyTorch benchmark server",
    formatter_class=argparse.ArgumentDefaultsHelpFormatter,
)
parser.add_argument("--model",  choices=["v11nano", "v26nano"], required=True)
parser.add_argument("--port",   type=int, default=8888)
parser.add_argument("--log",    default="logs/pytorch.log")
args = parser.parse_args()

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

setup_logger(args.log)
log_system_info(args.model, "PyTorch")

# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

model_path = f"models/{args.model}/model.pt"
logging.info(f"Loading model: {model_path}")
model = YOLO(model_path)

# ---------------------------------------------------------------------------
# Socket helpers  (same protocol as defender live-cam.py)
# ---------------------------------------------------------------------------

def recvall(sock, n):
    """Pull exactly n bytes from TCP stream."""
    data = bytearray()
    while len(data) < n:
        packet = sock.recv(n - len(data))
        if not packet:
            return None
        data.extend(packet)
    return bytes(data)


def send_detections(conn, results):
    """
    Send back:
      - int32  : detection count
      - N * 24 bytes : x, y, w, h (float32), label (int32), prob (float32)
    """
    boxes = results[0].boxes
    detections = []

    if boxes is not None and len(boxes) > 0:
        for box in boxes:
            x1, y1, x2, y2 = box.xyxy[0].tolist()
            x, y, w, h     = x1, y1, x2 - x1, y2 - y1
            label           = int(box.cls[0].item())
            prob            = float(box.conf[0].item())
            detections.append((x, y, w, h, label, prob))

    conn.sendall(struct.pack("<i", len(detections)))
    for x, y, w, h, label, prob in detections:
        conn.sendall(struct.pack("<ffffif", x, y, w, h, label, prob))


# ---------------------------------------------------------------------------
# Server loop
# ---------------------------------------------------------------------------

server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server.bind(("0.0.0.0", args.port))
server.listen(1)

print(f"[*] PyTorch benchmark server listening on port {args.port} ...")
logging.info(f"Listening on port {args.port}")

frame_id = 0
process  = psutil.Process()

try:
    while True:
        conn, addr = server.accept()
        print(f"[+] Client connected: {addr}")
        logging.info(f"Client connected: {addr}")

        try:
            while True:
                size_data = recvall(conn, 4)
                if not size_data:
                    break
                size = struct.unpack("<I", size_data)[0]

                jpg_data = recvall(conn, size)
                if not jpg_data:
                    break

                frame = cv2.imdecode(
                    np.frombuffer(jpg_data, dtype=np.uint8),
                    cv2.IMREAD_COLOR
                )
                if frame is None:
                    continue

                frame_id += 1

                t0      = time.perf_counter()
                results = model(frame, verbose=False)
                latency = time.perf_counter() - t0

                fps    = 1.0 / latency if latency > 0 else 0
                cpu    = psutil.cpu_percent(interval=None)
                ram_mb = process.memory_info().rss / (1024 * 1024)

                logging.info(
                    f"Frame:{frame_id:05d} | "
                    f"Latency:{latency:.4f}s | "
                    f"FPS:{fps:6.2f} | "
                    f"CPU:{cpu:5.1f}% | "
                    f"RAM:{ram_mb:7.2f}MB"
                )

                send_detections(conn, results)

        except (ConnectionResetError, BrokenPipeError) as e:
            print(f"[!] Client disconnected: {e}")
            logging.warning(f"Client disconnected: {e}")
        finally:
            conn.close()

except KeyboardInterrupt:
    print("\n[*] Shutting down.")
    logging.info(f"Session ended – total frames processed: {frame_id}")
finally:
    server.close()