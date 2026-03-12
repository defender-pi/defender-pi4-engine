import cv2
from ultralytics import YOLO

# Load your friend's trained model
# Ensure 'best.pt' is in the same directory as this script, or provide the full path
model = YOLO("best.pt") 
print(model.names)

# Open the laptop's default camera (index 0)
cap = cv2.VideoCapture(0)

print("Starting DEFENDER live detection feed. Press 'q' to exit.")

while cap.isOpened():
    # Read a frame from the webcam
    success, frame = cap.read()
    if not success:
        print("Error: Could not read frame from camera.")
        break

    # Run YOLO inference on the current frame
    # conf=0.5 filters out weak detections; adjust this based on your lighting/environment
    results = model.predict(source=frame, conf=0.70, show=False)

    # The results object contains the bounding boxes and labels. 
    # .plot() automatically draws them onto the image.
    annotated_frame = results[0].plot()

    # Display the live feed
    cv2.imshow("DEFENDER: Animal Intrusion Prevention System", annotated_frame)

    # Wait for 1 millisecond and check if the 'q' key is pressed to exit
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

# Safely release the camera and close the window when done
cap.release()
cv2.destroyAllWindows()
