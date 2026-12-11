"""myAISky — AI Weather & Agent Monitoring Dashboard

실행 (프로젝트 루트에서):  run.bat   또는   uvicorn backend.main:app --reload
"""
import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BACKEND_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BACKEND_DIR.parent / "frontend"
DB_PATH = BACKEND_DIR / "weather_logs.db"

# 인증키는 프로젝트 루트 .env(git 제외)의 KMA_SERVICE_KEY 또는 환경변수에서 읽는다.
ENV_FILE = BACKEND_DIR.parent / ".env"
if ENV_FILE.exists():
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

# 기상청 단기예보 조회서비스. 격자 nx=60, ny=127 = 서울 중구.
# ponytail: 단일 격자 고정, 지역 선택이 필요해지면 nx/ny 쿼리 파라미터로 받을 것
KMA_URL = "https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0"
NX, NY, CITY = 60, 127, "서울"
KST = timezone(timedelta(hours=9))

PTY_CODES = {1: "비", 2: "비/눈", 3: "눈", 5: "빗방울", 6: "빗방울/눈날림", 7: "눈날림"}
SKY_CODES = {1: "맑음", 3: "구름많음", 4: "흐림"}


class Weather(BaseModel):
    city: str
    temperature: float
    humidity: int
    wind_speed: float
    condition: str
    hourly_temps: list[float]
    fetched_at: str
    source: str


class WeatherLog(BaseModel):
    id: int
    temperature: float
    condition: str
    timestamp: str


# ---------- SQLite ----------
def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS weather_logs (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                temperature REAL    NOT NULL,
                condition   TEXT    NOT NULL,
                timestamp   TEXT    NOT NULL
            )""")


def save_log(w: Weather) -> int:
    # 값은 항상 ? 바인딩으로 넣는다 (SQL 인젝션 방지)
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO weather_logs (temperature, condition, timestamp) VALUES (?, ?, ?)",
            (w.temperature, w.condition, w.fetched_at),
        )
        return cur.lastrowid


def read_logs(limit: int) -> list[WeatherLog]:
    with db() as conn:
        rows = conn.execute(
            "SELECT id, temperature, condition, timestamp FROM weather_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [WeatherLog(**dict(r)) for r in rows]


# ---------- 기상 데이터 ----------
class KmaError(Exception):
    pass


def kma_items(operation: str, base: datetime, rows: int) -> list[dict]:
    key = os.environ.get("KMA_SERVICE_KEY")
    if not key:
        raise KmaError(".env에 KMA_SERVICE_KEY가 없습니다")
    resp = requests.get(f"{KMA_URL}/{operation}", timeout=10, params={
        "serviceKey": key, "pageNo": 1, "numOfRows": rows, "dataType": "JSON",
        "base_date": base.strftime("%Y%m%d"), "base_time": base.strftime("%H%M"), "nx": NX, "ny": NY,
    })
    resp.raise_for_status()
    try:  # 키 오류 등은 dataType=JSON이어도 XML로 온다
        res = resp.json()["response"]
    except ValueError:
        raise KmaError(f"기상청 응답을 해석하지 못했습니다: {resp.text[:200]}")
    if res["header"]["resultCode"] != "00":
        raise KmaError(f"기상청 오류 {res['header']['resultCode']}: {res['header']['resultMsg']}")
    return res["body"]["items"]["item"]


def fetch_current_weather() -> Weather:
    """기상청 초단기실황(현재값) + 단기예보(하늘상태·오늘 시간별 기온)를 합친다."""
    now = datetime.now(KST)
    # 초단기실황: 매시 정각 발표, 40분 이후 조회 가능
    ncst_base = (now - timedelta(minutes=40)).replace(minute=0)
    ncst = {i["category"]: float(i["obsrValue"]) for i in kma_items("getUltraSrtNcst", ncst_base, 20)}
    # 단기예보: 전날 23시 발표분에 오늘 00~23시가 모두 들어 있다
    yesterday_23 = (now - timedelta(days=1)).replace(hour=23, minute=0)
    today = now.strftime("%Y%m%d")
    fcst = [i for i in kma_items("getVilageFcst", yesterday_23, 1000) if i["fcstDate"] == today]
    hourly = [float(i["fcstValue"]) for i in sorted(fcst, key=lambda i: i["fcstTime"]) if i["category"] == "TMP"]
    sky_now = next(int(i["fcstValue"]) for i in fcst
                   if i["category"] == "SKY" and i["fcstTime"] == now.strftime("%H00"))

    pty = int(ncst["PTY"])
    return Weather(
        city=CITY,
        temperature=ncst["T1H"],
        humidity=int(ncst["REH"]),
        wind_speed=round(ncst["WSD"] * 3.6, 1),  # m/s → km/h (화면 단위 유지)
        condition=PTY_CODES.get(pty) or SKY_CODES.get(sky_now, f"SKY {sky_now}"),
        hourly_temps=hourly,
        fetched_at=now.strftime("%Y-%m-%d %H:%M:%S"),
        source=(f"Korea Meteorological Administration (KMA) 초단기실황 {ncst_base:%m-%d %H:%M} 발표(현재값) + "
                f"단기예보 {yesterday_23:%m-%d %H:%M} 발표(하늘상태·시간별 기온)"),
    )


# ---------- API ----------
init_db()
log = logging.getLogger("uvicorn.error")  # uvicorn 콘솔에 그대로 찍힌다


def scheduled_fetch() -> None:
    """10분 주기 서버 측 적재. /api/weather 와 같은 경로(성공 시 적재·캐시 갱신, 실패 시 적재 안 함)."""
    try:
        w = api_weather()
        log.info("스케줄 적재: %s %s°C%s", w.condition, w.temperature,
                 " (캐시 폴백, 미적재)" if w.source.startswith("[캐시]") else "")
    except HTTPException as e:
        log.warning("스케줄 적재 실패: %s", e.detail)
    except Exception:  # 잡 밖으로 새지 않게 (DB 오류 등)
        log.exception("스케줄 적재 중 예외")


def make_scheduler() -> BackgroundScheduler:
    s = BackgroundScheduler()
    s.add_job(scheduled_fetch, "interval", minutes=10, next_run_time=datetime.now(),
              max_instances=1, coalesce=True, id="kma_fetch")
    return s


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # lifespan 은 실제 앱 워커에서만 돈다(--reload 감시 프로세스는 앱을 띄우지 않음) → 잡 중복 없음
    s = make_scheduler()
    s.start()
    log.info("스케줄러 시작: 기상청 적재 10분 주기")
    yield
    s.shutdown(wait=False)


app = FastAPI(title="myAISky", lifespan=lifespan)

# 마지막으로 성공한 응답. 기상청 호출 실패 시 이 값을 [캐시] 표시해 돌려준다.
# ponytail: 인메모리 1건 — 재시작하면 사라지고, 오래된 캐시도 기간 제한 없이 반환한다.
#           기간 제한이 필요하면 fetched_at 과 현재 시각 차로 거르고, 재시작 후에도 필요하면 weather_logs 최신 행에서 복원할 것
last_ok: Weather | None = None
app.mount("/images", StaticFiles(directory=FRONTEND_DIR / "images"), name="images")


@app.get("/")
def index():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/weather", response_model=Weather)
def api_weather():
    """현재 날씨를 가져오고 weather_logs 테이블에 한 줄 적재한다.
    실패하면 마지막 성공 응답을 [캐시] 표시해 돌려주고(적재 안 함), 캐시도 없으면 502."""
    global last_ok
    try:
        w = fetch_current_weather()
    except KmaError as e:
        detail = f"날씨 데이터를 가져오지 못했습니다: {e}"
    except requests.RequestException as e:  # 403 등 raise_for_status 포함. 메시지에 serviceKey가 든 URL이 있어 예외 종류만 노출
        detail = f"기상청 API 연결 실패 ({type(e).__name__})"
    except (KeyError, StopIteration, ValueError) as e:
        detail = f"기상청 응답 항목이 없거나 형식이 다릅니다 ({type(e).__name__})"
    else:
        save_log(w)
        last_ok = w
        return w
    log.warning("기상청 호출 실패: %s (캐시 %s)", detail, "반환" if last_ok else "없음 → 502")
    if last_ok is None:
        raise HTTPException(502, detail)
    return last_ok.model_copy(update={
        "source": f"[캐시] 기상청 연결 실패, {last_ok.fetched_at[11:16]} 데이터 | {last_ok.source}"})


@app.get("/api/weather/logs", response_model=list[WeatherLog])
def api_weather_logs(limit: int = Query(20, ge=1, le=500)):
    """적재된 기상 로그를 최신순으로 조회한다."""
    return read_logs(limit)
