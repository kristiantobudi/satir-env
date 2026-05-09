from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import cv2
import threading
import time
import requests
from datetime import datetime, timezone
from typing import Dict, Optional
from ultralytics import YOLO
from contextlib import asynccontextmanager

# ======================
# MODELS
# ======================
class RegisterCameraRequest(BaseModel):
    cameraId: str
    rtsp: str

class InferRequest(BaseModel):
    cameraId: str
    cubicleId: str
    thermalUrl: str

# ======================
# CAMERA MANAGER
# ======================
class CameraStream:
    def __init__(self, camera_id: str, rtsp_url: str):
        self.camera_id = camera_id
        self.rtsp_url = rtsp_url
        self.frame = None
        self.lock = threading.Lock()
        self.running = False
        self.thread: Optional[threading.Thread] = None

    def start(self):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._worker, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join(timeout=1.0)

    def _worker(self):
        cap = cv2.VideoCapture(self.rtsp_url, cv2.CAP_FFMPEG)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        
        while self.running:
            try:
                if not cap.isOpened():
                    cap.open(self.rtsp_url, cv2.CAP_FFMPEG)
                    time.sleep(1)
                    continue

                ret, frame = cap.read()
                if ret:
                    with self.lock:
                        self.frame = frame
                else:
                    # Connection lost, wait before retry
                    time.sleep(0.1)
            except Exception as e:
                print(f"Error in stream {self.camera_id}: {e}")
                time.sleep(1)
        
        cap.release()

    def get_frame(self):
        with self.lock:
            if self.frame is not None:
                return self.frame.copy()
        return None

class CameraManager:
    def __init__(self):
        self.cameras: Dict[str, CameraStream] = {}

    def register(self, camera_id: str, rtsp_url: str):
        if camera_id in self.cameras:
            return False
        
        stream = CameraStream(camera_id, rtsp_url)
        stream.start()
        self.cameras[camera_id] = stream
        return True

    def get_frame(self, camera_id: str):
        stream = self.cameras.get(camera_id)
        if not stream:
            return None
        return stream.get_frame()

    def stop_all(self):
        for stream in self.cameras.values():
            stream.stop()

# ======================
# GLOBAL STATE
# ======================
camera_manager = CameraManager()
model = YOLO("yolov8n.pt")

# ======================
# LIFESPAN
# ======================
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    yield
    # Shutdown
    camera_manager.stop_all()

app = FastAPI(lifespan=lifespan)

# ======================
# TARGET LOGIC
# ======================
def collect_thermal(url: str) -> str:
    try:
        r = requests.get(url, timeout=3)
        r.raise_for_status()
        return r.text
    except requests.RequestException as e:
        print(f"Thermal error: {e}")
        return ""

@app.post("/camera/register")
def register_camera(payload: RegisterCameraRequest):
    success = camera_manager.register(payload.cameraId, payload.rtsp)
    if not success:
        return {"status": "already_running"}
    return {"status": "started", "cameraId": payload.cameraId}

@app.post("/infer")
def infer(payload: InferRequest):
    frame = camera_manager.get_frame(payload.cameraId)
    if frame is None:
        raise HTTPException(status_code=503, detail="Frame not ready or camera not found")

    h, w, _ = frame.shape

    # TODO: Implement actual inference logic with 'model' if needed
    # results = model(frame) 
    # For now keeping mock logic as per original request
    fire_detections = [
        {
            "type": "fire",
            "bbox": [120, 80, 200, 160],
            "confidence": 0.87
        }
    ]

    thermal_raw = collect_thermal(payload.thermalUrl)

    return {
        "cameraId": payload.cameraId,
        "cubicleId": payload.cubicleId,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "frame": {"width": w, "height": h},
        "fire": {"detections": fire_detections},
        "thermal": {"raw": thermal_raw}
    }
