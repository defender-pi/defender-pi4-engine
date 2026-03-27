# Compute & Calculate Utilities

Distance and angle computation utilities for the DEFENDER targeting system.

---

## 📋 Overview

This folder contains computational utilities for:
- **Distance Estimation** - From bounding box size
- **Angle Calculation** - Pan/Tilt angles from frame center
- **Target Tracking** - Object persistence across frames
- **Coordinate Transformation** - Camera to servo coordinate system

---

## 📁 Contents

```
compute_calculate/
├── compute.py           # Main computation module
└── model.ncnn.param     # Reference NCNN model parameters
```

---

## 🎯 Key Functions

### Distance Estimation

**Theory:**
```
Distance = (Known_Width × Focal_Length) / Bounding_Box_Width

Where:
  Known_Width = Real-world object width (meters)
  Focal_Length = Camera focal length (pixels)
  Bounding_Box_Width = Detection width in pixels
```

**Implementation:**

```python
def estimate_distance(bbox_width, object_class, focal_length=600.0):
    """
    Estimate distance to object from bounding box width
    
    Args:
        bbox_width: Width of bounding box in pixels
        object_class: 0=Buffalo, 1=Elephant, 2=Rhino, 3=Zebra
        focal_length: Camera focal length in pixels (calibrate per camera)
    
    Returns:
        distance_meters: Estimated distance in meters
    """
    
    REAL_WIDTHS = {
        0: 2.5,   # Buffalo  (~2.5m shoulder width)
        1: 3.0,   # Elephant (~3.0m body width)
        2: 1.8,   # Rhino    (~1.8m body width)
        3: 1.4,   # Zebra    (~1.4m body width)
    }
    
    real_width = REAL_WIDTHS.get(object_class, 2.0)
    distance = (real_width * focal_length) / bbox_width
    return distance
```

**Calibration:**
```python
# Calibrate focal length for your camera:
# 1. Place object at known distance (e.g., 5m)
# 2. Measure bounding box width in pixels
# 3. Calculate: focal_length = (distance × bbox_width) / real_width

# Example:
# Object: Buffalo at 5m, real width 2.5m, bbox width = 300px
focal_length = (5.0 * 300) / 2.5  # = 600 pixels (typical for Pi Cam V2)
```

---

### Angle Calculation

**Pan Angle (X-Axis):**
```python
def calculate_pan_angle(bbox_x_center, frame_width, hfov=62.2):
    """
    Calculate pan angle from bounding box X position
    
    Args:
        bbox_x_center: X center of bounding box (pixels)
        frame_width: Frame width (pixels, usually 640)
        hfov: Horizontal field of view (degrees)
    
    Returns:
        pan_angle: Pan angle in degrees (0-180, 90=center)
    """
    
    # Pixels from frame center
    pixels_from_center = bbox_x_center - (frame_width / 2)
    
    # Degrees per pixel
    degrees_per_pixel = hfov / frame_width
    
    # Calculate angle from center (±degrees)
    angle_from_center = pixels_from_center * degrees_per_pixel
    
    # Convert to servo angle (0-180, 90=center)
    pan_angle = 90 + angle_from_center
    
    # Clamp to valid range
    return max(0, min(180, pan_angle))
```

**Tilt Angle (Y-Axis):**
```python
def calculate_tilt_angle(bbox_y_center, frame_height, vfov=48.8):
    """
    Calculate tilt angle from bounding box Y position
    
    Args:
        bbox_y_center: Y center of bounding box (pixels)
        frame_height: Frame height (pixels, usually 480)
        vfov: Vertical field of view (degrees)
    
    Returns:
        tilt_angle: Tilt angle in degrees (45-135, 90=level)
    """
    
    # Pixels from frame center
    pixels_from_center = bbox_y_center - (frame_height / 2)
    
    # Degrees per pixel
    degrees_per_pixel = vfov / frame_height
    
    # Calculate angle from center (±degrees)
    # Note: Y increases downward, so negate for intuitive tilt
    angle_from_center = -pixels_from_center * degrees_per_pixel
    
    # Convert to servo angle (45-135, 90=level)
    tilt_angle = 90 + angle_from_center
    
    # Clamp to valid range
    return max(45, min(135, tilt_angle))
```

---

### Targeting Engine

```python
class TargetingEngine:
    """
    Converts YOLO detections to servo angles
    """
    
    def __init__(self, focal_length=600.0, hfov=62.2, vfov=48.8):
        self.focal_length = focal_length
        self.hfov = hfov
        self.vfov = vfov
        
        # Kalman filter for smoothing
        from filterpy.kalman import KalmanFilter
        self.kf_pan = KalmanFilter(dim_x=2, dim_z=1)
        self.kf_tilt = KalmanFilter(dim_x=2, dim_z=1)
    
    def process_detections(self, detections, frame_width=640, frame_height=480):
        """
        Process YOLO detections and output servo angles
        
        Args:
            detections: List of {x, y, w, h, conf, class_id}
            frame_width: Frame width
            frame_height: Frame height
        
        Returns:
            (pan_angle, tilt_angle, distance, confidence)
        """
        
        if not detections:
            return (90, 90, None, 0)  # Center position
        
        # Select highest confidence detection
        best_detection = max(detections, key=lambda d: d['conf'])
        
        # Calculate angles
        pan = self.calculate_pan_angle(
            best_detection['x'], 
            frame_width, 
            self.hfov
        )
        
        tilt = self.calculate_tilt_angle(
            best_detection['y'], 
            frame_height, 
            self.vfov
        )
        
        # Calculate distance
        distance = self.estimate_distance(
            best_detection['w'],
            best_detection['class_id'],
            self.focal_length
        )
        
        # Apply Kalman filter for smoothing
        pan = self.smooth_angle(pan, self.kf_pan)
        tilt = self.smooth_angle(tilt, self.kf_tilt)
        
        return (pan, tilt, distance, best_detection['conf'])
    
    def smooth_angle(self, angle, kalman_filter):
        """Smooth angle using Kalman filter"""
        kalman_filter.predict()
        kalman_filter.update(angle)
        return kalman_filter.x[0, 0]
```

---

## 📊 Camera Calibration

### For Raspberry Pi Camera V2 (Default)

```python
FRAME_WIDTH = 640
FRAME_HEIGHT = 480
FOCAL_LENGTH = 600.0   # pixels
HFOV = 62.2            # degrees (horizontal)
VFOV = 48.8            # degrees (vertical)
```

### For Other Cameras

```python
# Measure actual FOV:
# Place object at known distance, measure how far it appears in frame

# Or use this formula:
# FOV = 2 × arctan(sensor_width / (2 × focal_length))

# Then recalibrate focal length:
# Place known object, measure bbox size, solve equation
```

---

## 🔄 Tracking (Persistent Tracks)

```python
class SimpleTracker:
    """
    Maintain object tracks across frames
    """
    
    def __init__(self, max_age=30):
        self.tracks = {}
        self.max_age = max_age
        self.next_id = 0
    
    def update(self, detections):
        """
        Update tracks with new detections
        
        Returns:
            list of (track_id, pan, tilt, distance)
        """
        
        # Match detections to existing tracks
        for det in detections:
            matched = False
            
            for track_id, track in self.tracks.items():
                # Simple distance metric
                dist = ((track['x'] - det['x'])**2 + 
                       (track['y'] - det['y'])**2) ** 0.5
                
                if dist < 50:  # pixels
                    # Update track
                    track['x'] = det['x']
                    track['y'] = det['y']
                    track['age'] = 0
                    matched = True
                    break
            
            if not matched:
                # Create new track
                self.tracks[self.next_id] = {
                    'x': det['x'],
                    'y': det['y'],
                    'age': 0
                }
                self.next_id += 1
        
        # Age out old tracks
        dead_tracks = []
        for track_id, track in self.tracks.items():
            track['age'] += 1
            if track['age'] > self.max_age:
                dead_tracks.append(track_id)
        
        for track_id in dead_tracks:
            del self.tracks[track_id]
        
        return list(self.tracks.items())
```

---

## 🚀 Integration Example

```python
from compute import TargetingEngine, SimpleTracker
import socket

# Initialize
engine = TargetingEngine()
tracker = SimpleTracker()

# In main loop
while True:
    # Get detections from YOLO
    detections = yolo_model(frame)  # [{x, y, w, h, conf, class}]
    
    # Track detections
    tracks = tracker.update(detections)
    
    # Select best track (furthest/highest confidence)
    if tracks:
        best_track = max(tracks, key=lambda t: t[1]['conf'])
        track_detection = best_track[1]
        
        # Calculate angles
        pan, tilt, distance, conf = engine.process_detections(
            [track_detection], 
            640, 480
        )
        
        print(f"Pan: {pan}°, Tilt: {tilt}°, Distance: {distance:.1f}m")
        
        # Send to ESP32
        message = struct.pack('<HHB', int(pan), int(tilt), 1)
        esp32_socket.sendto(message, (ESP32_IP, 5005))
```

---

## 🐛 Troubleshooting

### Angles are Inverted
- Check camera orientation (upside down?)
- Verify FOV parameters match actual camera
- Recalibrate focal length

### Distance is Way Off
- Common issue: Adjust REAL_WIDTHS for your target animals
- Place object at known distance and verify bbox width
- Recalculate focal length

### Jerky Servo Movement
- Use Kalman filter (increases latency ~20ms)
- Increase smoothing factor
- Reduce detection frequency

---

## 📈 Performance Optimization

```python
# Caching calculations
class OptimizedCompute:
    def __init__(self):
        # Pre-calculate lookup tables
        self.pan_lookup = {}
        self.tilt_lookup = {}
        
        for x in range(640):
            self.pan_lookup[x] = self.calculate_pan_angle(x, 640)
        
        for y in range(480):
            self.tilt_lookup[y] = self.calculate_tilt_angle(y, 480)
    
    def fast_pan(self, x):
        return self.pan_lookup.get(x, 90)
    
    def fast_tilt(self, y):
        return self.tilt_lookup.get(y, 90)
```

---

## 📚 References

- **Pinhole Camera Model:** https://en.wikipedia.org/wiki/Pinhole_camera_model
- **Kalman Filter:** https://filterpy.readthedocs.io/
- **Object Tracking:** https://docs.opencv.org/4.x/d7/df3/group__tracking.html

---

**Last Updated:** March 2026 | **Status:** Production Ready ✅
