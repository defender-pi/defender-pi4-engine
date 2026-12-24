# # import socket
# # import struct
# # import cv2
# # import numpy as np
# # import time

# # # --- SETTINGS ---
# # PI_IP = '100.122.74.118'
# # PORT = 8888

# # # FIXED: Match the Python Target Size to your new 640x640 Custom Model!
# # TARGET_SIZE = 224

# # print(f"Connecting to Pi ({PI_IP})...")

# # try:
# #     client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
# #     client_socket.connect((PI_IP, PORT))
# #     print("Connected!")
# # except Exception as e:
# #     print(f"Connection Failed: {e}")
# #     exit()

# # cap = cv2.VideoCapture(0)

# # # FIXED: Let the physical camera hardware warm up
# # time.sleep(1.0) 

# # prev_frame_time = 0
# # new_frame_time = 0

# # # FIXED: Helper function to prevent socket buffer splitting
# # def recvall(sock, n):
# #     data = bytearray()
# #     while len(data) < n:
# #         packet = sock.recv(n - len(data))
# #         if not packet:
# #             return None
# #         data.extend(packet)
# #     return bytes(data)

# # try:
# #     while True:
# #         ret, frame = cap.read()
        
# #         # FIXED: Prevent crash if camera drops a frame
# #         if not ret or frame is None: 
# #             continue
        
# #         start_time = time.time()

# #         frame_resized = cv2.resize(frame, (TARGET_SIZE, TARGET_SIZE))
# #         _, img_encoded = cv2.imencode('.jpg', frame_resized, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
# #         data = img_encoded.tobytes()

# #         # FIXED: Use '<I' to force Little-Endian, 4-byte unsigned int
# #         client_socket.sendall(struct.pack("<I", len(data)) + data) 

# #         # Receive Object Count safely using recvall
# #         count_data = recvall(client_socket, 4)
# #         if not count_data: break
        
# #         # FIXED: Use '<i' to explicitly unpack a Little-Endian integer
# #         obj_count = struct.unpack("<i", count_data)[0]

# #         # Failsafe: Catch network corruption before it allocates huge memory
# #         if obj_count < 0 or obj_count > 1000:
# #             print(f"Network glitch: Invalid object count {obj_count}. Skipping frame.")
# #             continue

# #         if obj_count > 0:
# #             bytes_needed = obj_count * 24
# #             det_data = recvall(client_socket, bytes_needed)
# #             if not det_data: break

# #             for i in range(obj_count):
# #                 chunk = det_data[i*24 : (i+1)*24]
                
# #                 # FIXED: '<ffffif' enforces exactly 24 bytes, preventing C-struct padding
# #                 x, y, w, h, label, prob = struct.unpack("<ffffif", chunk)
                
# #                 # Draw Box
# #                 cv2.rectangle(frame_resized, (int(x), int(y)), (int(x+w), int(y+h)), (0, 255, 0), 2)

# #         end_time = time.time()
# #         latency_ms = (end_time - start_time) * 1000 
        
# #         new_frame_time = time.time()
# #         if (new_frame_time - prev_frame_time) > 0:
# #             fps = 1 / (new_frame_time - prev_frame_time)
# #         else:
# #             fps = 0
# #         prev_frame_time = new_frame_time

# #         cv2.rectangle(frame_resized, (0, 0), (160, 40), (0, 0, 0), -1)
# #         cv2.putText(frame_resized, f"FPS: {int(fps)}", (10, 20), 
# #                     cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
                    
# #         cv2.putText(frame_resized, f"Lat: {int(latency_ms)}ms", (10, 35), 
# #                     cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)

# #         cv2.imshow("Defender AI Feed", frame_resized)
# #         if cv2.waitKey(1) & 0xFF == ord('q'):
# #             break

# # finally:
# #     client_socket.close()
# #     cap.release()
# #     cv2.destroyAllWindows()


# # import socket
# # import struct
# # import cv2
# # import numpy as np
# # import time

# # # --- NETWORK CONFIGURATION ---
# # # Use Tailscale IP for secure remote access. 
# # # Swap to 192.168.137.113 if you are testing on the same local Wi-Fi.
# # PI_IP = '100.122.74.118'
# # PORT = 8888

# # # --- INFERENCE CONFIGURATION ---
# # # Locked to 224 to perfectly sync with your web dashboard's drawing logic
# # # and to keep network bandwidth ultra-low.
# # TARGET_SIZE = 224 

# # # Syncing classes and BGR colors for the local cv2 display
# # CLASS_NAMES = {0: "Buffalo", 1: "Elephant", 2: "Rhino", 3: "Zebra"}
# # COLORS = [(255, 255, 0), (0, 69, 255), (0, 215, 255), (0, 255, 0)] # BGR format

# # def recvall(sock, n):
# #     """Safely pulls exact byte counts from the TCP stream to prevent buffer splitting."""
# #     data = bytearray()
# #     while len(data) < n:
# #         packet = sock.recv(n - len(data))
# #         if not packet:
# #             return None
# #         data.extend(packet)
# #     return bytes(data)

# # def connect_to_pi():
# #     """Hacker-style persistent connection loop. Never dies on a network drop."""
# #     while True:
# #         try:
# #             print(f"[*] Attempting to connect to DEFENDER Pi ({PI_IP}:{PORT})...")
# #             client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
# #             # Set a timeout so it doesn't hang forever on dead networks
# #             client.settimeout(5.0) 
# #             client.connect((PI_IP, PORT))
# #             client.settimeout(None) # Remove timeout for the live stream
# #             print("[+] Connected to Pi Engine!")
# #             return client
# #         except Exception as e:
# #             print(f"[-] Connection failed ({e}). Retrying in 3 seconds...")
# #             time.sleep(3)

# # # --- HARDWARE SETUP ---
# # cap = cv2.VideoCapture(0)
# # time.sleep(1.0) # Hardware warmup

# # # --- MAIN SURVIVAL LOOP ---
# # while True:
# #     client_socket = connect_to_pi()
# #     prev_frame_time = 0

# #     try:
# #         while True:
# #             ret, frame = cap.read()
# #             if not ret or frame is None: 
# #                 continue
            
# #             start_time = time.time()

# #             # 1. Compress and Prepare Frame
# #             frame_resized = cv2.resize(frame, (TARGET_SIZE, TARGET_SIZE))
# #             _, img_encoded = cv2.imencode('.jpg', frame_resized, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
# #             data = img_encoded.tobytes()

# #             # 2. Push Frame to Pi (Little-Endian, 4-byte unsigned int)
# #             client_socket.sendall(struct.pack("<I", len(data)) + data) 

# #             # 3. Pull Telemetry Count
# #             count_data = recvall(client_socket, 4)
# #             if not count_data: 
# #                 print("[!] Pi disconnected. Dropping back to reconnect loop.")
# #                 break # Breaks inner loop, triggers reconnect
            
# #             obj_count = struct.unpack("<i", count_data)[0]

# #             # Failsafe against corrupted network packets
# #             if obj_count < 0 or obj_count > 1000:
# #                 print(f"[!] Network glitch: Invalid count {obj_count}. Skipping frame.")
# #                 continue

# #             # 4. Pull Bounding Boxes
# #             if obj_count > 0:
# #                 bytes_needed = obj_count * 24
# #                 det_data = recvall(client_socket, bytes_needed)
# #                 if not det_data: break

# #                 for i in range(obj_count):
# #                     chunk = det_data[i*24 : (i+1)*24]
                    
# #                     # '<ffffif' enforces exactly 24 bytes, preventing C-struct padding mismatches
# #                     x, y, w, h, label_idx, prob = struct.unpack("<ffffif", chunk)
                    
# #                     # 5. Draw Local Diagnostics
# #                     color = COLORS[label_idx % len(COLORS)]
# #                     label_text = f"{CLASS_NAMES.get(label_idx, 'Unknown')} {int(prob*100)}%"
                    
# #                     cv2.rectangle(frame_resized, (int(x), int(y)), (int(x+w), int(y+h)), color, 2)
# #                     cv2.putText(frame_resized, label_text, (int(x), int(y)-5), 
# #                                 cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1)

# #             # --- HUD & DIAGNOSTICS ---
# #             end_time = time.time()
# #             latency_ms = (end_time - start_time) * 1000 
            
# #             new_frame_time = time.time()
# #             fps = 1 / (new_frame_time - prev_frame_time) if (new_frame_time - prev_frame_time) > 0 else 0
# #             prev_frame_time = new_frame_time

# #             cv2.rectangle(frame_resized, (0, 0), (160, 40), (0, 0, 0), -1)
# #             cv2.putText(frame_resized, f"FPS: {int(fps)}", (10, 20), 
# #                         cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
# #             cv2.putText(frame_resized, f"Lat: {int(latency_ms)}ms", (10, 35), 
# #                         cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)

# #             cv2.imshow("DEFENDER Local Feed", frame_resized)
            
# #             # Press 'q' to completely exit the program
# #             if cv2.waitKey(1) & 0xFF == ord('q'):
# #                 cap.release()
# #                 client_socket.close()
# #                 cv2.destroyAllWindows()
# #                 exit()

# #     except (ConnectionResetError, BrokenPipeError, struct.error) as e:
# #         print(f"[!] Stream interrupted: {e}")
# #         client_socket.close()
# #         # Loop restarts, automatically triggering connect_to_pi() again


import argparse
import socket
import struct
import cv2
import numpy as np
import time

# --- CLI ARGUMENT PARSING ---
parser = argparse.ArgumentParser(description="DEFENDER Edge Camera Client")
parser.add_argument('--wsl', action='store_true', help="Route traffic to WSL (127.0.0.1) instead of the Pi")
parser.add_argument('--ip', type=str, help="Manually override the target IP address")
args = parser.parse_args()

# --- NETWORK CONFIGURATION ---
PORT = 8888
TAILSCALE_IP = '100.122.74.118'
LOCAL_FALLBACK_IP = '127.0.0.1'

# Determine the target IP based on the flags provided
if args.ip:
    TARGET_IP = args.ip
    print(f"[*] ENGINE MODE: Custom IP Override -> {TARGET_IP}:{PORT}")
elif args.wsl:
    TARGET_IP = LOCAL_FALLBACK_IP
    print(f"[*] ENGINE MODE: WSL Local Testing -> {TARGET_IP}:{PORT}")
else:
    TARGET_IP = TAILSCALE_IP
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
    """Retry the primary target, then the local fallback when configured."""
    while True:
        candidates = [TARGET_IP]
        if TARGET_IP == TAILSCALE_IP:
            candidates.append(LOCAL_FALLBACK_IP)

        for target_ip in candidates:
            client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                print(f"[*] Attempting to connect to DEFENDER Engine ({target_ip}:{PORT})...")
                client.settimeout(5.0)
                client.connect((target_ip, PORT))
                client.settimeout(None)
                print(f"[+] Connected to Inference Engine ({target_ip}:{PORT})!")
                return client
            except OSError as e:
                client.close()
                print(f"[-] Connection to {target_ip} failed ({e}).")

        print("[!] No target available. Retrying in 3 seconds...")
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
            ret, frame = cap.read()
            
            if not ret or frame is None: 
                continue

            frame = cv2.flip(frame, 1)
            start_time = time.time()

            # 1. Compress and Prepare Frame
            frame_resized = cv2.resize(frame, (TARGET_SIZE, TARGET_SIZE))
            _, img_encoded = cv2.imencode('.jpg', frame_resized, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            data = img_encoded.tobytes()

            # 2. Push Frame to Engine
            client_socket.sendall(struct.pack("<I", len(data)) + data) 

            # 3. Pull Telemetry Count
            count_data = recvall(client_socket, 4)
            if not count_data: 
                print("[!] Engine disconnected. Dropping back to reconnect loop.")
                break 
            
            obj_count = struct.unpack("<i", count_data)[0]

            if obj_count < 0 or obj_count > 1000:
                print(f"[!] Network glitch: Invalid count {obj_count}. Skipping frame.")
                continue

            # 4. Pull Bounding Boxes
            if obj_count > 0:
                bytes_needed = obj_count * 24
                det_data = recvall(client_socket, bytes_needed)
                if not det_data: break

                for i in range(obj_count):
                    chunk = det_data[i*24 : (i+1)*24]
                    x, y, w, h, label_idx, prob = struct.unpack("<ffffif", chunk)
                    
                    # 5. Draw Local Diagnostics
                    color = COLORS[label_idx % len(COLORS)]
                    label_text = f"{CLASS_NAMES.get(label_idx, 'Unknown')} {int(prob*100)}%"
                    
                    cv2.rectangle(frame_resized, (int(x), int(y)), (int(x+w), int(y+h)), color, 2)
                    cv2.putText(frame_resized, label_text, (int(x), int(y)-5), 
                                cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1)

            # --- HUD & DIAGNOSTICS ---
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
                cap.release()
                client_socket.close()
                cv2.destroyAllWindows()
                exit()

    except (ConnectionResetError, BrokenPipeError, struct.error) as e:
        print(f"[!] Stream interrupted: {e}")
        client_socket.close()

