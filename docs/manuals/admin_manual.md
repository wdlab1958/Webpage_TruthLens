# TruthLens 관리자 매뉴얼 (Administrator Manual)

**버전:** 2.0
**작성일:** 2026-03-06

---

## 1. 시스템 요구사항

> 2026-11-26: 사양·비밀값·첫 관리자 생성·백업의 기준 문서는 `docs/INSTALL.md` 다. Docker 기반 절차는 이 릴리스에서 검증되지 않았다.

### 최소 사양
| 항목 | 요구 사양 |
|------|----------|
| CPU | 8 코어 이상 |
| RAM | 32GB 이상 |
| GPU | NVIDIA 12GB VRAM (예: RTX 4070/5070) — 개발·평가(Ollama). 기준: `docs/INSTALL.md` §1 |
| 스토리지 | 500GB SSD |
| OS | Ubuntu 22.04 LTS / CentOS 8+ |
| Docker | 24.0+ |
| Docker Compose | 2.20+ |

### 권장 사양 (프로덕션)
| 항목 | 요구 사양 |
|------|----------|
| CPU | 16 코어 |
| RAM | 64GB |
| GPU | NVIDIA 24GB+ VRAM (예: RTX 4090, A100) — 운영(vLLM) |
| 스토리지 | 2TB NVMe SSD |

---

## 2. 설치 및 배포

### 2.1 Docker Compose 배포

```bash
# 레포지토리 클론
git clone <repository-url>
cd TruthLens

# 환경변수 설정
cp .env.example .env
vi .env  # 필요한 값 수정

# 서비스 시작
docker compose up -d

# 상태 확인
docker compose ps
```

### 2.2 개별 서비스 구성

| 서비스 | 포트 | 설명 |
|--------|:----:|------|
| ai-core | 7000 | FastAPI 탐지 엔진 |
| gateway | 3000 | NestJS API 게이트웨이 |
| dashboard | 7001 | React 관리 대시보드 |
| gradio | 7860 | 데모 UI |
| postgres | 5432 | PostgreSQL 데이터베이스 |
| redis | 6379 | 캐시 및 Celery 브로커 |
| minio | 9000/9001 | 오브젝트 스토리지 |
| ollama | 11434 | LLM 서비스 |
| flower | 5555 | Celery 모니터링 |
| nginx | 80 | 리버스 프록시 |

---

## 3. 환경 변수 설정

```bash
# 데이터베이스
DB_HOST=postgres
DB_PORT=5432
DB_USER=truthlens
DB_PASSWORD=<secure-password>
DB_NAME=truthlens

# JWT
JWT_SECRET=<random-64-char-string>

# Redis
REDIS_URL=redis://redis:6379/0

# MinIO
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=<access-key>
MINIO_SECRET_KEY=<secret-key>

# 이메일 (선택)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=<email>
SMTP_PASS=<password>
```

---

## 4. 사용자 관리

### 역할 체계
| 역할 | 권한 |
|------|------|
| ADMIN | 전체 관리 (사용자, 조직, 설정) |
| ANALYST | 분석 수행, 이력 조회, 보고서 생성 |
| VIEWER | 결과 조회만 가능 |

### 사용자 관리 방법
1. Dashboard → Admin → User Management
2. 역할 변경: 드롭다운에서 역할 선택
3. API 키 관리: Admin → API Keys

---

## 5. 조직 관리

### 플랜 체계
| 플랜 | 월간 쿼타 | 기능 |
|------|:---------:|------|
| FREE | 100 | 기본 분석 |
| BASIC | 1,000 | 표준 + PDF 보고서 |
| PROFESSIONAL | 10,000 | 정밀 분석 + API + Excel |
| ENTERPRISE | 100,000 | 전체 기능 + 전용 지원 |

---

## 6. 모니터링

### Flower (Celery)
- URL: `http://서버IP:5555`
- 실시간 태스크 모니터링, 워커 상태 확인

### Prometheus + Grafana
- Prometheus: `http://서버IP:9090`
- Grafana: `http://서버IP:3001`
- `/metrics` 엔드포인트에서 메트릭 수집

### 로그 확인
```bash
# AI Core 로그
docker compose logs -f ai-core

# 에러 로그
cat logs/errors/error_YYYYMMDD.jsonl

# 감사 로그
cat src/logs/audit/audit_YYYYMMDD.jsonl
```

---

## 7. 백업 및 복구

### PostgreSQL 백업
```bash
docker compose exec postgres pg_dump -U truthlens truthlens > backup_$(date +%Y%m%d).sql
```

### PostgreSQL 복구
```bash
docker compose exec -T postgres psql -U truthlens truthlens < backup_20260306.sql
```

### MinIO 백업
```bash
docker compose exec minio mc mirror /data /backup
```

---

## 8. 문제 해결

| 증상 | 원인 | 해결 |
|------|------|------|
| 서버 시작 실패 | 포트 충돌 | `lsof -i :7000` 확인 후 프로세스 종료 |
| GPU 인식 안됨 | CUDA 드라이버 | `nvidia-smi` 확인, 드라이버 재설치 |
| 업로드 실패 | 파일 크기 초과 | 500MB 제한 확인 |
| 분석 지연 | Celery 워커 부족 | `docker compose scale celery-worker=4` |
| 인증 오류 | JWT 만료 | 재로그인 또는 API 키 사용 |
