"""기상청 호출 실패 시 캐시 폴백을 서버·네트워크 없이 확인한다.  사용: python scripts/verify/fallback.py"""
import sqlite3
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import requests
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # 레포 루트 (자기 위치 기준)
import backend.main as m

m.DB_PATH = Path(tempfile.mkdtemp()) / "test.db"  # 실제 backend/weather_logs.db 오염 방지
m.init_db()


def rows():
    with sqlite3.connect(m.DB_PATH) as c:
        return c.execute("SELECT COUNT(*) FROM weather_logs").fetchone()[0]


def fake_403(*_):  # raise_for_status 가 던지는 것과 같은 예외, 메시지에 키가 든 URL 포함
    raise requests.HTTPError("403 Client Error: Forbidden for url: https://x/?serviceKey=SECRETKEY")


def fake_ok(operation, base, n):
    now = datetime.now(m.KST)
    if operation == "getUltraSrtNcst":
        return [{"category": c, "obsrValue": v} for c, v in [("T1H", "7.5"), ("REH", "60"), ("WSD", "2"), ("PTY", "0")]]
    return [{"fcstDate": now.strftime("%Y%m%d"), "fcstTime": now.strftime("%H00"), "category": c, "fcstValue": v}
            for c, v in [("TMP", "7"), ("SKY", "1")]]


# (a) 캐시 없음 → 502, 키 미노출
m.kma_items = fake_403
try:
    m.api_weather()
    raise AssertionError("502 가 나야 함")
except HTTPException as e:
    assert e.status_code == 502 and "SECRETKEY" not in e.detail, e.detail
assert rows() == 0

# (b) 정상 1회 → 적재·캐시, 이후 실패 → 캐시 반환·[캐시] 표시·적재 안 함
m.kma_items = fake_ok
ok = m.api_weather()
assert ok.temperature == 7.5 and not ok.source.startswith("[캐시]") and rows() == 1
m.kma_items = fake_403
cached = m.api_weather()
assert cached.source.startswith("[캐시]") and "SECRETKEY" not in cached.source, cached.source
assert cached.temperature == ok.temperature and rows() == 1, rows()
assert not m.last_ok.source.startswith("[캐시]")  # 캐시 원본은 표시로 오염되지 않음

print("OK  fallback: 캐시 없음 502 / 캐시 반환 + [캐시] 표시 / 폴백 미적재")
print("cached source:", cached.source)
