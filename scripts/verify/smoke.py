"""실행 중인 서버의 주요 경로를 확인한다.  사용: python scripts/verify/smoke.py [base_url]"""
import json
import sys
from urllib.request import urlopen

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"


def get(path):
    with urlopen(BASE + path, timeout=10) as r:
        return r.status, r.headers.get("content-type", ""), r.read()


status, ctype, _ = get("/")
assert status == 200 and "text/html" in ctype, ("/", status, ctype)
status, ctype, _ = get("/images/sky.jpg")
assert status == 200 and ctype == "image/jpeg", ("sky.jpg", status, ctype)

before = json.loads(get("/api/weather/logs?limit=1")[2])
weather = json.loads(get("/api/weather")[2])
after = json.loads(get("/api/weather/logs?limit=1")[2])
assert after and after[0]["temperature"] == weather["temperature"], after
assert not before or after[0]["id"] > before[0]["id"], (before, after)

print("OK  /  /images/sky.jpg  /api/weather  /api/weather/logs")
print("latest log:", after[0])
