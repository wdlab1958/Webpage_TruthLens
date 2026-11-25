# 개인정보 보존기간·삭제 (Data Retention & Deletion)

**기준일: 2026-11-26 · 제품 버전 4.5.0 · 구현: `services/ai-core/src/core/retention.py` · 테스트: `services/ai-core/tests/test_retention.py`**

업로드되는 영상·이미지·음성에는 얼굴·목소리 등 개인정보가 들어 있다. TruthLens 는 보존기간이 지난 데이터를 자동으로 삭제하고,
분석 건 단위의 즉시 삭제를 제공한다.

## 1. 기본 보존기간

| 데이터 | 위치 | 기본값 | 환경변수 |
|---|---|---|---|
| 업로드·다운로드 원본 미디어, 분석 임시 파일 | `UPLOAD_DIR/` (최상위 파일) | **30일** | `TRUTHLENS_RETENTION_DAYS` |
| 객체 저장소 사본 | MinIO 버킷 `truthlens-uploads`, `truthlens-evidence` (MinIO 미사용 시 `LOCAL_STORAGE_PATH`) | **30일** | `TRUTHLENS_RETENTION_DAYS` |
| 결정론 결과 캐시 (근거·미디어 경로 포함) | `logs/result_cache/*.json` (`TRUTHLENS_RESULT_CACHE_DIR`) | **30일** | `TRUTHLENS_RETENTION_DAYS` |
| 생성 보고서 | `UPLOAD_DIR/reports/`, `PDF_REPORT_DIR/`, 버킷 `truthlens-reports` | **365일** | `TRUTHLENS_REPORT_RETENTION_DAYS` |
| 분석 이력 (파일명·판정·근거 요약) | `logs/analysis_history.json` (`TRUTHLENS_HISTORY_PATH`) — 최대 500건 | **1095일 (3년)** | `TRUTHLENS_HISTORY_RETENTION_DAYS` |

* 값이 `0` 이하이면 그 범주의 자동 삭제가 꺼진다(무기한 보관 — 권장하지 않음). 숫자가 아닌 값은 무시되고 기본값이 적용된다.
* 자동 삭제는 `TRUTHLENS_RETENTION_INTERVAL_MIN`(기본 60)분마다 실행된다. **첫 실행은 기동 후 한 주기가 지난 뒤**이며,
  기동 로그에 적용될 보존기간이 경고로 출력된다.
* 기본값은 `docs/compliance/data_processing_record.md` §5 의 보존 정책과 같다.

### 자동 삭제 대상이 아닌 것 (근거)

| 데이터 | 이유 | 삭제 방법 |
|---|---|---|
| 감사 로그 (`logs/audit/*.jsonl`, `audit_logs` 테이블) | 미디어가 아닌 해시·판정 메타데이터. 해시체인 무결성과 법적 보존 의무(레코드별 `data_retention_until`, 기본 5년) | 보존기한 경과 후 운영 절차로 삭제 (자동화 미구현) |
| 콘텐츠 핑거프린트 DB (`services/ai-core/logs/fingerprint_db.json`) | 지각 해시(원본 복원 불가)와 등록 시의 파일명 | 관리자가 수동 삭제 (자동화 미구현 — 잔여 과제) |
| 사용자 계정 (`logs/admin_db.json`, `users` 테이블) | 서비스 이용 중 필요 | `DELETE /users/{id}` (ADMIN) |
| 서버 로그 (`logs/*.log`) | 파일명·오류 메시지가 남을 수 있음 | 운영체제 logrotate 로 관리 (제품 범위 밖) |
| PostgreSQL `analysis_jobs`/`analysis_results` (Celery 경로 사용 시) | 자동 삭제 미구현 — **잔여 과제** | 운영 SQL |

## 2. 분석 건 단위 삭제 (정보주체 삭제 요청 대응)

```http
DELETE /ai/detect/history/{job_id}          # ADMIN
DELETE /ai/detect/history                   # ADMIN — 전체
```

이력 항목과 함께 그 분석의 **원본 미디어, 생성 보고서, 결과 캐시, 객체 저장소 사본**을 지운다.
응답의 `purged` 에 삭제 건수가 들어 있다. `?purge_media=false` 를 주면 이력 행만 지운다.

* PDF 보고서 사본(`PDF_REPORT_DIR`)은 2026-11-26 이후 파일명 끝에 작업 ID 앞 8자가 붙으며 이것으로 식별해 지운다.
  그 이전에 만든 PDF 는 작업을 특정할 수 없어 건 단위 삭제 대상이 아니고 보존기간 경과 시 삭제된다.
* 업로드 폴더 밖의 경로, 심볼릭 링크, 경로 문자가 들어간 ID 는 삭제하지 않는다(테스트로 고정).

## 3. 관리자 API

```http
GET  /admin/retention          # 현재 정책 + 마지막 실행 결과 (ADMIN)
POST /admin/retention/purge    # 즉시 실행 (ADMIN)
```

## 4. 기존 설치에서 업그레이드할 때 — 주의

4.5.0 으로 올리면 **기동 약 60분 뒤부터** 위 기본값에 따라 오래된 파일이 지워진다.
기존 업로드·보고서를 보관해야 하면 기동 전에 다음 중 하나를 한다.

```bash
export TRUTHLENS_RETENTION_DAYS=0            # 미디어·캐시 자동 삭제 끔
export TRUTHLENS_REPORT_RETENTION_DAYS=0     # 보고서 자동 삭제 끔
export TRUTHLENS_HISTORY_RETENTION_DAYS=0    # 이력 자동 삭제 끔
# 또는 보관할 파일을 UPLOAD_DIR 밖으로 백업
```

## 5. 백업과의 관계

백업본(`docs/INSTALL.md` §백업)에 들어간 미디어는 이 기능이 지우지 않는다. 백업 보존기간을 위 정책 이내로 운영해야 한다.
