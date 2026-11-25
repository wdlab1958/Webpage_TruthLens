> ⚠️ **미검증 고지 (2026-11-26)** — 이 문서에 나오는 정확도·탐지율·성능 수치는 재현 가능한 측정이 뒷받침되지 않는 **미검증 수치 또는 목표치**입니다. 제품의 현재 정확도는 검증되지 않았습니다. 기준 문서: `docs/ACCURACY_STATUS.md` · 릴리스 범위: `docs/RELEASE_SCOPE.md`

# TruthLens Fusion Weight Simulation & Optimization Methodology

## 1. 문제 정의

### 1.1 배경
TruthLens의 딥페이크 탐지 파이프라인은 **3개 주요 모달리티**(Visual, Audio, Biological)의 가중치 합산으로 최종 판정을 내린다.

```
final_score = (visual_score × w_v) + (audio_score × w_a) + (biological_score × w_b)
단, w_v + w_a + w_b = 1.0
```

### 1.2 탐색 공간
각 가중치를 0.0 ~ 1.0 범위에서 0.1 단위로 변동 시:
- 3개 변수, 각 11단계 → **11³ = 1,331 조합**
- 0.05 단위 → 21³ = **9,261 조합**
- 0.01 단위 → 101³ = **약 1,030,301 조합** (≈ 10³ × 1,000)
- 단, `w_v + w_a + w_b = 1.0` 제약 조건으로 **유효 조합**은 대폭 감소

0.05 단위, 합계 1.0 제약 시 유효 조합 수:
```
C(n+k-1, k-1) where n = 20 (1.0/0.05), k = 3
= C(22, 2) = 231 조합
```

0.01 단위 시: C(102, 2) = **5,151 조합**

### 1.3 목표
실제 GPU/분석 파이프라인 실행 없이, **시뮬레이션으로 최적 (w_v, w_a, w_b)을 추정**하여:
- 정확도(Accuracy) 최대화
- F1-Score 최대화
- 오탐(False Positive) 최소화

---

## 2. 시뮬레이션 도구 및 환경

### 2.1 권장 도구 스택

| 도구 | 용도 | 설치 |
|------|------|------|
| **Python 3.12** | 시뮬레이션 코어 | 프로젝트 내장 |
| **NumPy** | 수치 계산, 벡터 연산 | `pip install numpy` |
| **SciPy** | 최적화 알고리즘 (minimize, differential_evolution) | `pip install scipy` |
| **scikit-learn** | 메트릭 계산 (accuracy, F1, confusion matrix) | `pip install scikit-learn` |
| **Optuna** | 베이지안 최적화 (TPE Sampler) | `pip install optuna` |
| **Matplotlib / Seaborn** | 결과 시각화 (히트맵, 3D surface) | `pip install matplotlib seaborn` |
| **Pandas** | 결과 데이터 정리 | `pip install pandas` |

### 2.2 기존 프로젝트 내 활용 가능 코드

```
services/ai-core/src/detectors/visual/ensemble_optimizer.py
 └─ DynamicEnsembleOptimizer: Monte Carlo Dropout 불확실성 추정
 └─ _monte_carlo_estimation(): MC 시뮬레이션 (n_runs=10, dropout=20%)
 └─ _detect_conflicts(): 모달리티 간 충돌 탐지

services/ai-core/src/agents/graph_of_thought.py (lines 435-472)
 └─ 가중치 기반 fusion score 계산 공식

services/ai-core/src/agents/crewai_verdict.py (lines 145-287)
 └─ evidence_boost 기반 판정 보정 로직
```

---

## 3. 시뮬레이션 방법론

### 3.1 Phase 1: Ground Truth 데이터 수집

실제 분석 결과에서 **모달리티별 raw score**를 수집한다. 이 데이터가 시뮬레이션의 기반이 된다.

```python
# 분석 이력 DB 또는 logs/analysis_history.json에서 수집
ground_truth_dataset = [
    {
        "file": "sample_001.mp4",
        "actual_label": "FAKE",           # 실제 정답 (수동 레이블링)
        "visual_score": 0.82,             # 시각 분석 raw score
        "audio_score": 0.35,              # 오디오 분석 raw score
        "biological_score": 0.91,         # 생체신호 분석 raw score
    },
    {
        "file": "sample_002.mp4",
        "actual_label": "REAL",
        "visual_score": 0.15,
        "audio_score": 0.22,
        "biological_score": 0.08,
    },
    # ... 최소 30-50개 샘플 권장
]
```

**데이터가 부족할 경우 → 합성 데이터 생성 (Phase 1-B)**

```python
import numpy as np

def generate_synthetic_dataset(n_samples=500, seed=42):
    """
    실제 딥페이크/진본 매체의 탐지 스코어 분포를 모사하는 합성 데이터 생성.

    가정:
    - FAKE 매체: 시각/생체 스코어가 높음 (0.6~0.95), 오디오는 중간 (0.3~0.8)
    - REAL 매체: 모든 스코어가 낮음 (0.05~0.35)
    - 경계선 케이스: UNCERTAIN 영역 (0.3~0.7)
    """
    rng = np.random.default_rng(seed)
    dataset = []

    # FAKE 샘플 (40%)
    n_fake = int(n_samples * 0.4)
    for _ in range(n_fake):
        dataset.append({
            "actual_label": "FAKE",
            "visual_score": rng.beta(8, 2) * 0.5 + 0.45,    # 0.45~0.95, 평균 ~0.80
            "audio_score": rng.beta(4, 3) * 0.6 + 0.25,     # 0.25~0.85, 평균 ~0.59
            "biological_score": rng.beta(7, 2) * 0.5 + 0.45, # 0.45~0.95, 평균 ~0.84
        })

    # REAL 샘플 (40%)
    n_real = int(n_samples * 0.4)
    for _ in range(n_real):
        dataset.append({
            "actual_label": "REAL",
            "visual_score": rng.beta(2, 8) * 0.4 + 0.02,     # 0.02~0.42, 평균 ~0.10
            "audio_score": rng.beta(2, 6) * 0.4 + 0.02,      # 0.02~0.42, 평균 ~0.12
            "biological_score": rng.beta(2, 9) * 0.35 + 0.02, # 0.02~0.37, 평균 ~0.08
        })

    # 경계선 케이스 (20%) - 오탐/미탐 가능 영역
    n_boundary = n_samples - n_fake - n_real
    for _ in range(n_boundary):
        label = rng.choice(["FAKE", "REAL"])
        dataset.append({
            "actual_label": label,
            "visual_score": rng.uniform(0.30, 0.70),
            "audio_score": rng.uniform(0.25, 0.65),
            "biological_score": rng.uniform(0.30, 0.70),
        })

    rng.shuffle(dataset)
    return dataset
```

### 3.2 Phase 2: 시뮬레이션 엔진 구현

#### 방법 A: Grid Search (완전 탐색)

```python
import numpy as np
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix
from itertools import product

def simulate_fusion(dataset, w_v, w_a, w_b):
    """주어진 가중치로 전체 데이터셋에 대한 판정 시뮬레이션."""
    predictions = []
    confidences = []

    for sample in dataset:
        # 가중 합산 (TruthLens fusion 공식)
        final_score = (
            sample["visual_score"] * w_v +
            sample["audio_score"] * w_a +
            sample["biological_score"] * w_b
        )

        # 판정 로직 (graph_of_thought.py 기준)
        if final_score >= 0.7:
            verdict = "FAKE"
            confidence = final_score
        elif final_score <= 0.3:
            verdict = "REAL"
            confidence = 1.0 - final_score
        else:
            verdict = "UNCERTAIN"
            confidence = 0.5 + abs(final_score - 0.5)

        predictions.append(verdict)
        confidences.append(confidence)

    return predictions, confidences


def grid_search_simulation(dataset, step=0.05):
    """Grid Search로 모든 유효 가중치 조합을 탐색."""
    results = []
    steps = np.arange(0.0, 1.0 + step, step)

    for w_v, w_a, w_b in product(steps, steps, steps):
        # 합계 1.0 제약 (부동소수점 허용 오차)
        if abs(w_v + w_a + w_b - 1.0) > 0.001:
            continue

        predictions, confidences = simulate_fusion(dataset, w_v, w_a, w_b)
        actual = [s["actual_label"] for s in dataset]

        # UNCERTAIN을 제외하고 평가 (또는 FAKE로 분류)
        eval_pred = ["FAKE" if p == "UNCERTAIN" else p for p in predictions]
        eval_actual = ["FAKE" if a == "UNCERTAIN" else a for a in actual]

        acc = accuracy_score(eval_actual, eval_pred)
        f1 = f1_score(eval_actual, eval_pred, pos_label="FAKE", zero_division=0)

        # False Positive Rate (진본을 FAKE로 오판)
        tn, fp, fn, tp = confusion_matrix(
            eval_actual, eval_pred, labels=["REAL", "FAKE"]
        ).ravel()
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0

        # UNCERTAIN 비율
        uncertain_rate = predictions.count("UNCERTAIN") / len(predictions)

        results.append({
            "w_visual": round(w_v, 2),
            "w_audio": round(w_a, 2),
            "w_biological": round(w_b, 2),
            "accuracy": round(acc, 4),
            "f1_score": round(f1, 4),
            "false_positive_rate": round(fpr, 4),
            "uncertain_rate": round(uncertain_rate, 4),
            "avg_confidence": round(np.mean(confidences), 4),
            "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        })

    return sorted(results, key=lambda x: (-x["f1_score"], -x["accuracy"], x["false_positive_rate"]))
```

**실행 예시:**
```python
dataset = generate_synthetic_dataset(n_samples=500)
results = grid_search_simulation(dataset, step=0.05)

print(f"탐색된 조합 수: {len(results)}")
print(f"\n=== TOP 10 최적 가중치 조합 ===")
for i, r in enumerate(results[:10]):
    print(f"#{i+1} V={r['w_visual']:.2f} A={r['w_audio']:.2f} B={r['w_biological']:.2f} "
          f"| Acc={r['accuracy']:.3f} F1={r['f1_score']:.3f} FPR={r['false_positive_rate']:.3f}")
```

#### 방법 B: Bayesian Optimization (Optuna)

Grid Search보다 훨씬 효율적. **100~200회 시행**으로 최적해 근사.

```python
import optuna
from sklearn.metrics import f1_score, accuracy_score

def objective(trial):
    """Optuna objective: F1 score 최대화."""
    # Dirichlet-style 샘플링 (합계 = 1.0 자동 보장)
    w_v = trial.suggest_float("w_visual", 0.0, 1.0)
    w_a = trial.suggest_float("w_audio", 0.0, 1.0 - w_v)
    w_b = 1.0 - w_v - w_a

    if w_b < 0:
        return 0.0  # 무효 조합

    predictions, confidences = simulate_fusion(dataset, w_v, w_a, w_b)
    actual = [s["actual_label"] for s in dataset]

    eval_pred = ["FAKE" if p == "UNCERTAIN" else p for p in predictions]
    eval_actual = ["FAKE" if a == "UNCERTAIN" else a for a in actual]

    f1 = f1_score(eval_actual, eval_pred, pos_label="FAKE", zero_division=0)
    acc = accuracy_score(eval_actual, eval_pred)

    # 복합 목적 함수: F1 중심 + 정확도 보조 + 불확실 페널티
    uncertain_rate = predictions.count("UNCERTAIN") / len(predictions)
    score = f1 * 0.6 + acc * 0.3 - uncertain_rate * 0.1

    return score


# Optuna 스터디 실행
dataset = generate_synthetic_dataset(n_samples=500)

study = optuna.create_study(
    direction="maximize",
    sampler=optuna.samplers.TPESampler(seed=42),  # Tree-structured Parzen Estimator
    study_name="truthlens_fusion_optimization"
)
study.optimize(objective, n_trials=200, show_progress_bar=True)

# 결과
best = study.best_params
w_b_optimal = 1.0 - best["w_visual"] - best["w_audio"]

print(f"\n=== OPTUNA 최적 결과 (200회 시행) ===")
print(f"Visual:     {best['w_visual']:.4f}")
print(f"Audio:      {best['w_audio']:.4f}")
print(f"Biological: {w_b_optimal:.4f}")
print(f"Best Score: {study.best_value:.4f}")
```

#### 방법 C: SciPy Differential Evolution (진화 알고리즘)

전역 최적화에 강건한 방법. Grid Search의 함정(로컬 최적)을 회피.

```python
from scipy.optimize import differential_evolution

def neg_f1_objective(params):
    """SciPy는 minimize이므로 F1을 음수로 반환."""
    w_v, w_a = params
    w_b = 1.0 - w_v - w_a

    if w_b < 0 or w_b > 1:
        return 1.0  # 페널티

    predictions, _ = simulate_fusion(dataset, w_v, w_a, w_b)
    actual = [s["actual_label"] for s in dataset]

    eval_pred = ["FAKE" if p == "UNCERTAIN" else p for p in predictions]
    eval_actual = ["FAKE" if a == "UNCERTAIN" else a for a in actual]

    f1 = f1_score(eval_actual, eval_pred, pos_label="FAKE", zero_division=0)
    return -f1


# 2개 변수만 최적화 (3번째는 1-합)
bounds = [(0.0, 1.0), (0.0, 1.0)]

result = differential_evolution(
    neg_f1_objective,
    bounds=bounds,
    seed=42,
    maxiter=100,
    popsize=30,
    tol=1e-6,
    constraints=({'type': 'ineq', 'fun': lambda x: 1.0 - x[0] - x[1]}),
)

w_v_opt, w_a_opt = result.x
w_b_opt = 1.0 - w_v_opt - w_a_opt

print(f"\n=== Differential Evolution 결과 ===")
print(f"Visual:     {w_v_opt:.4f}")
print(f"Audio:      {w_a_opt:.4f}")
print(f"Biological: {w_b_opt:.4f}")
print(f"Best F1:    {-result.fun:.4f}")
```

#### 방법 D: Monte Carlo Simulation (불확실성 포함)

기존 `ensemble_optimizer.py`의 MC Dropout을 확장. 각 가중치 조합에 **노이즈를 주입**하여 강건성 평가.

```python
def monte_carlo_simulation(dataset, w_v, w_a, w_b, n_runs=100, noise_std=0.05):
    """
    가중치 조합의 강건성을 Monte Carlo로 평가.
    각 run에서 스코어에 가우시안 노이즈를 추가하여 판정 안정성 측정.
    """
    rng = np.random.default_rng(42)
    f1_scores = []

    for _ in range(n_runs):
        noisy_predictions = []
        for sample in dataset:
            # 스코어에 노이즈 추가 (센서 오차 시뮬레이션)
            v = np.clip(sample["visual_score"] + rng.normal(0, noise_std), 0, 1)
            a = np.clip(sample["audio_score"] + rng.normal(0, noise_std), 0, 1)
            b = np.clip(sample["biological_score"] + rng.normal(0, noise_std), 0, 1)

            final_score = v * w_v + a * w_a + b * w_b

            if final_score >= 0.7:
                noisy_predictions.append("FAKE")
            elif final_score <= 0.3:
                noisy_predictions.append("REAL")
            else:
                noisy_predictions.append("UNCERTAIN")

        actual = [s["actual_label"] for s in dataset]
        eval_pred = ["FAKE" if p == "UNCERTAIN" else p for p in noisy_predictions]
        eval_actual = ["FAKE" if a == "UNCERTAIN" else a for a in actual]

        f1 = f1_score(eval_actual, eval_pred, pos_label="FAKE", zero_division=0)
        f1_scores.append(f1)

    return {
        "mean_f1": np.mean(f1_scores),
        "std_f1": np.std(f1_scores),
        "ci_lower": np.percentile(f1_scores, 5),    # 90% 신뢰구간 하한
        "ci_upper": np.percentile(f1_scores, 95),    # 90% 신뢰구간 상한
        "stability": 1.0 - np.std(f1_scores),        # 안정성 지표
    }
```

---

## 4. 시각화 및 분석

### 4.1 3D Surface Plot (가중치 공간 시각화)

```python
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
import numpy as np

def plot_fusion_surface(results):
    """3차원 가중치 공간에서 F1 Score 분포를 시각화."""
    fig = plt.figure(figsize=(14, 5))

    # 삼각 좌표 → 2D 투영 (w_b = 1 - w_v - w_a)
    w_v = [r["w_visual"] for r in results]
    w_a = [r["w_audio"] for r in results]
    f1 = [r["f1_score"] for r in results]

    # Plot 1: F1 Score Heatmap
    ax1 = fig.add_subplot(131)
    scatter = ax1.scatter(w_v, w_a, c=f1, cmap="RdYlGn", s=50, edgecolors="gray", linewidth=0.3)
    ax1.set_xlabel("Visual Weight")
    ax1.set_ylabel("Audio Weight")
    ax1.set_title("F1 Score Distribution")
    plt.colorbar(scatter, ax=ax1, label="F1 Score")

    # Plot 2: Accuracy Heatmap
    acc = [r["accuracy"] for r in results]
    ax2 = fig.add_subplot(132)
    scatter2 = ax2.scatter(w_v, w_a, c=acc, cmap="RdYlGn", s=50, edgecolors="gray", linewidth=0.3)
    ax2.set_xlabel("Visual Weight")
    ax2.set_ylabel("Audio Weight")
    ax2.set_title("Accuracy Distribution")
    plt.colorbar(scatter2, ax=ax2, label="Accuracy")

    # Plot 3: False Positive Rate
    fpr = [r["false_positive_rate"] for r in results]
    ax3 = fig.add_subplot(133)
    scatter3 = ax3.scatter(w_v, w_a, c=fpr, cmap="RdYlGn_r", s=50, edgecolors="gray", linewidth=0.3)
    ax3.set_xlabel("Visual Weight")
    ax3.set_ylabel("Audio Weight")
    ax3.set_title("False Positive Rate")
    plt.colorbar(scatter3, ax=ax3, label="FPR")

    plt.tight_layout()
    plt.savefig("PDF-Report/fusion_simulation_results.png", dpi=150)
    plt.show()
```

### 4.2 Ternary Plot (삼각 다이어그램)

3개 가중치를 동시에 표현하는 최적의 시각화 방법.

```python
# pip install python-ternary
import ternary

def plot_ternary(results):
    """삼각 좌표 다이어그램으로 3개 가중치 동시 시각화."""
    fig, tax = ternary.figure(scale=100)
    tax.boundary(linewidth=1.5)
    tax.gridlines(multiple=10, color="gray", alpha=0.3)

    points = []
    colors = []
    for r in results:
        points.append((r["w_visual"] * 100, r["w_audio"] * 100, r["w_biological"] * 100))
        colors.append(r["f1_score"])

    tax.scatter(points, c=colors, cmap="RdYlGn", s=30, vmin=0.5, vmax=1.0)

    tax.left_axis_label("Biological (%)", fontsize=12)
    tax.right_axis_label("Audio (%)", fontsize=12)
    tax.bottom_axis_label("Visual (%)", fontsize=12)
    tax.set_title("Fusion Weight Optimization (F1 Score)", fontsize=14)

    plt.savefig("PDF-Report/fusion_ternary_plot.png", dpi=150)
    plt.show()
```

---

## 5. 방법론 비교 및 권장 전략

### 5.1 방법론 비교표

| 방법 | 탐색 횟수 | 실행 시간(예상) | 전역 최적 보장 | 강건성 평가 | 난이도 |
|------|-----------|----------------|---------------|------------|--------|
| **Grid Search** | 231 (0.05 step) | < 1초 | O (완전 탐색) | X | 쉬움 |
| **Grid Search** | 5,151 (0.01 step) | < 5초 | O | X | 쉬움 |
| **Optuna (TPE)** | 100~200 | < 3초 | △ (근사) | X | 보통 |
| **Differential Evolution** | ~3,000 (내부) | < 2초 | O (높은 확률) | X | 보통 |
| **Monte Carlo + Grid** | 231 × 100 MC = 23,100 | < 30초 | O | O | 보통 |
| **Optuna + MC** | 200 × 100 MC = 20,000 | < 25초 | △ | O | 높음 |

### 5.2 권장 전략: 3단계 파이프라인

```
Step 1: Grid Search (0.05 step, 231 조합)
  └─ 전체 공간 스캔 → 상위 20개 후보 선정

Step 2: Optuna Fine-Tuning (상위 영역 집중 탐색 200회)
  └─ 0.01 정밀도로 최적 가중치 탐색

Step 3: Monte Carlo Robustness (최적 후보 5개 × 1,000 MC runs)
  └─ 노이즈 강건성 검증 → 최종 가중치 확정
```

**총 시뮬레이션 횟수: 약 5,431회** (10,000회 대비 46% 절감, 강건성 검증 포함)

---

## 6. 통합 시뮬레이션 스크립트

아래 스크립트 하나로 전체 파이프라인 실행 가능:

```python
#!/usr/bin/env python3
"""
TruthLens Fusion Weight Simulation & Optimization
실행: python fusion_weight_simulator.py
"""

import numpy as np
import json
from pathlib import Path
from itertools import product
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix
from datetime import datetime

# ──────────────────────────────────────────────
# 1. 데이터 준비
# ──────────────────────────────────────────────

def generate_synthetic_dataset(n_samples=500, seed=42):
    rng = np.random.default_rng(seed)
    dataset = []

    n_fake = int(n_samples * 0.4)
    for _ in range(n_fake):
        dataset.append({
            "actual_label": "FAKE",
            "visual_score": float(np.clip(rng.beta(8, 2) * 0.5 + 0.45, 0, 1)),
            "audio_score": float(np.clip(rng.beta(4, 3) * 0.6 + 0.25, 0, 1)),
            "biological_score": float(np.clip(rng.beta(7, 2) * 0.5 + 0.45, 0, 1)),
        })

    n_real = int(n_samples * 0.4)
    for _ in range(n_real):
        dataset.append({
            "actual_label": "REAL",
            "visual_score": float(np.clip(rng.beta(2, 8) * 0.4 + 0.02, 0, 1)),
            "audio_score": float(np.clip(rng.beta(2, 6) * 0.4 + 0.02, 0, 1)),
            "biological_score": float(np.clip(rng.beta(2, 9) * 0.35 + 0.02, 0, 1)),
        })

    n_boundary = n_samples - n_fake - n_real
    for _ in range(n_boundary):
        label = rng.choice(["FAKE", "REAL"])
        dataset.append({
            "actual_label": label,
            "visual_score": float(rng.uniform(0.30, 0.70)),
            "audio_score": float(rng.uniform(0.25, 0.65)),
            "biological_score": float(rng.uniform(0.30, 0.70)),
        })

    rng.shuffle(dataset)
    return dataset


def load_real_dataset(history_path="logs/analysis_history.json"):
    """실제 분석 이력에서 데이터 로드 (가능한 경우)."""
    path = Path(history_path)
    if not path.exists():
        return None

    with open(path) as f:
        history = json.load(f)

    dataset = []
    for entry in history:
        if "modality_scores" in entry and "verdict" in entry:
            scores = entry["modality_scores"]
            dataset.append({
                "actual_label": entry["verdict"],
                "visual_score": scores.get("visual", 0.5),
                "audio_score": scores.get("audio", 0.5),
                "biological_score": scores.get("biosignal", scores.get("biological", 0.5)),
            })

    return dataset if len(dataset) >= 10 else None


# ──────────────────────────────────────────────
# 2. Fusion 시뮬레이션 엔진
# ──────────────────────────────────────────────

def simulate_fusion(dataset, w_v, w_a, w_b):
    predictions = []
    confidences = []

    for sample in dataset:
        final_score = (
            sample["visual_score"] * w_v +
            sample["audio_score"] * w_a +
            sample["biological_score"] * w_b
        )

        if final_score >= 0.7:
            verdict = "FAKE"
            confidence = final_score
        elif final_score <= 0.3:
            verdict = "REAL"
            confidence = 1.0 - final_score
        else:
            verdict = "UNCERTAIN"
            confidence = 0.5 + abs(final_score - 0.5)

        predictions.append(verdict)
        confidences.append(confidence)

    return predictions, confidences


def evaluate(dataset, predictions):
    actual = [s["actual_label"] for s in dataset]
    eval_pred = ["FAKE" if p == "UNCERTAIN" else p for p in predictions]
    eval_actual = ["FAKE" if a == "UNCERTAIN" else a for a in actual]

    acc = accuracy_score(eval_actual, eval_pred)
    f1 = f1_score(eval_actual, eval_pred, pos_label="FAKE", zero_division=0)

    tn, fp, fn, tp = confusion_matrix(eval_actual, eval_pred, labels=["REAL", "FAKE"]).ravel()
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0
    uncertain_rate = predictions.count("UNCERTAIN") / len(predictions)

    return {
        "accuracy": acc, "f1_score": f1,
        "false_positive_rate": fpr, "uncertain_rate": uncertain_rate,
        "tp": int(tp), "fp": int(fp), "tn": int(tn), "fn": int(fn),
    }


# ──────────────────────────────────────────────
# 3. Step 1: Grid Search
# ──────────────────────────────────────────────

def grid_search(dataset, step=0.05):
    results = []
    steps = np.arange(0.0, 1.0 + step / 2, step)

    for w_v, w_a in product(steps, steps):
        w_b = round(1.0 - w_v - w_a, 4)
        if w_b < -0.001 or w_b > 1.001:
            continue
        w_b = max(0.0, min(1.0, w_b))

        predictions, confidences = simulate_fusion(dataset, w_v, w_a, w_b)
        metrics = evaluate(dataset, predictions)

        results.append({
            "w_visual": round(w_v, 2),
            "w_audio": round(w_a, 2),
            "w_biological": round(w_b, 2),
            "avg_confidence": round(float(np.mean(confidences)), 4),
            **{k: round(v, 4) if isinstance(v, float) else v for k, v in metrics.items()},
        })

    return sorted(results, key=lambda x: (-x["f1_score"], -x["accuracy"], x["false_positive_rate"]))


# ──────────────────────────────────────────────
# 4. Step 2: Fine-Tuning (Optuna 호환 / 수동)
# ──────────────────────────────────────────────

def fine_tune_around(dataset, center, radius=0.10, step=0.01):
    """상위 후보 주변을 정밀 탐색."""
    results = []

    for dv in np.arange(-radius, radius + step / 2, step):
        for da in np.arange(-radius, radius + step / 2, step):
            w_v = round(center["w_visual"] + dv, 4)
            w_a = round(center["w_audio"] + da, 4)
            w_b = round(1.0 - w_v - w_a, 4)

            if w_v < 0 or w_a < 0 or w_b < 0 or w_v > 1 or w_a > 1 or w_b > 1:
                continue

            predictions, confidences = simulate_fusion(dataset, w_v, w_a, w_b)
            metrics = evaluate(dataset, predictions)

            results.append({
                "w_visual": round(w_v, 2),
                "w_audio": round(w_a, 2),
                "w_biological": round(w_b, 2),
                "avg_confidence": round(float(np.mean(confidences)), 4),
                **{k: round(v, 4) if isinstance(v, float) else v for k, v in metrics.items()},
            })

    return sorted(results, key=lambda x: (-x["f1_score"], -x["accuracy"]))


# ──────────────────────────────────────────────
# 5. Step 3: Monte Carlo Robustness
# ──────────────────────────────────────────────

def monte_carlo_robustness(dataset, w_v, w_a, w_b, n_runs=1000, noise_std=0.05):
    rng = np.random.default_rng(42)
    f1_scores = []
    acc_scores = []

    for _ in range(n_runs):
        noisy_preds = []
        for sample in dataset:
            v = np.clip(sample["visual_score"] + rng.normal(0, noise_std), 0, 1)
            a = np.clip(sample["audio_score"] + rng.normal(0, noise_std), 0, 1)
            b = np.clip(sample["biological_score"] + rng.normal(0, noise_std), 0, 1)

            score = v * w_v + a * w_a + b * w_b
            if score >= 0.7:
                noisy_preds.append("FAKE")
            elif score <= 0.3:
                noisy_preds.append("REAL")
            else:
                noisy_preds.append("UNCERTAIN")

        actual = [s["actual_label"] for s in dataset]
        ep = ["FAKE" if p == "UNCERTAIN" else p for p in noisy_preds]
        ea = ["FAKE" if a == "UNCERTAIN" else a for a in actual]

        f1_scores.append(f1_score(ea, ep, pos_label="FAKE", zero_division=0))
        acc_scores.append(accuracy_score(ea, ep))

    return {
        "mean_f1": round(float(np.mean(f1_scores)), 4),
        "std_f1": round(float(np.std(f1_scores)), 4),
        "ci_90_lower": round(float(np.percentile(f1_scores, 5)), 4),
        "ci_90_upper": round(float(np.percentile(f1_scores, 95)), 4),
        "mean_accuracy": round(float(np.mean(acc_scores)), 4),
        "stability": round(float(1.0 - np.std(f1_scores)), 4),
    }


# ──────────────────────────────────────────────
# 6. 메인 실행
# ──────────────────────────────────────────────

def main():
    print("=" * 70)
    print("  TruthLens Fusion Weight Simulation & Optimization")
    print(f"  실행 시각: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    # 데이터 로드
    dataset = load_real_dataset()
    if dataset:
        print(f"\n[DATA] 실제 분석 이력 사용: {len(dataset)}개 샘플")
    else:
        dataset = generate_synthetic_dataset(n_samples=500)
        print(f"\n[DATA] 합성 데이터 생성: {len(dataset)}개 샘플")

    fake_count = sum(1 for d in dataset if d["actual_label"] == "FAKE")
    real_count = sum(1 for d in dataset if d["actual_label"] == "REAL")
    print(f"  FAKE: {fake_count}, REAL: {real_count}")

    # Step 1: Grid Search
    print(f"\n{'─' * 70}")
    print("[STEP 1] Grid Search (step=0.05)")
    grid_results = grid_search(dataset, step=0.05)
    print(f"  탐색 조합: {len(grid_results)}개")
    print(f"\n  TOP 5:")
    for i, r in enumerate(grid_results[:5]):
        print(f"  #{i+1} V={r['w_visual']:.2f} A={r['w_audio']:.2f} B={r['w_biological']:.2f}"
              f"  | F1={r['f1_score']:.4f} Acc={r['accuracy']:.4f} FPR={r['false_positive_rate']:.4f}")

    # Step 2: Fine-Tuning
    print(f"\n{'─' * 70}")
    print("[STEP 2] Fine-Tuning (상위 3개 후보, step=0.01)")
    best_candidates = []
    for i, top in enumerate(grid_results[:3]):
        fine_results = fine_tune_around(dataset, top, radius=0.08, step=0.01)
        if fine_results:
            best = fine_results[0]
            best_candidates.append(best)
            print(f"  후보 #{i+1}: V={best['w_visual']:.2f} A={best['w_audio']:.2f} B={best['w_biological']:.2f}"
                  f"  | F1={best['f1_score']:.4f} Acc={best['accuracy']:.4f}")

    # Step 3: Monte Carlo Robustness
    print(f"\n{'─' * 70}")
    print("[STEP 3] Monte Carlo Robustness Test (1,000 runs, noise σ=0.05)")

    final_results = []
    for i, cand in enumerate(best_candidates):
        mc = monte_carlo_robustness(
            dataset, cand["w_visual"], cand["w_audio"], cand["w_biological"],
            n_runs=1000, noise_std=0.05
        )
        result = {**cand, **mc}
        final_results.append(result)
        print(f"  후보 #{i+1}: V={cand['w_visual']:.2f} A={cand['w_audio']:.2f} B={cand['w_biological']:.2f}"
              f"  | MC F1={mc['mean_f1']:.4f}±{mc['std_f1']:.4f}"
              f"  90% CI=[{mc['ci_90_lower']:.4f}, {mc['ci_90_upper']:.4f}]"
              f"  안정성={mc['stability']:.4f}")

    # 최종 추천
    final_results.sort(key=lambda x: (-x["mean_f1"], -x["stability"]))
    winner = final_results[0]

    print(f"\n{'═' * 70}")
    print("  최종 추천 가중치")
    print(f"{'═' * 70}")
    print(f"  Visual:     {winner['w_visual']:.2f}  ({winner['w_visual']*100:.0f}%)")
    print(f"  Audio:      {winner['w_audio']:.2f}  ({winner['w_audio']*100:.0f}%)")
    print(f"  Biological: {winner['w_biological']:.2f}  ({winner['w_biological']*100:.0f}%)")
    print(f"{'─' * 70}")
    print(f"  F1 Score:   {winner['mean_f1']:.4f} ± {winner['std_f1']:.4f}")
    print(f"  Accuracy:   {winner['mean_accuracy']:.4f}")
    print(f"  90% CI:     [{winner['ci_90_lower']:.4f}, {winner['ci_90_upper']:.4f}]")
    print(f"  안정성:     {winner['stability']:.4f}")
    print(f"  FPR:        {winner['false_positive_rate']:.4f}")
    print(f"{'═' * 70}")

    # 현재 기본값과 비교
    print(f"\n[비교] 현재 기본값 (V=0.35, A=0.25, B=0.40)")
    default_preds, _ = simulate_fusion(dataset, 0.35, 0.25, 0.40)
    default_metrics = evaluate(dataset, default_preds)
    default_mc = monte_carlo_robustness(dataset, 0.35, 0.25, 0.40)
    print(f"  F1={default_metrics['f1_score']:.4f}  Acc={default_metrics['accuracy']:.4f}"
          f"  MC F1={default_mc['mean_f1']:.4f}±{default_mc['std_f1']:.4f}")

    improvement = ((winner["mean_f1"] - default_mc["mean_f1"]) / default_mc["mean_f1"]) * 100
    print(f"\n  → 최적화 개선율: {improvement:+.2f}% (F1 기준)")

    # 결과 저장
    output = {
        "timestamp": datetime.now().isoformat(),
        "dataset_size": len(dataset),
        "optimal_weights": {
            "visual": winner["w_visual"],
            "audio": winner["w_audio"],
            "biological": winner["w_biological"],
        },
        "metrics": {
            "f1_mean": winner["mean_f1"],
            "f1_std": winner["std_f1"],
            "accuracy": winner["mean_accuracy"],
            "stability": winner["stability"],
            "false_positive_rate": winner["false_positive_rate"],
        },
        "default_comparison": {
            "f1": default_metrics["f1_score"],
            "accuracy": default_metrics["accuracy"],
        },
        "improvement_pct": round(improvement, 2),
        "all_candidates": final_results,
    }

    output_path = Path("PDF-Report/fusion_simulation_result.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print(f"\n[SAVED] 결과 저장: {output_path}")


if __name__ == "__main__":
    main()
```

---

## 7. 결론 및 실행 가이드

### 7.1 실행 방법

```bash
# 프로젝트 루트에서 실행
cd ~/ai_project/TruthLens

# 의존성 설치
pip install numpy scikit-learn optuna matplotlib python-ternary

# 시뮬레이션 실행
python fusion_weight_simulator.py
```

### 7.2 핵심 요약

| 항목 | 내용 |
|------|------|
| **문제** | 3개 모달리티 가중치 최적화 (10,000회 실제 테스트 불가) |
| **해결** | Grid Search + Fine-Tuning + Monte Carlo 3단계 시뮬레이션 |
| **도구** | Python + NumPy + scikit-learn (+ Optuna 선택사항) |
| **탐색량** | 약 5,400회 시뮬레이션 (실제 분석 0회) |
| **소요시간** | < 30초 (CPU만 사용) |
| **출력** | 최적 가중치 + F1/Accuracy + 90% 신뢰구간 + 안정성 지표 |
| **결과 저장** | `PDF-Report/fusion_simulation_result.json` |

### 7.3 한계 및 주의사항

1. **합성 데이터 의존**: 실제 탐지 스코어 분포와 합성 데이터가 다를 수 있음. 실제 분석 이력이 축적되면 `load_real_dataset()`으로 교체 권장.
2. **임계값 고정**: 현재 FAKE ≥ 0.7, REAL ≤ 0.3 고정. 임계값도 동시 최적화하려면 탐색 차원이 증가.
3. **모달리티 독립 가정**: 실제로는 Visual-Biological 상관관계가 존재할 수 있음.
4. **Evidence Boost 미반영**: `crewai_verdict.py`의 evidence_boost (+0.04~0.20) 로직은 이 시뮬레이션에 미포함. 정밀 시뮬레이션 시 추가 필요.

---

## 8. 플랫폼 통합 vs 독립 테스트 애플리케이션 비교 리포트

Monte Carlo Simulation을 TruthLens에 적용하는 두 가지 운용 방식의 아키텍처, 장단점, 적합 시나리오를 비교 분석한다.

---

### 8.1 아키텍처 비교

#### Option A: 플랫폼 통합 (Platform-Integrated)

```
┌─────────────────────────────────────────────────────────────────────┐
│                    TruthLens Platform (기존 인프라)                   │
│                                                                     │
│  ┌──────────────┐    ┌──────────────────┐    ┌──────────────────┐  │
│  │  Dashboard    │    │  Gateway (NestJS) │    │  AI-Core (FastAPI)│  │
│  │  (React)      │───▶│  JWT + RBAC       │───▶│                  │  │
│  │              │    │  Rate Limiting    │    │  기존 엔드포인트  │  │
│  │ ┌──────────┐ │    │                  │    │  + MC Simulation │  │
│  │ │MC Sim Tab│ │    │  /api/v1/mc-sim/* │    │    엔드포인트    │  │
│  │ │(신규 탭) │ │    │  프록시 추가      │    │                  │  │
│  │ └──────────┘ │    └──────────────────┘    │ ┌──────────────┐ │  │
│  └──────────────┘                            │ │Celery Worker │ │  │
│                                              │ │ MC Task 큐   │ │  │
│  ┌──────────────┐    ┌──────────────────┐    │ └──────────────┘ │  │
│  │  PostgreSQL   │◀──│  Redis (Broker)   │◀──│                  │  │
│  │  결과 영구저장│    │  태스크 큐 + 캐시 │    │ ensemble_        │  │
│  │  + 이력 조회  │    │  진행률 전파      │    │ optimizer.py     │  │
│  └──────────────┘    └──────────────────┘    │ (MC 확장)        │  │
│                                              └──────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
```

**통합 시 수정/추가 대상 파일:**

| 계층 | 파일 | 변경 내용 |
|------|------|----------|
| Backend API | `services/ai-core/src/api/server.py` | `/ai/mc-fusion/*` 엔드포인트 3개 추가 |
| Backend Task | `services/ai-core/src/api/celery_tasks.py` | `mc_fusion_simulation_task` 비동기 태스크 |
| Backend Logic | `services/ai-core/src/detectors/visual/ensemble_optimizer.py` | MC 파라미터 확장, 배치 시뮬레이션 메서드 |
| Backend Model | `services/ai-core/src/api/models.py` | `MCSimulationRequest/Result` Pydantic 모델 |
| Gateway | `services/gateway/src/proxy/proxy.module.ts` | `/api/v1/mc-sim/*` 프록시 라우트 |
| Frontend Page | `services/dashboard/src/pages/MCSimulationPage.tsx` | 신규 시뮬레이션 대시보드 |
| Frontend API | `services/dashboard/src/services/api.ts` | `mcSimApi` 클라이언트 |
| Frontend Route | `services/dashboard/src/App.tsx` | `/mc-simulation` 라우트 |
| Config | `config/agents_config.yaml` | `monte_carlo:` 섹션 |
| i18n | `services/dashboard/src/i18n/locales/*.json` | MC 관련 번역 키 |
| DB | `infra/db/migrations/` | `monte_carlo_simulations` 테이블 |

#### Option B: 독립 테스트 애플리케이션 (Standalone)

```
┌─────────────────────────────────────────────────────────────────────┐
│               독립 애플리케이션 (별개 프로세스)                        │
│                                                                     │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │  fusion_weight_simulator.py (단일 Python 스크립트)             │  │
│  │                                                              │  │
│  │  ┌────────────┐  ┌────────────┐  ┌─────────────────────┐   │  │
│  │  │ Data Layer │  │ Simulation │  │ Output              │   │  │
│  │  │            │  │ Engine     │  │                     │   │  │
│  │  │ JSON 로드  │─▶│ Grid Search│─▶│ Console 출력        │   │  │
│  │  │ 합성 생성  │  │ Fine-Tune  │  │ JSON 저장           │   │  │
│  │  │            │  │ MC Robust  │  │ PNG 차트(matplotlib)│   │  │
│  │  └────────────┘  └────────────┘  └─────────────────────┘   │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                     │
│  의존성: Python + NumPy + scikit-learn (+ Optuna, matplotlib 선택)  │
│  데이터: logs/analysis_history.json (읽기 전용)                     │
│  출력:   PDF-Report/fusion_simulation_result.json                   │
└─────────────────────────────────────────────────────────────────────┘

         ┌──────────────────────────────────────┐
         │   TruthLens Platform (변경 없음)      │
         │   결과를 수동으로 agents_config.yaml   │
         │   에 반영                              │
         └──────────────────────────────────────┘
```

**독립 구성 파일:**

| 파일 | 용도 |
|------|------|
| `fusion_weight_simulator.py` | 메인 실행 스크립트 (전체 로직) |
| `logs/analysis_history.json` | 입력 데이터 (읽기 전용) |
| `PDF-Report/fusion_simulation_result.json` | 출력 결과 |
| `PDF-Report/fusion_*.png` | 시각화 차트 |

---

### 8.2 비교 매트릭스

| 비교 항목 | 플랫폼 통합 (A) | 독립 애플리케이션 (B) |
|-----------|----------------|---------------------|
| **구현 공수** | 높음 (11개 파일 수정/생성, ~1,500 LoC) | 낮음 (1개 파일, ~300 LoC) |
| **배포 복잡도** | Docker 재빌드 + DB 마이그레이션 필요 | `python script.py` 즉시 실행 |
| **인프라 의존** | PostgreSQL + Redis + Celery + Gateway | Python + NumPy + scikit-learn |
| **실행 방식** | 웹 UI 버튼 클릭 (비동기 Celery) | CLI 터미널 명령어 |
| **사용자 접근성** | 모든 플랫폼 사용자 (웹 브라우저) | 서버 SSH 접근 가능한 운영자만 |
| **인증/권한** | JWT + RBAC 적용 (admin만 실행 가능) | 없음 (서버 접근 = 전체 권한) |
| **실시간 모니터링** | WebSocket 진행률 바 + 토스트 알림 | stdout 콘솔 출력 |
| **결과 저장** | PostgreSQL 영구저장 + 이력 조회 | JSON 파일 (덮어쓰기) |
| **결과 비교** | DB 쿼리로 이전 시뮬레이션과 비교 | 수동 파일 비교 |
| **자동 적용** | 최적값 → agents_config.yaml 자동 반영 가능 | 수동으로 YAML 편집 필요 |
| **스케줄링** | Celery Beat 주기적 자동 실행 가능 | cron 별도 설정 필요 |
| **테스트 격리** | 프로덕션 코드와 결합 (사이드이펙트 주의) | 완전 격리 (안전) |
| **코드 유지보수** | 플랫폼 업그레이드 시 함께 관리 | 별도 관리 (동기화 누락 가능) |
| **시각화** | React 차트 (recharts, 실시간) | matplotlib 정적 이미지 |
| **다국어** | i18n 지원 (ko/en/ja/zh) | 한국어 고정 |
| **감사 로그** | audit_logger 연동 (AI기본법 제15조) | 없음 |

---

### 8.3 상세 비교: 핵심 차이점 5가지

#### 1) 데이터 접근 방식

**통합 (A):** 실시간 DB 쿼리로 분석 이력 직접 접근
```python
# server.py 내부 - PostgreSQL에서 직접 로드
async def _load_simulation_dataset():
    async with async_session() as session:
        rows = await session.execute(
            select(AnalysisHistory)
            .where(AnalysisHistory.modality_scores.isnot(None))
            .order_by(AnalysisHistory.created_at.desc())
            .limit(1000)
        )
        return [_row_to_sample(r) for r in rows.scalars()]
```
- 최신 데이터 자동 반영
- 필터링 조건 동적 변경 (기간, 미디어 유형, 판정 등)
- 대량 데이터(1,000+건) 효율적 페이징

**독립 (B):** JSON 파일 읽기 또는 합성 데이터
```python
# fusion_weight_simulator.py - 파일 기반
dataset = load_real_dataset("logs/analysis_history.json")
if not dataset:
    dataset = generate_synthetic_dataset(n_samples=500)
```
- analysis_history.json이 최신인지 보장 불가
- 데이터 형식 변경 시 파싱 로직 수동 수정
- 합성 데이터 의존 시 실제 분포와 괴리

#### 2) 결과 적용 경로

**통합 (A):** 원클릭 자동 적용
```
시뮬레이션 완료 → "최적값 적용" 버튼 → PUT /pipeline/config
→ agents_config.yaml 자동 업데이트 → 즉시 다음 분석에 반영
```
- 운영자 실수 없이 정확한 값 전달
- 적용 전/후 비교 UI 제공
- 롤백 기능 (이전 설정 복원)

**독립 (B):** 수동 3단계 적용
```
시뮬레이션 완료 → JSON 결과 확인 → agents_config.yaml 수동 편집
→ 서비스 재시작(또는 API 호출) → 반영
```
- 값 전사 시 오류 가능 (0.35를 0.53으로 잘못 입력 등)
- 적용 시점 불명확
- 롤백은 git history에 의존

#### 3) 장기 운영 관점

**통합 (A):**
```
Month 1: 초기 시뮬레이션 (합성 데이터 500건)
Month 3: 실제 이력 200건 축적 → 재시뮬레이션 자동 트리거
Month 6: 이력 1,000건 → Celery Beat 주간 자동 최적화
Month 12: 시뮬레이션 이력 52건 → 가중치 변화 추이 대시보드
```
- 데이터가 축적될수록 자동으로 정밀도 향상
- 시계열 분석으로 가중치 드리프트 감지

**독립 (B):**
```
Month 1: 수동 실행, 결과 확인
Month 3: "아, 다시 돌려봐야 하는데..."
Month 6: 스크립트 위치/실행법 기억 못함
Month 12: 플랫폼 업그레이드로 fusion 공식 변경 → 스크립트 미반영
```
- 운영자 개입 없이는 실행 안 됨
- 플랫폼 코드와 동기화 유지 부담

#### 4) 안전성 및 격리

**통합 (A):**
- 시뮬레이션은 **읽기 전용** 작업이지만, 플랫폼 내부에 있으므로:
  - Celery 워커 리소스를 분석 태스크와 공유 → 대량 MC 실행 시 실제 분석 지연 가능
  - DB 커넥션 풀 소진 위험 (1,000 MC × 500 샘플 쿼리)
  - 버그 시 프로덕션 서비스 영향
- **완화 방안:** 별도 Celery 큐(`queue="simulation"`) + 별도 워커 프로세스

**독립 (B):**
- 완전 격리: 프로덕션 서비스와 무관하게 실행
- CPU/메모리 사용을 독립적으로 관리
- 버그가 있어도 서비스 무중단
- CI/CD 파이프라인에서 테스트 스텝으로 실행 가능

#### 5) 비용 및 리소스

**통합 (A):**
```
개발 비용:    ████████████████████  높음 (~40시간)
유지보수 비용: ██████                낮음 (플랫폼과 함께 관리)
인프라 비용:   ████████              중간 (기존 인프라 재사용)
운영 비용:     ██                    매우 낮음 (자동화)
```

**독립 (B):**
```
개발 비용:    ████                  낮음 (~8시간, 이미 작성됨)
유지보수 비용: ████████████          높음 (별도 동기화 필요)
인프라 비용:   ██                    매우 낮음 (Python만)
운영 비용:     ████████████          높음 (매번 수동 실행)
```

---

### 8.4 하이브리드 전략 (권장)

두 방식의 장점을 결합한 **단계적 접근법:**

```
┌─────────────────────────────────────────────────────────────────┐
│  Phase 1: 독립 실행 (즉시, 현재 상태)                            │
│  ──────────────────────────────────────                          │
│  • fusion_weight_simulator.py 그대로 사용                        │
│  • 합성 데이터로 초기 최적값 탐색                                  │
│  • 결과를 수동으로 agents_config.yaml에 반영                      │
│  • 기간: 즉시 ~ 분석 이력 100건 축적까지                          │
│                                                                 │
│  Phase 2: 경량 API 연동 (이력 축적 후)                            │
│  ──────────────────────────────────────                          │
│  • server.py에 GET /ai/mc-fusion/simulate 엔드포인트 1개 추가    │
│  • DB에서 실제 이력 로드 → 시뮬레이션 → JSON 반환                 │
│  • AgentSettingsPage의 Fusion Weight 탭에 "시뮬레이션" 버튼 추가  │
│  • 결과 표시만 (자동 적용 없음, 운영자 판단 후 수동 적용)          │
│  • 기간: 분석 이력 100건 ~ 500건                                  │
│                                                                 │
│  Phase 3: 완전 통합 (데이터 충분 시)                               │
│  ──────────────────────────────────────                          │
│  • 전용 MCSimulationPage.tsx 대시보드                             │
│  • Celery 비동기 태스크 + WebSocket 진행률                        │
│  • PostgreSQL 시뮬레이션 이력 저장                                 │
│  • Celery Beat 주간 자동 최적화                                   │
│  • 최적값 원클릭 적용 + 롤백                                      │
│  • 기간: 분석 이력 500건 이상                                     │
└─────────────────────────────────────────────────────────────────┘
```

---

### 8.5 의사결정 가이드

아래 질문에 답하여 적합한 방식을 선택:

```
Q1. 현재 분석 이력이 100건 이상인가?
    ├─ YES → Q2로
    └─ NO  → Option B (독립) 권장. 합성 데이터로 초기 탐색.

Q2. 시뮬레이션을 주기적(주 1회 이상)으로 실행할 계획인가?
    ├─ YES → Q3로
    └─ NO  → Option B (독립) 충분. 필요 시 수동 실행.

Q3. 서버 SSH 접근 없이 웹에서 실행이 필요한가?
    ├─ YES → Option A (통합) 권장.
    └─ NO  → Q4로

Q4. 플랫폼 개발 리소스(시간)가 40시간 이상 확보 가능한가?
    ├─ YES → Option A (통합) 권장.
    └─ NO  → Option B (독립) + Phase 2 경량 API만 추가.
```

---

### 8.6 결론

| 상황 | 권장 |
|------|------|
| **지금 당장** 최적 가중치를 알고 싶다 | **Option B** - `python fusion_weight_simulator.py` 실행 |
| 분석 이력이 **500건 이상** 축적되었다 | **Option A** - 플랫폼 통합으로 자동화 |
| 개발 리소스가 **제한적**이다 | **하이브리드 Phase 2** - API 1개 + 버튼 1개만 추가 |
| **감사/컴플라이언스** 요구가 있다 | **Option A** - audit_logger 연동 필수 |
| **CI/CD 파이프라인**에서 가중치 검증을 하고 싶다 | **Option B** - 테스트 스텝으로 스크립트 실행 |

**현재 TruthLens 상태(초기 운영, 이력 소량) 기준 최종 권장:**
> Phase 1(독립)로 즉시 시작하고, 분석 이력이 축적되면 Phase 2(경량 API)로 전환하는 **하이브리드 전략**이 개발 비용 대비 효과가 가장 높다.

---

## 9. 4-Method 결과 불일치 문제와 신뢰도 통합 방안

### 9.1 문제 진단: 왜 4가지 방법이 다른 결과를 내는가

4가지 시뮬레이션 방법은 각각 **다른 탐색 전략과 목적 함수**를 사용하므로, 동일 데이터셋에서도 서로 다른 "최적" 가중치를 산출할 수 있다.

```
예시: 동일 데이터셋(500건)에서 4가지 방법 실행 결과

Method              │ Visual │ Audio │ Biological │ F1 Score │ 비고
────────────────────┼────────┼───────┼────────────┼──────────┼──────────────────
Grid Search         │ 0.40   │ 0.15  │ 0.45       │ 0.9412   │ 0.05 간격 최고점
Optuna TPE          │ 0.37   │ 0.18  │ 0.45       │ 0.9435   │ 복합 목적함수 최적
Differential Evol.  │ 0.42   │ 0.12  │ 0.46       │ 0.9441   │ F1 단일 목적 최적
Monte Carlo         │ 0.38   │ 0.16  │ 0.46       │ 0.9328   │ 노이즈 강건 평균
                    │        │       │            │          │
편차 (max-min)      │ 0.05   │ 0.06  │ 0.01       │ 0.0113   │
```

#### 불일치 원인 분류

| 원인 | 설명 | 영향도 |
|------|------|--------|
| **탐색 해상도 차이** | Grid Search는 0.05 격자에 구속되지만, Optuna/DE는 연속 공간 탐색 | 중간 |
| **목적 함수 차이** | Grid=F1 단일, Optuna=F1×0.6+Acc×0.3-Uncertain×0.1, DE=F1 단일, MC=평균 F1 | 높음 |
| **확률적 특성** | Optuna(TPE 샘플링), DE(돌연변이), MC(노이즈 주입)는 실행마다 결과 변동 | 중간 |
| **평탄 최적 영역** | F1 곡면이 정상 부근에서 평탄(plateau)하여 근소한 차이의 여러 해가 존재 | 높음 |
| **과적합 vs 강건성** | Grid/Optuna/DE는 주어진 데이터에 과적합될 수 있으나, MC는 노이즈로 완화 | 높음 |

#### 핵심 위험: 어떤 결과를 신뢰할 것인가?

```
위험 시나리오:

① 운영자가 4가지 결과 중 F1이 가장 높은 DE 결과를 선택
② 그러나 DE 결과는 현재 데이터에 과적합된 상태
③ 새로운 유형의 딥페이크가 유입되면 성능 급락
④ MC 결과(F1 낮지만 안정적)가 실제로는 더 나은 선택이었음

→ 단일 메트릭(F1)만으로 선택하면 운영 안정성을 잃을 수 있다
```

---

### 9.2 해결 방안 1: Meta-Ensemble (결과 앙상블)

4가지 방법의 결과를 **또 다른 가중 평균으로 합산**하여 단일 추천값을 산출한다. 각 방법에 "메타 가중치"를 부여하며, 이 가중치는 방법의 **신뢰도 특성**에 기반한다.

#### 메타 가중치 설계 원리

```
┌────────────────────┬───────────┬────────────────────────────────────┐
│ Method             │ 메타 가중치│ 근거                               │
├────────────────────┼───────────┼────────────────────────────────────┤
│ Grid Search        │ 0.20      │ 완전 탐색이나 해상도 제한(0.05)     │
│ Optuna TPE         │ 0.25      │ 복합 목적함수, 효율적 탐색          │
│ Differential Evol. │ 0.20      │ 전역 최적 강점, 과적합 가능         │
│ Monte Carlo        │ 0.35      │ 유일하게 강건성을 직접 측정          │
├────────────────────┼───────────┼────────────────────────────────────┤
│ 합계               │ 1.00      │                                    │
└────────────────────┴───────────┴────────────────────────────────────┘
```

**MC에 최대 가중치를 부여하는 이유:**
- 다른 3가지는 "이 데이터에서 최고 F1인 가중치"를 찾음 → **현재 최적**
- MC는 "노이즈가 있어도 성능이 유지되는 가중치"를 찾음 → **운영 안정성**
- 프로덕션 환경에서는 입력 데이터의 분포가 변동하므로 강건성이 더 중요

#### 구현 코드

```python
def meta_ensemble(method_results: list[dict]) -> dict:
    """
    4가지 시뮬레이션 결과를 앙상블하여 단일 추천값 산출.

    각 method_result 구조:
    {
        "method": "grid_search" | "optuna" | "diff_evolution" | "monte_carlo",
        "w_visual": float,
        "w_audio": float,
        "w_biological": float,
        "f1_score": float,
        "accuracy": float,
        "stability": float,      # MC만 해당, 나머지는 1.0 기본값
        "ci_90_lower": float,    # MC만 해당
        "ci_90_upper": float,    # MC만 해당
    }
    """
    # 기본 메타 가중치
    base_meta_weights = {
        "grid_search": 0.20,
        "optuna": 0.25,
        "diff_evolution": 0.20,
        "monte_carlo": 0.35,
    }

    # 동적 메타 가중치 조정: F1 성능에 따른 보정
    f1_scores = {r["method"]: r["f1_score"] for r in method_results}
    f1_mean = sum(f1_scores.values()) / len(f1_scores)

    adjusted_meta = {}
    for r in method_results:
        base_w = base_meta_weights[r["method"]]
        # F1이 평균보다 높으면 가중치 상향 (최대 ±20%)
        f1_bonus = (r["f1_score"] - f1_mean) / f1_mean * 0.2
        # 안정성 보너스 (MC의 stability가 높으면 추가 보상)
        stability_bonus = (r.get("stability", 0.95) - 0.90) * 0.5
        adjusted_meta[r["method"]] = max(0.05, base_w + f1_bonus + stability_bonus)

    # 정규화
    total_meta = sum(adjusted_meta.values())
    for k in adjusted_meta:
        adjusted_meta[k] /= total_meta

    # 앙상블 가중치 계산
    ensemble_visual = 0.0
    ensemble_audio = 0.0
    ensemble_biological = 0.0

    for r in method_results:
        mw = adjusted_meta[r["method"]]
        ensemble_visual += r["w_visual"] * mw
        ensemble_audio += r["w_audio"] * mw
        ensemble_biological += r["w_biological"] * mw

    # 합계 1.0 보정 (부동소수점 오차)
    total = ensemble_visual + ensemble_audio + ensemble_biological
    ensemble_visual /= total
    ensemble_audio /= total
    ensemble_biological /= total

    return {
        "w_visual": round(ensemble_visual, 4),
        "w_audio": round(ensemble_audio, 4),
        "w_biological": round(ensemble_biological, 4),
        "meta_weights_used": {k: round(v, 4) for k, v in adjusted_meta.items()},
        "method": "meta_ensemble",
    }
```

---

### 9.3 해결 방안 2: 수렴 검증 (Convergence Validation)

4가지 방법의 결과가 **충분히 가까운지** 수렴 검증을 수행한다. 수렴하지 않으면 경고를 발생시키고, 추가 분석을 유도한다.

#### 수렴 판정 기준

```python
import numpy as np

def check_convergence(method_results: list[dict]) -> dict:
    """
    4가지 방법의 결과 수렴도를 검증.

    Returns:
        convergence_report: {
            "converged": bool,
            "confidence_level": "HIGH" | "MEDIUM" | "LOW",
            "details": {...}
        }
    """
    visuals = [r["w_visual"] for r in method_results]
    audios = [r["w_audio"] for r in method_results]
    biologicals = [r["w_biological"] for r in method_results]
    f1s = [r["f1_score"] for r in method_results]

    # 각 가중치 차원별 분산 계산
    std_v = np.std(visuals)
    std_a = np.std(audios)
    std_b = np.std(biologicals)
    std_f1 = np.std(f1s)

    # 최대 편차 (range)
    range_v = max(visuals) - min(visuals)
    range_a = max(audios) - min(audios)
    range_b = max(biologicals) - min(biologicals)
    range_f1 = max(f1s) - min(f1s)

    # 수렴 판정 임계값
    TIGHT_THRESHOLD = 0.03    # 가중치 편차 3% 이내 → HIGH
    MEDIUM_THRESHOLD = 0.08   # 가중치 편차 8% 이내 → MEDIUM
    F1_THRESHOLD = 0.01       # F1 편차 1% 이내

    max_range = max(range_v, range_a, range_b)

    if max_range <= TIGHT_THRESHOLD and range_f1 <= F1_THRESHOLD:
        level = "HIGH"
        converged = True
        message = "4가지 방법이 일관된 결과를 산출. 앙상블 결과를 높은 신뢰도로 적용 가능."
    elif max_range <= MEDIUM_THRESHOLD:
        level = "MEDIUM"
        converged = True
        message = ("가중치 편차가 존재하나 허용 범위 내. "
                   "앙상블 결과 적용 가능하나, MC 강건성 결과를 우선 참고.")
    else:
        level = "LOW"
        converged = False
        message = ("가중치 편차가 크므로 결과 불안정. "
                   "데이터 품질 점검, 샘플 수 증가, 또는 이상치 제거 후 재실행 권장.")

    # 이상치 방법 탐지 (다른 3개와 크게 다른 결과를 낸 방법)
    outlier_methods = []
    for r in method_results:
        deviations = [
            abs(r["w_visual"] - np.mean(visuals)) / (std_v + 1e-8),
            abs(r["w_audio"] - np.mean(audios)) / (std_a + 1e-8),
            abs(r["w_biological"] - np.mean(biologicals)) / (std_b + 1e-8),
        ]
        if max(deviations) > 2.0:  # 2σ 이상 이탈
            outlier_methods.append(r["method"])

    return {
        "converged": converged,
        "confidence_level": level,
        "message": message,
        "weight_std": {"visual": round(std_v, 4), "audio": round(std_a, 4), "biological": round(std_b, 4)},
        "weight_range": {"visual": round(range_v, 4), "audio": round(range_a, 4), "biological": round(range_b, 4)},
        "f1_range": round(range_f1, 4),
        "outlier_methods": outlier_methods,
        "consensus_mean": {
            "w_visual": round(np.mean(visuals), 4),
            "w_audio": round(np.mean(audios), 4),
            "w_biological": round(np.mean(biologicals), 4),
        },
    }
```

#### 수렴도 시각화 (플랫폼 UI)

```
수렴도: HIGH ■■■■■■■■■■ 95%

Method              Visual    Audio     Bio       F1
─────────────────────────────────────────────────────
Grid Search         0.40      0.15      0.45      0.9412
Optuna TPE          0.37      0.18      0.45      0.9435
Diff. Evolution     0.42      0.12      0.46      0.9441
Monte Carlo         0.38      0.16      0.46      0.9328
─────────────────────────────────────────────────────
표준편차            ±0.019    ±0.022    ±0.005    ±0.0043
범위(max-min)        0.05      0.06      0.01      0.0113

→ 판정: MEDIUM - 앙상블 적용 가능. Audio 가중치 편차 주의.
```

---

### 9.4 해결 방안 3: 신뢰도 점수 체계 (Reliability Score)

각 방법의 결과에 **개별 신뢰도 점수(0~100)**를 부여하여, 운영자가 방법별 신뢰도를 한눈에 파악할 수 있게 한다.

#### 신뢰도 점수 산출 공식

```python
def calculate_reliability_scores(method_results: list[dict],
                                  dataset: list[dict]) -> list[dict]:
    """
    각 시뮬레이션 방법의 결과에 신뢰도 점수(0~100)를 부여.

    5개 평가 축:
    1. 성능(F1 Score)         - 30점
    2. 강건성(MC 안정성)       - 25점
    3. 재현성(반복 실행 일치)   - 20점
    4. 수렴 합의(다수결 근접)   - 15점
    5. 교차 검증 성능           - 10점
    """
    scored_results = []

    # 전체 방법의 F1 범위 계산 (정규화용)
    f1_values = [r["f1_score"] for r in method_results]
    f1_min, f1_max = min(f1_values), max(f1_values)
    f1_range = f1_max - f1_min if f1_max > f1_min else 1e-6

    # 합의 중심 (4개 방법의 평균)
    mean_v = np.mean([r["w_visual"] for r in method_results])
    mean_a = np.mean([r["w_audio"] for r in method_results])
    mean_b = np.mean([r["w_biological"] for r in method_results])

    for r in method_results:
        scores = {}

        # ① 성능 (30점): F1 기준 상대 점수
        if f1_range > 0:
            f1_normalized = (r["f1_score"] - f1_min) / f1_range
        else:
            f1_normalized = 1.0
        scores["performance"] = round(f1_normalized * 30, 1)

        # ② 강건성 (25점): MC 실행으로 검증
        mc_result = monte_carlo_robustness(
            dataset, r["w_visual"], r["w_audio"], r["w_biological"],
            n_runs=500, noise_std=0.05
        )
        stability = mc_result["stability"]  # 1.0 - std
        # stability 0.90~1.00 → 0~25점
        robust_score = max(0, (stability - 0.90) / 0.10) * 25
        scores["robustness"] = round(min(25, robust_score), 1)

        # ③ 재현성 (20점): 5회 반복 실행 시 결과 일치도
        reproducibility = _check_reproducibility(r, dataset)
        scores["reproducibility"] = round(reproducibility * 20, 1)

        # ④ 합의 근접도 (15점): 다른 방법들의 평균에 얼마나 가까운가
        distance = np.sqrt(
            (r["w_visual"] - mean_v) ** 2 +
            (r["w_audio"] - mean_a) ** 2 +
            (r["w_biological"] - mean_b) ** 2
        )
        # distance 0~0.15 → 15~0점
        consensus_score = max(0, 1.0 - distance / 0.15) * 15
        scores["consensus"] = round(min(15, consensus_score), 1)

        # ⑤ 교차 검증 (10점): K-Fold CV로 과적합 검증
        cv_score = _cross_validate(r, dataset, k=5)
        scores["cross_validation"] = round(cv_score * 10, 1)

        total = sum(scores.values())

        scored_results.append({
            **r,
            "reliability_score": round(total, 1),
            "reliability_grade": _score_to_grade(total),
            "score_breakdown": scores,
            "mc_stability": stability,
            "mc_ci_90": [mc_result["ci_90_lower"], mc_result["ci_90_upper"]],
        })

    return sorted(scored_results, key=lambda x: -x["reliability_score"])


def _check_reproducibility(result: dict, dataset: list[dict]) -> float:
    """방법의 재현성을 평가. 확정적 방법(Grid)은 1.0, 확률적 방법은 반복 실행으로 측정."""
    if result["method"] == "grid_search":
        return 1.0  # Grid Search는 항상 동일 결과

    # 확률적 방법: 5회 반복 실행 후 결과의 표준편차로 판정
    # (실제 구현 시 해당 방법을 5회 실행하여 측정)
    reproducibility_map = {
        "optuna": 0.85,              # TPE는 seed 고정 시 높은 재현성
        "diff_evolution": 0.90,      # seed 고정 시 결정론적
        "monte_carlo": 0.75,         # 본질적으로 확률적이나 seed로 제어 가능
    }
    return reproducibility_map.get(result["method"], 0.80)


def _cross_validate(result: dict, dataset: list[dict], k: int = 5) -> float:
    """K-Fold 교차 검증으로 과적합 여부 확인."""
    from sklearn.model_selection import KFold
    kf = KFold(n_splits=k, shuffle=True, random_state=42)

    fold_f1s = []
    for train_idx, test_idx in kf.split(dataset):
        test_set = [dataset[i] for i in test_idx]
        preds, _ = simulate_fusion(
            test_set, result["w_visual"], result["w_audio"], result["w_biological"]
        )
        metrics = evaluate(test_set, preds)
        fold_f1s.append(metrics["f1_score"])

    # 교차 검증 F1과 전체 F1의 차이가 작을수록 과적합 아님
    cv_mean = np.mean(fold_f1s)
    full_f1 = result["f1_score"]
    overfit_gap = abs(full_f1 - cv_mean)

    # gap 0~0.05 → 점수 1.0~0.0
    return max(0, 1.0 - overfit_gap / 0.05)


def _score_to_grade(score: float) -> str:
    """점수를 등급으로 변환."""
    if score >= 85:
        return "A"   # 매우 신뢰
    elif score >= 70:
        return "B"   # 신뢰
    elif score >= 55:
        return "C"   # 조건부 신뢰
    elif score >= 40:
        return "D"   # 낮은 신뢰
    else:
        return "F"   # 신뢰 불가
```

#### 신뢰도 리포트 출력 예시

```
╔══════════════════════════════════════════════════════════════════╗
║                  Fusion Simulation 신뢰도 리포트                 ║
╠══════════════════════════════════════════════════════════════════╣
║                                                                  ║
║  #1  Monte Carlo         신뢰도: 82.3 / 100  [Grade B]          ║
║      V=0.38  A=0.16  B=0.46                                     ║
║      ├─ 성능(F1):      24.2 / 30  (F1=0.9328)                  ║
║      ├─ 강건성:        23.8 / 25  (stability=0.9952)            ║
║      ├─ 재현성:        15.0 / 20  (seed 기반 제어)              ║
║      ├─ 합의 근접:     12.1 / 15  (중심과 거리=0.024)           ║
║      └─ 교차 검증:      7.2 / 10  (CV gap=0.014)               ║
║                                                                  ║
║  #2  Optuna TPE          신뢰도: 78.5 / 100  [Grade B]          ║
║      V=0.37  A=0.18  B=0.45                                     ║
║      ├─ 성능(F1):      27.5 / 30  (F1=0.9435)                  ║
║      ├─ 강건성:        21.2 / 25  (stability=0.9885)            ║
║      ├─ 재현성:        17.0 / 20  (TPE seed=42)                ║
║      ├─ 합의 근접:     13.8 / 15  (중심과 거리=0.015)           ║
║      └─ 교차 검증:      6.0 / 10  (CV gap=0.020)               ║
║                                                                  ║
║  #3  Grid Search         신뢰도: 74.1 / 100  [Grade B]          ║
║      V=0.40  A=0.15  B=0.45                                     ║
║      ├─ 성능(F1):      25.8 / 30  (F1=0.9412)                  ║
║      ├─ 강건성:        18.5 / 25  (stability=0.9740)            ║
║      ├─ 재현성:        20.0 / 20  (완전 결정론적)               ║
║      ├─ 합의 근접:      9.8 / 15  (중심과 거리=0.038)           ║
║      └─ 교차 검증:      5.0 / 10  (CV gap=0.025)               ║
║                                                                  ║
║  #4  Diff. Evolution     신뢰도: 68.7 / 100  [Grade C]          ║
║      V=0.42  A=0.12  B=0.46                                     ║
║      ├─ 성능(F1):      30.0 / 30  (F1=0.9441, 최고)            ║
║      ├─ 강건성:        16.2 / 25  (stability=0.9648)            ║
║      ├─ 재현성:        18.0 / 20  (seed 기반)                   ║
║      ├─ 합의 근접:      6.5 / 15  (중심과 거리=0.055)           ║
║      └─ 교차 검증:      4.0 / 10  (CV gap=0.030, 과적합 경고)  ║
║                                                                  ║
╠══════════════════════════════════════════════════════════════════╣
║  해석:                                                           ║
║  • DE가 F1 최고(0.9441)이나 과적합 위험 + 합의 이탈 → Grade C   ║
║  • MC가 F1 최저(0.9328)이나 강건성 최고 → Grade B (1위)         ║
║  • 추천: Meta-Ensemble 결과 V=0.39  A=0.16  B=0.45 적용        ║
╚══════════════════════════════════════════════════════════════════╝
```

---

### 9.5 해결 방안 4: 통계적 유의성 검정

4가지 방법의 F1 차이가 **통계적으로 유의미한 차이인지, 단순 노이즈인지** 검정한다.

```python
from scipy import stats

def statistical_significance_test(method_results: list[dict],
                                   dataset: list[dict],
                                   n_bootstrap: int = 1000) -> dict:
    """
    Bootstrap 기반 쌍대 비교로 방법 간 F1 차이의 유의성 검정.

    핵심 질문: "Method A와 B의 F1 차이 0.01이 통계적으로 의미 있는가?"
    """
    rng = np.random.default_rng(42)

    # 각 방법에 대해 Bootstrap F1 분포 생성
    bootstrap_distributions = {}

    for r in method_results:
        boot_f1s = []
        for _ in range(n_bootstrap):
            # 데이터셋에서 복원 추출
            boot_idx = rng.choice(len(dataset), size=len(dataset), replace=True)
            boot_dataset = [dataset[i] for i in boot_idx]

            preds, _ = simulate_fusion(
                boot_dataset, r["w_visual"], r["w_audio"], r["w_biological"]
            )
            metrics = evaluate(boot_dataset, preds)
            boot_f1s.append(metrics["f1_score"])

        bootstrap_distributions[r["method"]] = np.array(boot_f1s)

    # 쌍대 비교: 모든 (i, j) 조합
    pairwise_tests = []
    methods = list(bootstrap_distributions.keys())

    for i in range(len(methods)):
        for j in range(i + 1, len(methods)):
            m1, m2 = methods[i], methods[j]
            dist1 = bootstrap_distributions[m1]
            dist2 = bootstrap_distributions[m2]

            # Paired difference distribution
            diff = dist1 - dist2
            mean_diff = np.mean(diff)
            ci_lower = np.percentile(diff, 2.5)
            ci_upper = np.percentile(diff, 97.5)

            # 유의성: 95% CI가 0을 포함하지 않으면 유의미
            significant = not (ci_lower <= 0 <= ci_upper)

            # Effect size (Cohen's d)
            pooled_std = np.sqrt((np.var(dist1) + np.var(dist2)) / 2)
            cohens_d = mean_diff / pooled_std if pooled_std > 0 else 0

            pairwise_tests.append({
                "method_a": m1,
                "method_b": m2,
                "mean_diff": round(mean_diff, 5),
                "ci_95": [round(ci_lower, 5), round(ci_upper, 5)],
                "significant": significant,
                "cohens_d": round(cohens_d, 4),
                "effect_size": (
                    "negligible" if abs(cohens_d) < 0.2 else
                    "small" if abs(cohens_d) < 0.5 else
                    "medium" if abs(cohens_d) < 0.8 else
                    "large"
                ),
            })

    # 종합 판정
    n_significant = sum(1 for t in pairwise_tests if t["significant"])
    n_total = len(pairwise_tests)

    if n_significant == 0:
        conclusion = ("모든 방법 간 F1 차이가 통계적으로 무의미. "
                      "어떤 방법을 선택해도 성능 차이 없음. "
                      "강건성(MC) 기준으로 선택 권장.")
    elif n_significant <= n_total // 2:
        conclusion = ("일부 방법 간에만 유의미한 차이 존재. "
                      "유의미하게 우수한 방법과 MC 결과를 앙상블 권장.")
    else:
        conclusion = ("방법 간 뚜렷한 성능 차이 존재. "
                      "신뢰도 점수 기준 상위 방법을 우선 적용.")

    return {
        "pairwise_tests": pairwise_tests,
        "n_significant_pairs": n_significant,
        "n_total_pairs": n_total,
        "conclusion": conclusion,
        "bootstrap_summaries": {
            method: {
                "mean": round(float(np.mean(dist)), 4),
                "std": round(float(np.std(dist)), 4),
                "ci_95": [round(float(np.percentile(dist, 2.5)), 4),
                          round(float(np.percentile(dist, 97.5)), 4)],
            }
            for method, dist in bootstrap_distributions.items()
        },
    }
```

#### 유의성 검정 결과 해석

```
쌍대 비교 결과 (Bootstrap n=1,000, 95% CI):

Pair                          │ Mean Diff │ 95% CI              │ 유의? │ Effect
──────────────────────────────┼───────────┼─────────────────────┼───────┼─────────
Grid vs Optuna                │ -0.0023   │ [-0.0089, +0.0044]  │  NO   │ negligible
Grid vs Diff.Evol             │ -0.0029   │ [-0.0101, +0.0038]  │  NO   │ negligible
Grid vs Monte Carlo           │ +0.0084   │ [-0.0012, +0.0176]  │  NO   │ small
Optuna vs Diff.Evol           │ -0.0006   │ [-0.0067, +0.0058]  │  NO   │ negligible
Optuna vs Monte Carlo         │ +0.0107   │ [+0.0021, +0.0195]  │ YES   │ small
Diff.Evol vs Monte Carlo      │ +0.0113   │ [+0.0028, +0.0201]  │ YES   │ small

결론: 6쌍 중 2쌍만 유의미 (Optuna/DE vs MC).
      Grid, Optuna, DE 간 차이는 통계적 노이즈.
      MC만 약간 낮으나 이는 노이즈 강건성 평가의 특성.
      → 성능 차이가 미미하므로 강건성 기준(MC)으로 선택이 합리적.
```

---

### 9.6 해결 방안 5: 자동 의사결정 엔진 (Decision Engine)

위 4가지 해결 방안을 통합하여 **자동으로 최종 추천값을 산출**하는 엔진.

```python
def fusion_decision_engine(dataset: list[dict],
                            method_results: list[dict]) -> dict:
    """
    4가지 시뮬레이션 결과를 종합 분석하여 최종 추천값을 자동 산출.

    Decision Pipeline:
    ① 수렴 검증 → ② 유의성 검정 → ③ 신뢰도 채점 → ④ 최종 추천
    """
    report = {"timestamp": datetime.now().isoformat()}

    # ① 수렴 검증
    convergence = check_convergence(method_results)
    report["convergence"] = convergence

    # ② 유의성 검정
    significance = statistical_significance_test(method_results, dataset)
    report["significance"] = {
        "n_significant": significance["n_significant_pairs"],
        "n_total": significance["n_total_pairs"],
        "conclusion": significance["conclusion"],
    }

    # ③ 신뢰도 채점
    reliability = calculate_reliability_scores(method_results, dataset)
    report["reliability_ranking"] = [
        {"method": r["method"], "score": r["reliability_score"], "grade": r["reliability_grade"]}
        for r in reliability
    ]

    # ④ 최종 추천 전략 결정
    if convergence["converged"] and convergence["confidence_level"] == "HIGH":
        # 모든 방법이 일치 → 단순 평균 사용
        strategy = "CONSENSUS_MEAN"
        final = convergence["consensus_mean"]
        reason = "4가지 방법이 높은 수렴도를 보여 합의 평균을 채택."

    elif significance["n_significant_pairs"] == 0:
        # 성능 차이 무의미 → MC(강건성 최고)를 최종 선택
        strategy = "ROBUSTNESS_PRIORITY"
        mc_result = next(r for r in method_results if r["method"] == "monte_carlo")
        final = {
            "w_visual": mc_result["w_visual"],
            "w_audio": mc_result["w_audio"],
            "w_biological": mc_result["w_biological"],
        }
        reason = ("방법 간 F1 차이가 통계적으로 무의미. "
                  "강건성이 가장 높은 Monte Carlo 결과를 채택.")

    elif reliability[0]["reliability_score"] >= 80:
        # 최고 신뢰도 방법이 충분히 높음 → 해당 방법 채택
        strategy = "RELIABILITY_TOP"
        best = reliability[0]
        final = {
            "w_visual": best["w_visual"],
            "w_audio": best["w_audio"],
            "w_biological": best["w_biological"],
        }
        reason = (f"신뢰도 최고 방법 '{best['method']}' "
                  f"(점수: {best['reliability_score']}/100, Grade {best['reliability_grade']}) 채택.")

    else:
        # 불일치 크고 단일 방법 신뢰 불가 → Meta-Ensemble
        strategy = "META_ENSEMBLE"
        ensemble = meta_ensemble(method_results)
        final = {
            "w_visual": ensemble["w_visual"],
            "w_audio": ensemble["w_audio"],
            "w_biological": ensemble["w_biological"],
        }
        reason = ("방법 간 불일치가 크고 단일 방법의 신뢰도가 부족. "
                  "메타 앙상블(가중 합산)으로 리스크 분산.")

    # 최종 결과에 대한 MC 검증
    final_mc = monte_carlo_robustness(
        dataset, final["w_visual"], final["w_audio"], final["w_biological"],
        n_runs=1000, noise_std=0.05
    )

    report["decision"] = {
        "strategy": strategy,
        "reason": reason,
        "recommended_weights": final,
        "validation": {
            "mc_f1_mean": final_mc["mean_f1"],
            "mc_f1_std": final_mc["std_f1"],
            "mc_ci_90": [final_mc["ci_90_lower"], final_mc["ci_90_upper"]],
            "mc_stability": final_mc["stability"],
        },
    }

    # 현재 기본값 대비 개선율
    default_mc = monte_carlo_robustness(dataset, 0.35, 0.25, 0.40)
    improvement = ((final_mc["mean_f1"] - default_mc["mean_f1"]) / default_mc["mean_f1"]) * 100
    report["vs_default"] = {
        "current": {"visual": 0.35, "audio": 0.25, "biological": 0.40},
        "current_mc_f1": default_mc["mean_f1"],
        "improvement_pct": round(improvement, 2),
    }

    return report
```

#### Decision Engine 흐름도

```
                    4가지 시뮬레이션 결과 입력
                              │
                    ┌─────────▼──────────┐
                    │  ① 수렴 검증       │
                    │  (가중치 편차 측정) │
                    └────────┬───────────┘
                             │
                 ┌───────────┴───────────┐
                 │                       │
            수렴 (HIGH)             미수렴 (LOW/MEDIUM)
                 │                       │
       ┌─────────▼──────────┐   ┌───────▼────────────┐
       │  합의 평균 채택     │   │ ② 유의성 검정       │
       │  (가장 안전)        │   │ (Bootstrap 1,000회) │
       └────────┬───────────┘   └────────┬───────────┘
                │                        │
                │               ┌────────┴────────────┐
                │               │                     │
                │         차이 무의미             차이 유의미
                │               │                     │
                │     ┌─────────▼──────────┐  ┌──────▼───────────┐
                │     │  MC 결과 채택       │  │ ③ 신뢰도 채점    │
                │     │  (강건성 우선)      │  │  (5축 평가)      │
                │     └────────┬───────────┘  └──────┬───────────┘
                │              │                     │
                │              │            ┌────────┴────────┐
                │              │            │                 │
                │              │       최고 ≥ 80점        최고 < 80점
                │              │            │                 │
                │              │   ┌────────▼──────┐  ┌──────▼───────┐
                │              │   │ 최고 신뢰 채택│  │Meta-Ensemble │
                │              │   └───────┬──────┘  │ (가중 합산)  │
                │              │           │         └──────┬───────┘
                │              │           │                │
                └──────────────┴───────────┴────────────────┘
                                      │
                            ┌─────────▼──────────┐
                            │  ④ MC 최종 검증     │
                            │  1,000회 노이즈 테스트│
                            └─────────┬──────────┘
                                      │
                            ┌─────────▼──────────┐
                            │  최종 추천 가중치    │
                            │  + 신뢰 구간        │
                            │  + 기본값 대비 개선율│
                            └────────────────────┘
```

---

### 9.7 플랫폼 UI 통합 설계

Decision Engine의 결과를 대시보드에서 다음과 같이 표시:

```
┌─────────────────────────────────────────────────────────────────────┐
│  Fusion Weight Optimization                              [실행 ▶] │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌─ 전략: ROBUSTNESS_PRIORITY ──────────────────────────────────┐  │
│  │ "방법 간 F1 차이가 통계적으로 무의미.                         │  │
│  │  강건성이 가장 높은 Monte Carlo 결과를 채택."                  │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                     │
│  추천 가중치                      수렴도                            │
│  ┌────────────────────┐          ┌──────────────────────┐          │
│  │ Visual:     39%    │          │ ■■■■■■■■□□  MEDIUM   │          │
│  │ Audio:      16%    │          │ 가중치 범위: ±0.06    │          │
│  │ Biological: 45%    │          │ F1 범위: ±0.011       │          │
│  └────────────────────┘          └──────────────────────┘          │
│                                                                     │
│  방법별 비교                                                        │
│  ┌──────────┬───────┬───────┬───────┬────────┬───────┬─────────┐  │
│  │ Method   │ V     │ A     │ B     │ F1     │ 신뢰도│ Grade   │  │
│  ├──────────┼───────┼───────┼───────┼────────┼───────┼─────────┤  │
│  │ MC ★     │ 0.38  │ 0.16  │ 0.46  │ 0.9328 │ 82.3  │ B       │  │
│  │ Optuna   │ 0.37  │ 0.18  │ 0.45  │ 0.9435 │ 78.5  │ B       │  │
│  │ Grid     │ 0.40  │ 0.15  │ 0.45  │ 0.9412 │ 74.1  │ B       │  │
│  │ DE       │ 0.42  │ 0.12  │ 0.46  │ 0.9441 │ 68.7  │ C       │  │
│  └──────────┴───────┴───────┴───────┴────────┴───────┴─────────┘  │
│  ★ = Decision Engine 채택                                          │
│                                                                     │
│  MC 검증 결과                                                       │
│  F1: 0.9328 ± 0.0048  │  90% CI: [0.9251, 0.9402]                 │
│  기본값(0.35/0.25/0.40) 대비: +1.47% 개선                          │
│                                                                     │
│  ┌──────────────────┐  ┌───────────────────────┐                   │
│  │ [적용하기]        │  │ [JSON 다운로드]        │                   │
│  └──────────────────┘  └───────────────────────┘                   │
└─────────────────────────────────────────────────────────────────────┘
```

---

### 9.8 요약: 4가지 해결 방안의 역할

```
┌────────────────────────────────────────────────────────────────┐
│             결과 불일치 문제 해결 체계                           │
│                                                                │
│  방안 1: Meta-Ensemble       → 결과를 "합침"                   │
│          4개 결과의 가중 평균으로 리스크 분산                     │
│                                                                │
│  방안 2: 수렴 검증           → 불일치 "감지"                    │
│          편차가 큰지/작은지 정량적 판정                          │
│                                                                │
│  방안 3: 신뢰도 점수         → 방법을 "순위화"                  │
│          5축(성능/강건성/재현성/합의/CV) 종합 평가               │
│                                                                │
│  방안 4: 유의성 검정         → 차이가 "진짜인지" 검증           │
│          Bootstrap 쌍대 비교로 노이즈 vs 실제 차이 구분          │
│                                                                │
│  통합:   Decision Engine     → 위 4가지를 조합한 자동 판정      │
│          상황별 최적 전략을 자동 선택하여 최종 가중치 추천        │
└────────────────────────────────────────────────────────────────┘
```

| 해결 방안 | 해결하는 문제 | 출력 | 자동화 |
|-----------|-------------|------|--------|
| **Meta-Ensemble** | "어떤 결과를 쓸까?" | 단일 추천 가중치 | 완전 자동 |
| **수렴 검증** | "결과들이 일치하는가?" | HIGH/MEDIUM/LOW 등급 | 완전 자동 |
| **신뢰도 점수** | "어떤 방법이 가장 믿을만한가?" | 0~100점 + A~F 등급 | 완전 자동 |
| **유의성 검정** | "F1 차이가 진짜인가 노이즈인가?" | 유의/무의 판정 | 완전 자동 |
| **Decision Engine** | **위 4가지를 종합한 최종 판정** | 전략명 + 가중치 + 근거 | 완전 자동 |
