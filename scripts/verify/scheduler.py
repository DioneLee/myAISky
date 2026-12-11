"""서버 측 10분 주기 적재 잡을 서버·네트워크 없이 확인한다.  사용: python scripts/verify/scheduler.py"""
import sqlite3
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # 레포 루트 (자기 위치 기준)
import backend.main as m

m.DB_PATH = Path(tempfile.mkdtemp()) / "test.db"  # 실제 backend/weather_logs.db 오염 방지
m.init_db()


def rows():
    with sqlite3.connect(m.DB_PATH) as c:
        return c.execute("SELECT COUNT(*) FROM weather_logs").fetchone()[0]


def fake_403(*_):
    raise requests.HTTPError("403 Client Error: Forbidden")


def fake_ok(operation, base, n):
    now = datetime.now(m.KST)
    if operation == "getUltraSrtNcst":
        return [{"category": c, "obsrValue": v} for c, v in [("T1H", "7.5"), ("REH", "60"), ("WSD", "2"), ("PTY", "0")]]
    return [{"fcstDate": now.strftime("%Y%m%d"), "fcstTime": now.strftime("%H00"), "category": c, "fcstValue": v}
            for c, v in [("TMP", "7"), ("SKY", "1")]]


# (b-1) 캐시 없이 실패 → 잡은 예외 없이 끝나고 적재 없음
m.kma_items = fake_403
m.scheduled_fetch()
assert rows() == 0

# (a) 정상 1회 → 행 +1
m.kma_items = fake_ok
m.scheduled_fetch()
assert rows() == 1, rows()

# (b-2) 캐시 있는 상태에서 실패 → 예외 없음, 폴백은 적재 안 함
m.kma_items = fake_403
m.scheduled_fetch()
assert rows() == 1, rows()

# (c) 스케줄러: 잡 1개, 600초 간격
m.kma_items = fake_ok
s = m.make_scheduler()
s.start()
jobs = s.get_jobs()
s.shutdown()
assert len(jobs) == 1 and jobs[0].trigger.interval.total_seconds() == 600, jobs
assert jobs[0].max_instances == 1 and jobs[0].coalesce, jobs[0]

print("OK  scheduler: 잡 적재 +1 / 실패 시 예외 없음·미적재 / 잡 1개 600s")
