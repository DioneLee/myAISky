# 기상 데이터 적재 흐름

```mermaid
flowchart LR
    B[브라우저 대시보드<br/>frontend/index.html] -- "GET / , /images/*" --> M[backend/main.py]
    B -- "GET /api/weather<br/>(동기화 버튼·10분 주기)" --> M
    SC["APScheduler BackgroundScheduler<br/>(lifespan 시작, 기동 직후 1회 + 10분 주기<br/>max_instances=1, coalesce)"] -- "scheduled_fetch → api_weather()<br/>502 는 log.warning 만" --> M
    M -- "getUltraSrtNcst<br/>(현재-40분 정시 발표)" --> N[(기상청 초단기실황<br/>T1H·REH·WSD·PTY)]
    M -- "getVilageFcst<br/>(전날 23시 발표)" --> V[(기상청 단기예보<br/>오늘 TMP·SKY)]
    N & V -- "실패<br/>(KmaError·403 등 HTTP 에러·타임아웃·파싱 오류)" --> F{"마지막 성공 응답<br/>(인메모리 캐시) 있음?"}
    F -- 없음 --> E[502 + 원인 메시지<br/>인증키 미노출]
    F -- 있음 --> K["캐시 반환<br/>source 앞에 '[캐시] 기상청 연결 실패, HH:MM 데이터'<br/>DB 적재 안 함"]
    F -. "logging.warning (키 제외)" .-> W[서버 콘솔]
    N & V -- 성공 --> C["상태 = PTY(강수) 우선, 없으면 SKY"]
    C --> S["INSERT weather_logs<br/>(temperature, condition, timestamp)"]
    S --> U[캐시 갱신]
    U --> R[Weather JSON 응답]
    B -- "GET /api/weather/logs?limit=N" --> Q["SELECT … ORDER BY id DESC LIMIT ?"]
    Q --> L[WeatherLog 목록 JSON]
```

- 인증키: 루트 `.env`의 `KMA_SERVICE_KEY` (git 제외)
- 격자: nx=60, ny=127 (서울 중구), 풍속은 m/s → km/h 변환
- DB 파일: `backend/weather_logs.db` (서버 기동 시 테이블 자동 생성, git 제외)
- 테이블: `weather_logs(id INTEGER PK AUTOINCREMENT, temperature REAL, condition TEXT, timestamp TEXT)`
- 모든 값은 `?` 바인딩으로 넣는다.
- 캐시: 마지막 성공 응답 1건을 메모리에만 둔다. 재시작 시 사라지고 기간 제한은 없다. 검증 `scripts/verify/fallback.py`
- 스케줄러: 서버 측 10분 주기 적재(검증 `scripts/verify/scheduler.py`). 대시보드가 열려 있으면 브라우저 10분 주기 호출로도 행이 추가로 쌓인다(알려진 동작).
