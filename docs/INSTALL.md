# TruthLens 설치 가이드 (INSTALL)

**기준일: 2026-11-26 · 제품 버전 4.5.0 (`VERSION`) · 라이선스: WDLAB Commercial Software License — Copyright © 2026 WDLAB**

이 문서가 설치·사양·초기 설정·백업의 기준 문서다. `INSTALLATION_GUIDE.md`(구판)와 `docs/manuals/admin_manual.md` 의 사양 표는 이 문서를 따른다.

> **지원 설치 경로는 베어메탈(가상환경 + Node) 한 가지다.** `infra/` 의 Docker Compose·Helm 매니페스트는 기본 비밀값을
> 제거했지만 이 릴리스에서 빌드·기동을 검증하지 않았다 (`docs/RELEASE_SCOPE.md`).

## 1. 하드웨어 사양

| 구분 | 개발·평가 (Ollama) | 운영 (vLLM 권장) |
|---|---|---|
| GPU | NVIDIA **12 GB VRAM** (예: RTX 4070 / 5070) | NVIDIA **24 GB VRAM 이상** (예: RTX 4090, A100) |
| CPU | 8 코어 이상 | 16 코어 이상 |
| RAM | 32 GB 이상 | 64 GB 이상 |
| 스토리지 | 100 GB SSD (모델 30 GB + 업로드) | 500 GB NVMe 이상 (보존기간·처리량에 비례) |
| OS | Ubuntu 22.04 / 24.04 LTS | 동일 |

* GPU 수치는 LLM/VLM 서빙(Ollama: GGUF 양자화 3~8 GB, vLLM: 8~16 GB 이상)과 Whisper·OCR·CLIP 의 합계를 기준으로 한 **운용 기준**이다.
  처리량(동시 분석 수, 초당 프레임)에 대한 성능 측정값은 없다 — 용량 산정은 고객 환경에서 `scripts/run_eval.py` 의 지연 수치로 확인한다.
* 12 GB 환경에서 2026-11-26 실측: 1.6 MB·영상 1건 분석에 약 26초 (`docs/eval/smoke_20261126.md`, 다른 프로세스가 GPU 7.6 GB 사용 중인 상태).

## 2. 소프트웨어 전제

| 항목 | 버전 | 비고 |
|---|---|---|
| Python | 3.12 (3.10 이상) | `python3 -m venv venv` |
| Node.js | 20 LTS 이상 (22 에서 빌드 확인) | 대시보드·게이트웨이 |
| Ollama | 최신 안정판 | 기본 추론 엔진. `INFERENCE_ENGINE=vllm` 으로 vLLM 사용 가능 |
| FFmpeg | 4.4 이상 | 오디오 추출. **GPL 빌드를 제품에 동봉해 재배포하면 GPL 의무 발생** (`THIRD_PARTY_LICENSES.md` §4) |
| PostgreSQL 16 / Redis 7 / MinIO | 선택 | 없으면 파일·인메모리 저장소로 동작(기동 로그에 표시). 게이트웨이(NestJS)를 쓸 때는 PostgreSQL 필수 |
| NVIDIA 드라이버 + CUDA | GPU 에 맞는 버전 | `nvidia-smi` 로 확인 |

필요한 LLM/VLM 모델 (기본 구성 `services/ai-core/config/ollama_models.yaml`):

```bash
ollama pull gemma3:4b        # VLM (시각 분석)        — Gemma Terms of Use
ollama pull gemma3:latest    # LLM
ollama pull qwen2.5:7b       # 한국어 LLM             — Apache-2.0
ollama pull nomic-embed-text # 임베딩
```

모델 라이선스는 `THIRD_PARTY_LICENSES.md` §3.3 을 확인한다. EXAONE(비상업)·MiniCPM-V(미확인)는 판매 구성에 쓰지 않는다.

## 3. 설치

```bash
git clone <저장소> TruthLens && cd TruthLens
python3 -m venv venv
venv/bin/pip install --upgrade pip
venv/bin/pip install -r services/ai-core/requirements.txt

cd services/dashboard && npm ci && npx vite build && cd ../..
# (게이트웨이를 쓸 때) cd services/gateway && npm ci && npx tsc -p tsconfig.json && cd ../..
```

`reportlab` 이 설치되어 있지 않으면 PDF 보고서는 생성되지 않고, 포렌식 보고서 내보내기는 같은 내용의 HTML 문서로 대체된다(응답 헤더에 표시).

## 4. 필수 비밀값·첫 실행 설정 (secure by default)

**기본 계정·기본 비밀번호·기본 서명키는 없다.** 인증은 끌 수 없다.

### 4.1 ai-core

| 변수 | 필수 | 설명 |
|---|---|---|
| `TRUTHLENS_JWT_SECRET` | 권장 | JWT 서명키(32자 이상 무작위). 미설정 시 최초 기동 때 `logs/.jwt_secret`(0600)에 무작위 키를 생성. **32자 미만이거나 `changeme` 류의 값이면 서버가 기동을 거부한다.** |
| `TRUTHLENS_BOOTSTRAP_TOKEN` | 선택 | 첫 관리자 생성용 1회용 토큰(32자 이상). 미설정 시 `logs/.bootstrap_token`(0600)에 생성 |
| `CORS_ORIGINS` | 운영 시 필수 | 대시보드 출처를 쉼표로 나열. `*` 는 무시된다 |
| `UPLOAD_DIR`, `PDF_REPORT_DIR` | 운영 시 권장 | 업로드·보고서 저장 위치 |
| `DATABASE_URL` | 선택 | 미설정 시 PostgreSQL 미사용 (기본 비밀번호 없음) |
| `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` | 선택 | 둘 다 설정해야 MinIO 사용. `minioadmin/minioadmin` 은 거부 |
| `TRUTHLENS_RETENTION_DAYS` 외 | 선택 | 보존기간 — `docs/DATA_RETENTION.md` (기본 30일/365일/1095일) |
| `TRUTHLENS_ALLOW_SELF_REGISTRATION` | 선택 | `1` 이면 자가 가입 허용(역할 ANALYST, ADMIN 불가). 기본 닫힘 |
| `TRUTHLENS_URL_FETCH_ALLOWED_HOSTS` | 선택 | URL 분석 허용 호스트 목록. 사설·루프백 주소는 항상 거부 |
| `TRUTHLENS_HOME` | 선택 | 설치 루트(`logs/`, `config/`, `VERSION` 기준). 컨테이너 등 비표준 배치에서 지정 |

```bash
python3 -c "import secrets;print(secrets.token_urlsafe(48))"   # 서명키 생성 예
```

### 4.2 기동

```bash
export TRUTHLENS_JWT_SECRET=<생성한 값>
export CORS_ORIGINS=https://<대시보드 주소>
./Run-truthlens.sh            # ai-core + 대시보드 (포트 자동 선택, 로그: logs/ai-core.log)
# 또는 수동:
cd services/ai-core && PYTHONPATH=src ../../venv/bin/python -m uvicorn api.server:app --host 0.0.0.0 --port 8000
cd services/dashboard && BACKEND_PORT=8000 FRONTEND_PORT=7001 node serve.mjs
```

### 4.3 첫 관리자 생성

사용자 저장소가 비어 있으면 기동 로그에 부트스트랩 토큰 **파일 경로**가 출력된다(토큰 값은 로그에 남지 않는다).

```bash
TOKEN=$(cat logs/.bootstrap_token)
curl -sS -X POST http://127.0.0.1:8000/auth/register \
  -H "Content-Type: application/json" -H "X-Bootstrap-Token: $TOKEN" \
  -d '{"email":"admin@example.com","password":"<8자 이상>","name":"Administrator"}'
```

* 성공하면 그 계정이 ADMIN 이 되고 토큰 파일은 삭제된다(1회용).
* 이후 계정은 관리자가 `POST /users` 로 만든다. 자가 가입은 기본적으로 닫혀 있다.
* 토큰 없이 `/auth/register` 를 호출하면 403 이다 — 포트에 먼저 접근한 사람이 관리자가 되는 일은 없다.

### 4.4 게이트웨이 (선택)

`JWT_SECRET`(32자 이상, 기본값 없음)과 `DB_PASSWORD` 가 없으면 **기동하지 않는다.** `CORS_ORIGINS` 에 `*` 를 넣으면 기동하지 않는다.

```bash
cd services/gateway
JWT_SECRET=<값> DB_HOST=localhost DB_PORT=5432 DB_USER=truthlens DB_PASSWORD=<값> DB_NAME=truthlens \
AI_CORE_URL=http://localhost:8000 GATEWAY_PORT=7000 node dist/main
```

### 4.5 Docker Compose (미검증)

`infra/.env.example` 을 `infra/.env` 로 복사하고 모든 `CHANGE_ME` 값을 바꾼다. `POSTGRES_PASSWORD`, `MINIO_ROOT_USER`,
`MINIO_ROOT_PASSWORD`, `JWT_SECRET` 이 비어 있으면 `docker compose` 가 오류로 멈춘다(기본값 없음).

## 5. 설치 확인

```bash
curl -s http://127.0.0.1:8000/health            # {"status": "...", "version": "4.5.0", ...}
curl -s http://127.0.0.1:8000/health/models     # 탐지기별 READY / NOT_INSTALLED / NOT_WIRED
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8000/ai/detect/history   # 401 (인증 필수)
```

`/health/models` 에서 `verdict_capable` 이 비어 있거나 VLM 이 `NOT_INSTALLED` 이면 판정은 대부분 "판정 보류"가 된다.

단위 테스트:

```bash
cd services/ai-core && ../../venv/bin/python -m pytest tests -q        # 약 1분, 외부 서비스 불필요
cd services/gateway && npm run test:secure-defaults
cd services/dashboard && node scripts/test-serve-ws.mjs
TLC_WORKERS=4 FORMAL_SKIP_TESTS=1 bash formal/run_all.sh                # TLA+ (Java 21 + tla2tools 필요)
```

## 6. 백업·복구

| 대상 | 위치 | 백업 | 복구 |
|---|---|---|---|
| 사용자·조직·API 키 | `logs/admin_db.json` (게이트웨이 사용 시 PostgreSQL `users`…) | 파일 복사 / `pg_dump` | 서비스 중지 후 파일 복원 / `psql <` |
| 서명키 | `logs/.jwt_secret` 또는 비밀 관리 도구 | **별도 안전 저장소**에 보관 | 복원하지 않으면 기존 토큰이 전부 무효 |
| 분석 이력 | `logs/analysis_history.json` | 파일 복사 | 서비스 중지 후 복원 |
| 감사 로그(해시체인) | `logs/audit/*.jsonl` | 파일 복사(추가 전용) | 복원 후 `GET /audit/verify-chain` 으로 무결성 확인 |
| 업로드 미디어·보고서 | `UPLOAD_DIR`, `PDF_REPORT_DIR`, MinIO 버킷 | `rsync` / `mc mirror` | 동일 |
| 설정 | `services/ai-core/config/*.yaml`, `config/agents_config.yaml` | 파일 복사 | 복원 후 재기동 |
| PostgreSQL (사용 시) | — | `pg_dump -Fc truthlens > truthlens_$(date +%F).dump` | `pg_restore -d truthlens --clean truthlens_YYYY-MM-DD.dump` |

```bash
# 파일 기반 설치의 최소 백업 예 (서비스 중지 상태 권장)
tar czf truthlens-backup-$(date +%F).tgz logs/admin_db.json logs/analysis_history.json logs/audit \
    services/ai-core/config config/agents_config.yaml
```

* 백업본의 미디어는 보존기간 자동 삭제의 대상이 아니다 — 백업 보존기간을 `docs/DATA_RETENTION.md` 정책 이내로 운영한다.
* 복구 절차는 이 릴리스에서 리허설하지 않았다(문서화만). 운영 전 1회 복구 훈련을 권장한다.

## 7. 업그레이드 시 주의 (4.4.x → 4.5.0)

1. 자가 가입이 기본적으로 닫혔다 → 필요하면 `TRUTHLENS_ALLOW_SELF_REGISTRATION=1`.
2. `TRUTHLENS_JWT_SECRET` 이 약하면 기동 거부. 게이트웨이는 `JWT_SECRET`·`DB_PASSWORD` 필수.
3. 보존기간 자동 삭제가 켜진다(기동 약 60분 뒤 첫 실행) → `docs/DATA_RETENTION.md` §4.
4. 릴리스 범위 외 화면이 숨겨지고 해당 API 가 501 → `docs/RELEASE_SCOPE.md`.
5. WebSocket(`/ws/*`)이 인증을 요구한다 → `?token=<JWT>` (대시보드는 반영됨. 자체 클라이언트는 수정 필요).
6. `POST /detect/url` 이 사설·루프백 주소와 80/443/8080/8443 외 포트를 거부한다.
7. `DATABASE_URL`, `MINIO_ROOT_*`, `WDLAB_API_KEY_ADMIN` 의 기본값이 없어졌다 → 사용하려면 명시적으로 설정.
