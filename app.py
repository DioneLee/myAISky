"""myAISky — AI Weather & Agent Monitoring Dashboard (1교시 미니 백엔드)

실행:  uvicorn app:app --reload --host 0.0.0.0 --port 8000
"""
from datetime import datetime
from pathlib import Path

import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent

# 서울 시청 좌표. 기상청 단기예보 API는 서비스키 발급이 필요해서 초안은 키 없는 Open-Meteo 공공 데이터를 쓴다.
# ponytail: 단일 지점 고정, 지역 선택이 필요해지면 lat/lon 쿼리 파라미터로 받을 것
LAT, LON, CITY = 37.5665, 126.9780, "서울"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

# WMO 날씨 코드 → 한국어 상태
WEATHER_CODES = {
    0: "맑음", 1: "대체로 맑음", 2: "구름 조금", 3: "흐림",
    45: "안개", 48: "서리 안개",
    51: "약한 이슬비", 53: "이슬비", 55: "강한 이슬비",
    61: "약한 비", 63: "비", 65: "강한 비",
    71: "약한 눈", 73: "눈", 75: "강한 눈", 77: "싸락눈",
    80: "소나기", 81: "강한 소나기", 82: "폭우",
    85: "눈 소나기", 86: "강한 눈 소나기",
    95: "뇌우", 96: "우박 동반 뇌우", 99: "강한 우박 뇌우",
}


class Weather(BaseModel):
    city: str
    temperature: float
    humidity: int
    wind_speed: float
    condition: str
    hourly_temps: list[float]
    fetched_at: str


def fetch_current_weather() -> Weather:
    """Open-Meteo에서 현재 기온·상태와 오늘 시간별 기온을 가져온다."""
    resp = requests.get(OPEN_METEO_URL, timeout=5, params={
        "latitude": LAT, "longitude": LON, "timezone": "Asia/Seoul", "forecast_days": 1,
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
        "hourly": "temperature_2m",
    })
    resp.raise_for_status()
    data = resp.json()
    cur = data["current"]
    return Weather(
        city=CITY,
        temperature=cur["temperature_2m"],
        humidity=cur["relative_humidity_2m"],
        wind_speed=cur["wind_speed_10m"],
        condition=WEATHER_CODES.get(cur["weather_code"], f"코드 {cur['weather_code']}"),
        hourly_temps=data["hourly"]["temperature_2m"],
        fetched_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )


app = FastAPI(title="myAISky")
app.mount("/images", StaticFiles(directory=BASE_DIR / "images"), name="images")


@app.get("/api/weather", response_model=Weather)
def api_weather():
    try:
        return fetch_current_weather()
    except requests.RequestException as e:
        raise HTTPException(502, f"날씨 데이터를 가져오지 못했습니다: {e}")


@app.get("/", response_class=HTMLResponse)
def index():
    return DASHBOARD_HTML


DASHBOARD_HTML = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>myAISky</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500;12..96,700&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
<link href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css" rel="stylesheet">
<style>
  :root {
    --cream: #F8F5EE; --mist: #E8E1D2; --ink: #26303A; --muted: #6B7280;
    --sky: #4A7FA7; --dusk: #D9895B; --charcoal: #1E2227; --term: #C9D1D9; --ok: #7FB77E;
    --display: "Bricolage Grotesque", "Pretendard", sans-serif;
    --body: "Pretendard", system-ui, sans-serif;
    --mono: "JetBrains Mono", ui-monospace, monospace;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; min-height: 100vh; padding: 40px 16px; color: var(--ink); font-family: var(--body);
    background: #9DB8CC url('/images/sky.jpg') no-repeat;
    background-size: cover; background-position: center; background-attachment: fixed;
  }
  .wrap {
    max-width: 1180px; margin: 0 auto; padding: 32px; border-radius: 24px;
    background: rgba(248, 245, 238, 0.94);
    box-shadow: 0 24px 60px rgba(20, 40, 60, 0.22), 0 2px 6px rgba(20, 40, 60, 0.08);
  }
  header { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; flex-wrap: wrap; margin-bottom: 28px; }
  h1 { font-family: var(--display); font-weight: 700; font-size: clamp(2.2rem, 5vw, 3.4rem); letter-spacing: -0.03em; margin: 0; line-height: 1; }
  h1 span { color: var(--sky); }
  .subtitle { margin: 8px 0 0; color: var(--muted); font-size: 0.95rem; letter-spacing: 0.02em; }
  .badge {
    display: inline-flex; align-items: center; gap: 8px; padding: 8px 14px; border-radius: 999px;
    background: var(--charcoal); color: #fff; font-family: var(--mono); font-size: 0.8rem;
  }
  .badge i { width: 8px; height: 8px; border-radius: 50%; background: var(--ok); animation: pulse 2s infinite; }
  @keyframes pulse { 50% { opacity: 0.3; } }

  .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 14px; margin-bottom: 20px; }
  .card { background: #fff; border: 1px solid var(--mist); border-radius: 16px; padding: 18px 20px; }
  .stat small { display: block; color: var(--muted); font-size: 0.8rem; margin-bottom: 6px; }
  .stat b { font-family: var(--display); font-size: 1.9rem; font-weight: 500; letter-spacing: -0.02em; }
  .stat b em { font-style: normal; font-size: 1rem; color: var(--muted); margin-left: 2px; }

  .main { display: grid; grid-template-columns: 1.4fr 1fr; gap: 20px; margin-bottom: 20px; }
  @media (max-width: 860px) { .main { grid-template-columns: 1fr; } .wrap { padding: 20px; } }
  h2 { font-size: 1rem; font-weight: 600; margin: 0 0 4px; }
  .hint { color: var(--muted); font-size: 0.85rem; margin: 0 0 16px; }
  .analysis { font-size: 1.05rem; line-height: 1.6; margin: 0 0 18px; }
  .horizon { width: 100%; height: 180px; display: block; }
  .axis { display: flex; justify-content: space-between; font-family: var(--mono); font-size: 0.72rem; color: var(--muted); margin-top: 6px; }

  .logs { background: var(--charcoal); color: var(--term); border-radius: 16px; padding: 20px; display: flex; flex-direction: column; min-height: 360px; }
  .logs h2 { color: #fff; }
  .logs .hint { color: #8B949E; }
  #log { flex: 1; overflow-y: auto; max-height: 340px; font-family: var(--mono); font-size: 0.8rem; line-height: 1.7; margin: 0; padding: 0; list-style: none; }
  #log time { color: #6E7681; margin-right: 8px; }
  #log .info { color: #79C0FF; } #log .ok { color: var(--ok); } #log .err { color: #FF7B72; }

  .controls { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 16px; }
  .controls .btns { display: flex; gap: 10px; flex-wrap: wrap; }
  button {
    font: 600 0.9rem var(--body); padding: 11px 20px; border-radius: 12px; border: 0; cursor: pointer;
    background: var(--sky); color: #fff; transition: transform .15s, background .15s;
  }
  button.secondary { background: var(--cream); color: var(--ink); border: 1px solid var(--mist); }
  button:hover { transform: translateY(-1px); }
  button:disabled { opacity: 0.5; cursor: wait; transform: none; }
  button:focus-visible { outline: 3px solid var(--dusk); outline-offset: 2px; }
  @media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>my<span>AI</span>Sky</h1>
      <p class="subtitle">AI Weather &amp; Agent Monitoring Dashboard</p>
    </div>
    <span class="badge"><i></i>24/7 Sandbox Active</span>
  </header>

  <section class="stats" aria-label="현재 기상 요약">
    <div class="card stat"><small>현재 기온</small><b id="s-temp">--<em>°C</em></b></div>
    <div class="card stat"><small>날씨 상태</small><b id="s-cond">--</b></div>
    <div class="card stat"><small>습도</small><b id="s-hum">--<em>%</em></b></div>
    <div class="card stat"><small>풍속</small><b id="s-wind">--<em>km/h</em></b></div>
  </section>

  <section class="main">
    <div class="card">
      <h2>실시간 기상 분석</h2>
      <p class="hint" id="where">데이터를 불러오는 중…</p>
      <p class="analysis" id="analysis">—</p>
      <h2>오늘의 온도 트렌드</h2>
      <p class="hint" id="range">시간별 기온 (00시–23시)</p>
      <svg class="horizon" id="chart" viewBox="0 0 600 180" preserveAspectRatio="none" role="img" aria-label="시간별 기온 그래프"></svg>
      <div class="axis"><span>00시</span><span>06시</span><span>12시</span><span>18시</span><span>23시</span></div>
    </div>
    <div class="logs">
      <h2>AI 에이전트 실시간 로그</h2>
      <p class="hint">동기화와 리포트 생성 기록이 여기에 쌓입니다.</p>
      <ul id="log" aria-live="polite"></ul>
    </div>
  </section>

  <section class="card controls" aria-label="Manual Control Panel">
    <div>
      <h2>Manual Control Panel</h2>
      <p class="hint" id="synced" style="margin:0">마지막 동기화: -</p>
    </div>
    <div class="btns">
      <button id="btn-sync">데이터 동기화</button>
      <button id="btn-report" class="secondary">리포트 생성</button>
    </div>
  </section>
</div>

<script>
const $ = id => document.getElementById(id);
let weather = null;

function log(msg, level = 'info') {
  const li = document.createElement('li');
  const t = new Date().toLocaleTimeString('ko-KR', { hour12: false });
  li.innerHTML = `<time>${t}</time><span class="${level}"></span>`;
  li.querySelector('span').textContent = msg;
  $('log').prepend(li);
}

function drawChart(temps) {
  const min = Math.min(...temps) - 1, max = Math.max(...temps) + 1;
  const x = i => (i / (temps.length - 1)) * 600;
  const y = v => 170 - ((v - min) / (max - min)) * 160;
  const line = temps.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
  const nowIdx = new Date().getHours();
  $('chart').innerHTML = `
    <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#D9895B" stop-opacity=".45"/>
      <stop offset="1" stop-color="#4A7FA7" stop-opacity=".05"/></linearGradient></defs>
    <polygon points="0,180 ${line} 600,180" fill="url(#g)"/>
    <polyline points="${line}" fill="none" stroke="#26303A" stroke-width="2" vector-effect="non-scaling-stroke"/>
    <line x1="${x(nowIdx)}" x2="${x(nowIdx)}" y1="0" y2="180" stroke="#D9895B" stroke-dasharray="4 4" vector-effect="non-scaling-stroke"/>`;
  $('range').textContent = `시간별 기온 · 최저 ${Math.min(...temps)}°C / 최고 ${Math.max(...temps)}°C`;
}

function analyze(w) {
  const t = w.temperature;
  const feel = t <= 0 ? '영하권 추위입니다. 두꺼운 외투가 필요해요.'
    : t < 10 ? '쌀쌀한 날씨입니다. 겉옷을 챙기세요.'
    : t < 20 ? '선선해서 활동하기 좋은 날씨입니다.'
    : t < 28 ? '따뜻한 날씨입니다.' : '무더운 날씨입니다. 수분 보충에 신경 쓰세요.';
  const wind = w.wind_speed >= 30 ? ' 바람이 강하니 주의하세요.' : '';
  return `지금 ${w.city}은(는) ${w.condition}, ${t}°C입니다. ${feel}${wind}`;
}

async function sync() {
  $('btn-sync').disabled = true;
  log('기상 데이터 동기화 요청 → /api/weather');
  try {
    const res = await fetch('/api/weather');
    const body = await res.json();
    if (!res.ok) throw new Error(body.detail || res.status);
    weather = body;
    $('s-temp').innerHTML = `${body.temperature}<em>°C</em>`;
    $('s-cond').textContent = body.condition;
    $('s-hum').innerHTML = `${body.humidity}<em>%</em>`;
    $('s-wind').innerHTML = `${body.wind_speed}<em>km/h</em>`;
    $('where').textContent = `${body.city} · Open-Meteo 공공 기상 데이터`;
    $('analysis').textContent = analyze(body);
    $('synced').textContent = `마지막 동기화: ${body.fetched_at}`;
    drawChart(body.hourly_temps);
    log(`동기화 완료: ${body.condition}, ${body.temperature}°C`, 'ok');
  } catch (e) {
    log(`동기화 실패: ${e.message}. 네트워크를 확인한 뒤 다시 동기화하세요.`, 'err');
  } finally {
    $('btn-sync').disabled = false;
  }
}

$('btn-sync').onclick = sync;
$('btn-report').onclick = () => {
  if (!weather) return log('리포트를 만들 데이터가 없습니다. 먼저 데이터 동기화를 실행하세요.', 'err');
  const t = weather.hourly_temps;
  log(`[리포트] ${weather.fetched_at} ${weather.city} | ${weather.condition} ${weather.temperature}°C | 습도 ${weather.humidity}% | 풍속 ${weather.wind_speed}km/h | 일교차 ${(Math.max(...t) - Math.min(...t)).toFixed(1)}°C`, 'ok');
};

log('에이전트 기동: 샌드박스 모니터링 시작');
sync();
setInterval(sync, 10 * 60 * 1000);
</script>
</body>
</html>
"""
