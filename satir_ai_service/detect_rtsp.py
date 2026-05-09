import cv2
import time
import json
import asyncio
import threading
import numpy as np
import requests
from datetime import datetime
from fastapi import FastAPI, WebSocket
from ultralytics import YOLO

app = FastAPI()

# =========================
# CONFIG
# =========================
RTSP_URL = "rtsp://admin:admin@192.168.0.121:554/snl/live/2/1"
FRAME_SKIP = 3

CAMERA_IP = "192.168.0.121"
USERNAME = "admin"
PASSWORD = "admin"

THERMAL_URL = (
    f"http://{CAMERA_IP}/cgi-bin/param.cgi"
    f"?userName={USERNAME}"
    f"&password={PASSWORD}"
    f"&action=get"
    f"&type=areaTemperature"
    f"&AreaID=0"
)

# =========================
# GLOBAL STATE (SHARED)
# =========================
fire_state = {
    "timestamp": None,
    "source": "cam2",
    "detections": []
}

# =========================
# LOAD MODEL
# =========================
model = YOLO("yolov8n.pt")
model.to("cpu")

# =========================
# FIRE DETECTION
# =========================
def detect_fire_color(frame):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    lower_fire = np.array([0, 50, 200])
    upper_fire = np.array([35, 255, 255])
    mask = cv2.inRange(hsv, lower_fire, upper_fire)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    boxes = []
    for cnt in contours:
        if cv2.contourArea(cnt) > 800:
            x, y, w, h = cv2.boundingRect(cnt)
            boxes.append([x, y, x+w, y+h])
    return boxes

# =========================
# AI LOOP (BACKGROUND)
# =========================
def fire_detection_loop():
    cap = cv2.VideoCapture(RTSP_URL)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    frame_count = 0

    global fire_state

    while True:
        ret, frame = cap.read()
        if not ret:
            time.sleep(1)
            continue

        frame_count += 1
        if frame_count % FRAME_SKIP != 0:
            continue

        detections = []
        fire_boxes = detect_fire_color(frame)

        for (x1, y1, x2, y2) in fire_boxes:
            detections.append({
                "type": "fire",
                "bbox": [x1, y1, x2, y2],
                "confidence": 0.8
            })

        fire_state = {
            "timestamp": time.time(),
            "source": "cam2",
            "detections": detections
        }

# =========================
# THERMAL
# =========================
def parse_response(text: str):
    areas = []
    current = {}

    for line in text.splitlines():
        if line.startswith("areaID="):
            if current:
                areas.append(current)
            current = {"id": int(line.split("=")[1])}
        elif "=" in line:
            k, v = line.split("=", 1)
            try:
                current[k] = float(v)
            except ValueError:
                current[k] = v

    if current:
        areas.append(current)

    return areas

def collect_temperature():
    r = requests.get(THERMAL_URL, timeout=5)
    r.raise_for_status()

    areas_raw = parse_response(r.text)

    return {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "areas": areas_raw
    }

# =========================
# WEBSOCKETS
# =========================
@app.websocket("/ws/fire")
async def ws_fire(ws: WebSocket):
    await ws.accept()
    try:
        while True:
            await ws.send_json(fire_state)
            await asyncio.sleep(0.5)
    except:
        pass

@app.websocket("/ws/thermal")
async def ws_thermal(ws: WebSocket):
    await ws.accept()
    loop = asyncio.get_running_loop()
    try:
        while True:
            data = await loop.run_in_executor(None, collect_temperature)
            await ws.send_json(data)
            await asyncio.sleep(1)
    except:
        pass

@app.get("/health")
def health():
    return {"status": "ok"}

# =========================
# START BACKGROUND THREAD
# =========================
@app.on_event("startup")
def startup():
    threading.Thread(target=fire_detection_loop, daemon=True).start()
