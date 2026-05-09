from fastapi import FastAPI, WebSocket
import requests
import asyncio
from datetime import datetime

app = FastAPI()

CAMERA_IP = "192.168.0.121"
USERNAME = "admin"
PASSWORD = "admin"

URL = (
    f"http://{CAMERA_IP}/cgi-bin/param.cgi"
    f"?userName={USERNAME}"
    f"&password={PASSWORD}"
    f"&action=get"
    f"&type=areaTemperature"
    f"&AreaID=0"
)

# -------------------------
# CGI PARSER
# -------------------------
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
    r = requests.get(URL, timeout=5)
    r.raise_for_status()

    areas_raw = parse_response(r.text)

    return {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "areas": [
            {
                "id": a.get("id"),
                "max": a.get("maxTemperature"),
                "min": a.get("minTemperature"),
                "avg": a.get("aveTemperature"),
                "maxPoint": {
                    "x": a.get("maxTemperatureX"),
                    "y": a.get("maxTemperatureY"),
                },
                "minPoint": {
                    "x": a.get("minTemperatureX"),
                    "y": a.get("minTemperatureY"),
                },
            }
            for a in areas_raw
        ],
    }

# -------------------------
# WEBSOCKET
# -------------------------
@app.websocket("/ws/thermal")
async def ws_thermal(ws: WebSocket):
    print("WS connection attempt")
    await ws.accept()
    print("WS accepted")

    loop = asyncio.get_running_loop()

    try:
        while True:
            data = await loop.run_in_executor(None, collect_temperature)
            await ws.send_json(data)
            await asyncio.sleep(1)

    except Exception as e:
        print("WebSocket error:", e)


@app.get("/health")
def health():
    return {"status": "ok"}
