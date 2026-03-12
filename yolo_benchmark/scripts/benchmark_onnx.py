"""
benchmark_onnx.py  -  YOLO ONNX inference server.

Same socket protocol as defender live-cam.py / benchmark_pytorch.py.

Usage:
    python benchmark_onnx.py --model v11nano
    python benchmark_onnx.py --model v26nano --port 8888 --log logs/onnx_v26.log
"""

import argparse
import logging
import socket
import struct
import sys
import time

import cv2
import numpy as np
import onnxruntime as ort
import psutil

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from config import log_system_info, setup_logger

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

parser = argparse.ArgumentParser(
    description="YOLO ONNX benchmark server",
    formatter_class=argparse.ArgumentDefaultsHelpFormatter,
)
parser.add_argument("--model",      choices=["v11nano", "v26nano"], required=True)
parser.add_argument("--port",       type=int, default=8888)
parser.add_argument("--log",        default="logs/onnx.log")
parser.add_argument("--input-size", type=int, default=640,
                    help="Square input resolution expected by the ONNX model")
parser.add_argument("--conf",       type=float, default=0.25,
                    help="Confidence threshold for detections")
args = parser.parse_args()

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

setup_logger(args.log)
log_system_info(args.model, "ONNX")

# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

model_path = f"models/{args.model}/model.onnx"
logging.info(f"Loading model: {model_path}")

session    = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
input_name = session.get_inputs()[0].name

# Auto-detect input size from the model (avoids shape mismatch errors)
model_shape = session.get_inputs()[0].shape  # [1, 3, H, W]
if isinstance(model_shape[2], int) and model_shape[2] > 0:
    input_size = model_shape[2]
    logging.info(f"Auto-detected input size: {input_size}x{input_size}")
else:
    input_size = args.input_size
    logging.info(f"Using --input-size: {input_size}x{input_size}")

print(f"[*] Model input size: {input_size}x{input_size}")

# ---------------------------------------------------------------------------
# Socket helpers
# ---------------------------------------------------------------------------

def recvall(sock, n):
    data = bytearray()
    while len(data) < n:
        packet = sock.recv(n - len(data))
        if not packet:
            return None
        data.extend(packet)
    return bytes(data)


def parse_yolo_output(output, orig_w, orig_h, conf_thresh):
    """
    Parse raw YOLO ONNX output into detections.
    Output shape: [1, 4+num_classes, num_anchors]
    Returns list of (x, y, w, h, label, prob) scaled to original frame size.
    """
    detections = []
    pred = output[0]  # shape: [1, channels, anchors]

    if pred.ndim == 3:
        pred = pred[0]  # [channels, anchors]

    # channels = 4 (box) + num_classes
    num_anchors = pred.shape[1] if pred.ndim == 2 else pred.shape[0]

    # Transpose to [anchors, channels]
    if pred.shape[0] < pred.shape[1]:
        pred = pred.T

    scale_x = orig_w / input_size
    scale_y = orig_h / input_size

    for row in pred:
        box   = row[:4]
        scores = row[4:]
        label  = int(np.argmax(scores))
        prob   = float(scores[label])

        if prob < conf_thresh:
            continue

        cx, cy, w, h = box
        x = (cx - w / 2) * scale_x
        y = (cy - h / 2) * scale_y
        w = w * scale_x
        h = h * scale_y

        detections.append((x, y, w, h, label, prob))

    return detections


def send_detections(conn, detections):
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

print(f"[*] ONNX benchmark server listening on port {args.port} ...")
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

                orig_h, orig_w = frame.shape[:2]
                frame_id += 1

                # Pre-process
                img = cv2.resize(frame, (input_size, input_size))
                img = img.transpose(2, 0, 1)[np.newaxis].astype(np.float32) / 255.0

                t0     = time.perf_counter()
                output = session.run(None, {input_name: img})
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

                detections = parse_yolo_output(output, orig_w, orig_h, args.conf)
                send_detections(conn, detections)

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