#!/usr/bin/env python3
"""
Smart Blind Assistant System — main program
---------------------------------------------
Runs on a Raspberry Pi 3B+ with:
  - USB webcam (object detection + OCR text reading)
  - HC-SR04 ultrasonic distance sensor
  - Bluetooth earbuds (audio output via espeak)

Pipeline per loop:
  1. Grab a frame from the webcam.
  2. Every other frame: run object detection (MobileNet-SSD) and OCR.
  3. Measure distance to nearest obstacle (ultrasonic sensor).
  4. Build a short spoken sentence describing what was found.
  5. Speak it (only if it changed since last loop, to avoid repeating).

See README.md for wiring, setup, and model download instructions. 
"""

import os
import time
import threading

import cv2
import RPi.GPIO as GPIO
import pytesseract

# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------

# Ultrasonic sensor GPIO pins (BCM numbering)
TRIG_PIN = 23
ECHO_PIN = 24

# Webcam capture resolution (kept low for Pi 3B+ performance)
FRAME_WIDTH = 320
FRAME_HEIGHT = 240

# Run detection/OCR every Nth frame (lowers CPU load on the Pi)
PROCESS_EVERY_N_FRAMES = 2

# Object detection confidence threshold
CONFIDENCE_THRESHOLD = 0.3

# Max characters spoken at once (espeak gets slow/garbled on long strings)
MAX_SPEECH_CHARS = 50

# Delay between main loop iterations (seconds)
LOOP_DELAY = 0.5

# Model file paths (relative to this script, see models/ folder)
MODEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "models")
PROTOTXT_PATH = os.path.join(MODEL_DIR, "MobileNetSSD_deploy.prototxt")
CAFFEMODEL_PATH = os.path.join(MODEL_DIR, "MobileNetSSD_deploy.caffemodel")
CLASSES_PATH = os.path.join(MODEL_DIR, "coco.names")

# Ultrasonic sensor timeout (seconds) — prevents infinite loop if sensor
# is disconnected or gives a bad reading
ECHO_TIMEOUT = 0.04  # ~ HC-SR04 max range round trip time, with margin


# --------------------------------------------------------------------------
# GPIO setup
# --------------------------------------------------------------------------

def setup_gpio():
    GPIO.setmode(GPIO.BCM)
    GPIO.setup(TRIG_PIN, GPIO.OUT)
    GPIO.setup(ECHO_PIN, GPIO.IN)
    GPIO.output(TRIG_PIN, False)
    time.sleep(0.5)  # let the sensor settle


# --------------------------------------------------------------------------
# Webcam
# --------------------------------------------------------------------------

def initialize_webcam():
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("Cannot open webcam")
        return None
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
    return cap


# --------------------------------------------------------------------------
# Distance measurement (HC-SR04 ultrasonic sensor)
# --------------------------------------------------------------------------

def measure_distance():
    """Returns distance in cm, or None if the sensor timed out / gave no reading."""
    GPIO.output(TRIG_PIN, False)
    time.sleep(0.05)

    GPIO.output(TRIG_PIN, True)
    time.sleep(0.00001)
    GPIO.output(TRIG_PIN, False)

    timeout_start = time.time()
    pulse_start = timeout_start
    while GPIO.input(ECHO_PIN) == 0:
        pulse_start = time.time()
        if pulse_start - timeout_start > ECHO_TIMEOUT:
            return None

    pulse_end = pulse_start
    while GPIO.input(ECHO_PIN) == 1:
        pulse_end = time.time()
        if pulse_end - pulse_start > ECHO_TIMEOUT:
            return None

    pulse_duration = pulse_end - pulse_start
    distance = pulse_duration * 17150  # speed of sound conversion (cm)
    return round(distance, 2)


# --------------------------------------------------------------------------
# Text-to-speech (espeak over Bluetooth earbuds)
# --------------------------------------------------------------------------

def speak(text):
    if len(text) > MAX_SPEECH_CHARS:
        text = text[:MAX_SPEECH_CHARS]
    # Escape single quotes so they don't break out of the shell command
    safe_text = text.replace("'", "")
    os.system(f"espeak '{safe_text}'")


# --------------------------------------------------------------------------
# OCR (text reading)
# --------------------------------------------------------------------------

def read_text(frame):
    try:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        text = pytesseract.image_to_string(gray, config="--psm 6")
        text = " ".join(text.split())
        return text if text else None
    except Exception as e:
        print(f"OCR error: {e}")
        return None


# --------------------------------------------------------------------------
# Object detection (MobileNet-SSD)
# --------------------------------------------------------------------------

def load_model():
    net = cv2.dnn.readNetFromCaffe(PROTOTXT_PATH, CAFFEMODEL_PATH)
    with open(CLASSES_PATH, "r") as f:
        classes = [line.strip() for line in f.readlines()]
    return net, classes


def detect_objects(frame, net, classes):
    height, width, _ = frame.shape
    blob = cv2.dnn.blobFromImage(
        frame, 0.007843, (300, 300), (127.5, 127.5, 127.5), False
    )
    net.setInput(blob)
    detections = net.forward()

    detected_objects = []
    for i in range(detections.shape[2]):
        confidence = detections[0, 0, i, 2]
        if confidence > CONFIDENCE_THRESHOLD:
            class_id = int(detections[0, 0, i, 1]) - 1
            if 0 <= class_id < len(classes):
                label = classes[class_id]
                x = detections[0, 0, i, 3] * width
                if x < width / 3:
                    direction = "left"
                elif x > 2 * width / 3:
                    direction = "right"
                else:
                    direction = "center"
                detected_objects.append((label, direction))
    return detected_objects


# --------------------------------------------------------------------------
# Speech sentence builder
# --------------------------------------------------------------------------

def build_speech(text, objects, distance):
    distance_str = f"{distance:.2f} centimeters" if distance is not None else "unknown distance"

    if text and len(text.strip()) > 0:
        return f"Text detected: {text} at {distance_str}."

    if objects:
        speech = "Detected: "
        for obj, direction in objects[:2]:
            speech += f"a {obj} to the {direction}, "
        speech += f"at {distance_str}."
        return speech

    return f"No objects or text detected. Nearest obstacle is {distance_str} away."


# --------------------------------------------------------------------------
# Main loop
# --------------------------------------------------------------------------

def main():
    setup_gpio()
    cap = initialize_webcam()
    net, classes = load_model()

    last_speech = ""
    frame_count = 0

    try:
        while True:
            if cap is None or not cap.isOpened():
                print("Webcam unavailable, retrying in 5 seconds...")
                cap = initialize_webcam()
                time.sleep(5)
                continue

            ret, frame = cap.read()
            if not ret:
                print("Failed to grab frame, retrying...")
                cap.release()
                cap = initialize_webcam()
                time.sleep(1)
                continue

            objects = []
            text = None
            if frame_count % PROCESS_EVERY_N_FRAMES == 0:
                objects = detect_objects(frame, net, classes)
                text = read_text(frame)
            frame_count += 1

            distance = measure_distance()
            speech = build_speech(text, objects, distance)

            if speech != last_speech:
                print(f"Speaking: {speech}")
                threading.Thread(target=speak, args=(speech,), daemon=True).start()
                last_speech = speech

            time.sleep(LOOP_DELAY)

    except KeyboardInterrupt:
        print("Program terminated by user")
    finally:
        if cap is not None:
            cap.release()
        GPIO.cleanup()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
