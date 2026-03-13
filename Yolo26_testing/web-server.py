from flask import Flask, Response, jsonify
import time
import os
import json

app = Flask(__name__)

# --- CONFIGURATION ---
# These must match the paths in your C++ code
IMAGE_PATH = "/dev/shm/stream.jpg"
DATA_PATH = "/dev/shm/data.json"

# --- PART 1: VIDEO STREAMER ---
# Reads the raw JPG from RAM and sends it to the browser
def generate_frames():
    while True:
        if os.path.exists(IMAGE_PATH):
            try:
                with open(IMAGE_PATH, "rb") as f:
                    frame = f.read()
                
                # Standard MJPEG stream format
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
                
                # Limit to 30 FPS to prevent browser lag
                time.sleep(0.033) 
            except:
                # If file is currently being written to, just skip
                pass
        else:
            time.sleep(0.1)

@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

# --- PART 2: DATA API ---
# Sends the coordinates to the browser so JavaScript can draw boxes
@app.route('/data')
def get_data():
    if os.path.exists(DATA_PATH):
        try:
            with open(DATA_PATH, "r") as f:
                # Read the JSON file created by C++
                data = json.load(f)
            return jsonify(data)
        except:
            return jsonify([]) # Return empty list if read fails
    return jsonify([])

# --- PART 3: THE FRONTEND (HTML + JS) ---
@app.route('/')
def index():
    return """
    <html>
    <head>
        <title>Defender AI Security Feed</title>
        <style>
            body { background-color: #111; color: white; font-family: sans-serif; text-align: center; }
            #container { position: relative; display: inline-block; margin-top: 20px; border: 2px solid #444; }
            img { display: block; max-width: 100%; height: auto; }
            canvas { position: absolute; top: 0; left: 0; pointer-events: none; }
            .status { margin-top: 10px; color: #0f0; }
        </style>
    </head>
    <body>
        <h2>Live YOLO Inference</h2>
        <div id="container">
            <img id="stream" src="/video_feed" onload="resizeCanvas()">
            <canvas id="overlay"></canvas>
        </div>
        <div class="status">System Online - Client Side Rendering Active</div>

        <script>
            const img = document.getElementById('stream');
            const canvas = document.getElementById('overlay');
            const ctx = canvas.getContext('2d');
            
            // Standard COCO Labels (Must match your C++ model)
            const labels = ["person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat", "traffic light",
                            "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat", "dog", "horse", "sheep", "cow",
                            "elephant", "bear", "zebra", "giraffe", "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
                            "skis", "snowboard", "sports ball", "kite", "baseball bat", "baseball glove", "skateboard", "surfboard",
                            "tennis racket", "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple",
                            "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch",
                            "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse", "remote", "keyboard", "cell phone",
                            "microwave", "oven", "toaster", "sink", "refrigerator", "book", "clock", "vase", "scissors", "teddy bear",
                            "hair drier", "toothbrush"];

            function resizeCanvas() {
                canvas.width = img.width;
                canvas.height = img.height;
            }

            // Function to fetch data and draw boxes
            async function updateOverlay() {
                try {
                    // 1. Get coordinates from Python/C++
                    let response = await fetch('/data');
                    let boxes = await response.json();

                    // 2. Clear old drawings
                    ctx.clearRect(0, 0, canvas.width, canvas.height);

                    // 3. Draw new boxes
                    ctx.lineWidth = 3;
                    ctx.font = "bold 16px Arial";
                    
                    boxes.forEach(box => {
                        // Calculate scaling (in case browser resized image)
                        // Note: If C++ input is 320x320, we need to scale if displayed size differs
                        let scaleX = canvas.width / 320; 
                        let scaleY = canvas.height / 320;

                        // Draw Box
                        ctx.strokeStyle = "#00FF00"; 
                        ctx.strokeRect(box.x * scaleX, box.y * scaleY, box.w * scaleX, box.h * scaleY);

                        // Draw Label Background
                        let text = labels[box.label] + " " + Math.round(box.prob * 100) + "%";
                        let textWidth = ctx.measureText(text).width;
                        
                        ctx.fillStyle = "#00FF00";
                        ctx.fillRect(box.x * scaleX, (box.y * scaleY) - 20, textWidth + 10, 20);

                        // Draw Label Text
                        ctx.fillStyle = "black";
                        ctx.fillText(text, (box.x * scaleX) + 5, (box.y * scaleY) - 5);
                    });
                } catch (e) { 
                    console.log("Sync error (normal during startup):", e); 
                }
                
                // Repeat as fast as possible
                requestAnimationFrame(updateOverlay);
            }

            // Start the loop
            setInterval(updateOverlay, 60); // Update boxes ~15 times a second
        </script>
    </body>
    </html>
    """

if __name__ == '__main__':
    # '0.0.0.0' allows access from Tailscale or Local Network
    app.run(host='0.0.0.0', port=5000, threaded=True)