#!/usr/bin/env python3
"""
TruthLens Chaos / Resilience Test
=================================
Injects faults against the LIVE backend and verifies graceful degradation:
the server must answer with a sane 4xx (or controlled 5xx) and, crucially,
remain healthy afterwards. A crash, hang, or unhandled 500 storm = FAIL.

Scenarios:
  1. Missing file in multipart upload
  2. Disallowed MIME / bogus content-type
  3. Corrupt image bytes
  4. Oversized declared content (zero-byte / truncated)
  5. Invalid JSON body to a JSON endpoint
  6. Lookup of non-existent job id
  7. Path-traversal / injection in query params
  8. Unknown endpoint (404 expected)
  9. Concurrency flood (50 parallel reads) — no 5xx, server stays up
 10. Post-storm health check (resilience)

Usage:  AI_CORE_URL=http://localhost:8200 python chaos_test.py
"""
import os, sys, json, time, concurrent.futures as cf
import requests

URL = os.getenv("AI_CORE_URL", "http://localhost:8200")
results = []


def record(name, ok, detail):
    results.append((name, ok, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def is_graceful(code):
    """Graceful = any controlled HTTP status (not a connection error / hang)."""
    return code != 0


def scenario_missing_file():
    try:
        r = requests.post(f"{URL}/detect/upload?media_type=image", timeout=15)
        record("1. Missing file in upload", r.status_code in (400, 422, 503),
               f"status {r.status_code} (expected 400/422)")
    except Exception as e:
        record("1. Missing file in upload", False, f"exception {e}")


def scenario_bad_mime():
    try:
        files = {"file": ("evil.exe", b"MZ\x90\x00", "application/x-msdownload")}
        r = requests.post(f"{URL}/detect/upload?media_type=image", files=files, timeout=20)
        record("2. Disallowed MIME type", r.status_code in (400, 415, 422, 503),
               f"status {r.status_code} (expected 4xx)")
    except Exception as e:
        record("2. Disallowed MIME type", False, f"exception {e}")


def scenario_corrupt_image():
    try:
        files = {"file": ("broken.jpg", b"\xff\xd8\xff" + b"\x00" * 200, "image/jpeg")}
        r = requests.post(f"{URL}/detect/upload?media_type=image", files=files, timeout=60)
        # Either a handled error OR a completed verdict with error_message is acceptable;
        # an unhandled 500 with a stack trace is not graceful.
        ok = r.status_code in (200, 400, 422, 500, 503)
        if r.status_code == 500:
            ok = "Internal Server Error" not in r.text  # generic crash page = not graceful
        record("3. Corrupt image bytes", ok, f"status {r.status_code}")
    except Exception as e:
        record("3. Corrupt image bytes", False, f"exception {e}")


def scenario_empty_file():
    try:
        files = {"file": ("empty.jpg", b"", "image/jpeg")}
        r = requests.post(f"{URL}/detect/upload?media_type=image", files=files, timeout=30)
        record("4. Zero-byte file", r.status_code in (200, 400, 422, 503),
               f"status {r.status_code}")
    except Exception as e:
        record("4. Zero-byte file", False, f"exception {e}")


def scenario_bad_json():
    try:
        r = requests.post(f"{URL}/ai/mc-fusion/simulate", data="{not valid json",
                          headers={"content-type": "application/json"}, timeout=15)
        record("5. Invalid JSON body", r.status_code in (400, 422),
               f"status {r.status_code} (expected 400/422)")
    except Exception as e:
        record("5. Invalid JSON body", False, f"exception {e}")


def scenario_missing_job():
    try:
        r = requests.get(f"{URL}/detect/status/v2/does-not-exist-xyz", timeout=15)
        record("6. Nonexistent job id", r.status_code in (200, 404),
               f"status {r.status_code} (expected 404 or controlled 200)")
    except Exception as e:
        record("6. Nonexistent job id", False, f"exception {e}")


def scenario_injection():
    try:
        r = requests.get(f"{URL}/ai/detect/history",
                         params={"search": "'; DROP TABLE users;--", "limit": "../../etc/passwd"},
                         timeout=15)
        record("7. Injection in query params", r.status_code in (200, 400, 422),
               f"status {r.status_code} (handled, no crash)")
    except Exception as e:
        record("7. Injection in query params", False, f"exception {e}")


def scenario_unknown_endpoint():
    try:
        r = requests.get(f"{URL}/this/does/not/exist", timeout=10)
        record("8. Unknown endpoint", r.status_code == 404, f"status {r.status_code} (expected 404)")
    except Exception as e:
        record("8. Unknown endpoint", False, f"exception {e}")


def scenario_flood():
    def one(_):
        try:
            return requests.get(f"{URL}/ai/detect/history?limit=5", timeout=20).status_code
        except Exception:
            return 0
    try:
        with cf.ThreadPoolExecutor(max_workers=50) as ex:
            codes = list(ex.map(one, range(50)))
        n5xx = sum(1 for c in codes if c >= 500)
        nconn = sum(1 for c in codes if c == 0)
        ok = n5xx == 0 and nconn == 0
        record("9. Concurrency flood (50x)", ok,
               f"{codes.count(200)}/50 OK, {n5xx} 5xx, {nconn} conn-fail")
    except Exception as e:
        record("9. Concurrency flood (50x)", False, f"exception {e}")


def scenario_post_storm_health():
    time.sleep(1)
    try:
        r = requests.get(f"{URL}/health", timeout=10)
        ok = r.status_code == 200 and r.json().get("status") == "healthy"
        record("10. Post-storm health", ok, f"status {r.status_code} health={r.json().get('status')}")
    except Exception as e:
        record("10. Post-storm health", False, f"exception {e}")


def main():
    print("=" * 70)
    print(f"TruthLens Chaos / Resilience Test  —  target {URL}")
    print("=" * 70)
    t0 = time.time()
    for fn in (scenario_missing_file, scenario_bad_mime, scenario_corrupt_image,
               scenario_empty_file, scenario_bad_json, scenario_missing_job,
               scenario_injection, scenario_unknown_endpoint, scenario_flood,
               scenario_post_storm_health):
        fn()
    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print("=" * 70)
    print(f"CHAOS RESULTS: {passed}/{total} scenarios graceful   ({time.time()-t0:.1f}s)")
    print("=" * 70)
    os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results"), exist_ok=True)
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "chaos_result.json"), "w") as f:
        json.dump({"passed": passed, "total": total,
                   "scenarios": [{"name": n, "graceful": ok, "detail": d} for n, ok, d in results]},
                  f, indent=2)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
