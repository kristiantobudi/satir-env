import requests
import hashlib
import xml.etree.ElementTree as ET
import os
import base64

CAMERA_IP = "192.168.0.121"
URL = f"http://{CAMERA_IP}/action/WEB_JsonAjax"

USERNAME = "admin"
PASSWORD = "admin"
METHOD = "POST"
URI = "active/base/onvif"

headers = {
    "Content-Type": "application/x-www-form-urlencoded",
    "User-Agent": "Mozilla/5.0",
    "Accept": "*/*",
}

def sha256_hex(s):
    return hashlib.sha256(s.encode()).hexdigest()

# ===============================
# STEP 1 — REQUEST DIGEST CHALLENGE
# ===============================
challenge_xml = """<?xml version="1.0" encoding="UTF-8"?>
<CommandHead Command="11027">
    <Parameters Version="1">
        <DigestAuthentication OperatorType="1"/>
    </Parameters>
</CommandHead>
"""

r1 = requests.post(URL, data=challenge_xml, headers=headers, timeout=5)
print("STEP1 RESPONSE:\n", r1.text)

token = r1.headers.get("token")
if not token:
    raise Exception("❌ token header missing")

root = ET.fromstring(r1.text)
digest = root.find(".//DigestAuthentication")

nonce = digest.attrib["Nonce"]
realm = digest.attrib["Realm"]
qop = digest.attrib.get("Qop", "auth")
algorithm = digest.attrib.get("Algorithm", "SHA-256")

nc = "0000001"
cnonce = base64.b64encode(os.urandom(16)).decode()

# ===============================
# DIGEST CALCULATION (CORRECT)
# ===============================
HA1 = sha256_hex(f"{USERNAME}:{realm}:{PASSWORD}")
HA2 = sha256_hex(f"{METHOD}:{URI}")

response = sha256_hex(
    f"{HA1}:{nonce}:{nc}:{cnonce}:{qop}:{HA2}"
)

print("HA1:", HA1)
print("HA2:", HA2)
print("RESPONSE:", response)
print("Token:", token)

# ===============================
# STEP 2 — LOGIN
# ===============================
login_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<CommandHead Command="11027">
    <Parameters Version="1">
        <DigestAuthentication
            OperatorType="2"
            User="{USERNAME}"
            Realm="{realm}"
            Nonce="{nonce}"
            Uri="{URI}"
            Qop="{qop}"
            Nc="{nc}"
            Cnonce="{cnonce}"
            Response="{response}"
        />
    </Parameters>
</CommandHead>
"""

headers["token"] = token

r2 = requests.post(URL, data=login_xml, headers=headers, timeout=5)
print("\nSTEP2 RESPONSE:\n", r2.text)

root2 = ET.fromstring(r2.text)
result = root2.find(".//Result")

if result is not None and result.attrib.get("Code") == "0":
    session = root2.find(".//DigestAuthentication").attrib.get("SessionId")
    print("✅ LOGIN SUCCESS")
    print("SESSION ID:", session)
else:
    print("❌ LOGIN FAILED")
