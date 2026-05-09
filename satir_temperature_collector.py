import requests
from datetime import datetime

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

    result = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "areas": []
    }

    for a in areas_raw:
        result["areas"].append({
            "id": a.get("id"),
            "max": a.get("maxTemperature"),
            "min": a.get("minTemperature"),
            "avg": a.get("aveTemperature"),
            "maxPoint": {
                "x": a.get("maxTemperatureX"),
                "y": a.get("maxTemperatureY")
            },
            "minPoint": {
                "x": a.get("minTemperatureX"),
                "y": a.get("minTemperatureY")
            }
        })

    return result


if __name__ == "__main__":
    import json
    print(json.dumps(collect_temperature(), indent=2))
