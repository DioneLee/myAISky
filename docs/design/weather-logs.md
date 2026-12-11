# 기상 데이터 적재 흐름

```mermaid
flowchart LR
    B[브라우저 대시보드<br/>frontend/index.html] -- "GET / , /images/*" --> M[backend/main.py]
    B -- "GET /api/weather<br/>(동기화 버튼·10분 주기)" --> M
    M -- "getUltraSrtNcst<br/>(현재-40분 정시 발표)" --> N[(기상청 초단기실황<br/>T1H·REH·WSD·PTY)]
    M -- "getVilageFcst<br/>(전날 23시 발표)" --> V[(기상청 단기예보<br/>오늘 TMP·SKY)]
    N & V -- 실패 --> E[502 + 원인 메시지<br/>인증키 미노출]
    N & V -- 성공 --> C["상태 = PTY(강수) 우선, 없으면 SKY"]
    C --> S["INSERT weather_logs<br/>(temperature, condition, timestamp)"]
    S --> R[Weather JSON 응답]
    B -- "GET /api/weather/logs?limit=N" --> Q["SELECT … ORDER BY id DESC LIMIT ?"]
    Q --> L[WeatherLog 목록 JSON]
```

- 인증키: 루트 `.env`의 `KMA_SERVICE_KEY` (git 제외)
- 격자: nx=60, ny=127 (서울 중구), 풍속은 m/s → km/h 변환
- DB 파일: `backend/weather_logs.db` (서버 기동 시 테이블 자동 생성, git 제외)
- 테이블: `weather_logs(id INTEGER PK AUTOINCREMENT, temperature REAL, condition TEXT, timestamp TEXT)`
- 모든 값은 `?` 바인딩으로 넣는다.
