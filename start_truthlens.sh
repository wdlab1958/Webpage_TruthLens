#!/bin/bash
#============================================================================
# TruthLens Startup Script
#
# Architecture:
#   Frontend (Vite:7001) ──proxy──▶ Backend (FastAPI:8000)
#
#   /api/v1/*  →  Vite proxy rewrite  →  AI Core endpoints
#   /ws/*      →  WebSocket proxy     →  AI Core WebSocket
#
# Usage:
#   ./start_truthlens.sh          # Start all + open Firefox
#   ./start_truthlens.sh --stop   # Stop all running services
#============================================================================

set -e

PROJECT_ROOT="$(cd "$(dirname "$0")" && pwd)"
AI_CORE_DIR="$PROJECT_ROOT/services/ai-core"
DASHBOARD_DIR="$PROJECT_ROOT/services/dashboard"

# Auto-detect backend port: prefer 8000, fallback to 8002 if 8000 is occupied
if lsof -i :8000 -sTCP:LISTEN >/dev/null 2>&1; then
    BACKEND_PORT=8002
else
    BACKEND_PORT=8000
fi
# Allow override: BACKEND_PORT=9000 ./start_truthlens.sh
BACKEND_PORT=${BACKEND_PORT:-8000}
FRONTEND_PORT=7001
FRONTEND_URL="http://localhost:$FRONTEND_PORT"
BACKEND_URL="http://localhost:$BACKEND_PORT"
export BACKEND_PORT  # pass to vite.config.ts

LOG_DIR="$PROJECT_ROOT/logs"
mkdir -p "$LOG_DIR"
BACKEND_LOG="$LOG_DIR/ai-core.log"
FRONTEND_LOG="$LOG_DIR/dashboard.log"

#--- Color helpers ---------------------------------------------------------
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
DIM='\033[2m'
NC='\033[0m'

info()  { echo -e "${CYAN}[INFO]${NC}  $1"; }
ok()    { echo -e "${GREEN}[ OK ]${NC}  $1"; }
warn()  { echo -e "${YELLOW}[WARN]${NC}  $1"; }
fail()  { echo -e "${RED}[FAIL]${NC}  $1"; }

#--- Stop mode -------------------------------------------------------------
if [ "$1" = "--stop" ]; then
    echo ""
    info "Stopping TruthLens services..."
    for port in $BACKEND_PORT $FRONTEND_PORT; do
        pids=$(lsof -ti :"$port" 2>/dev/null || true)
        if [ -n "$pids" ]; then
            echo "$pids" | xargs kill 2>/dev/null || true
            ok "Port $port stopped"
        fi
    done
    echo ""
    exit 0
fi

#--- Kill existing processes on target ports --------------------------------
kill_port() {
    local port=$1
    local pids
    pids=$(lsof -ti :"$port" 2>/dev/null || true)
    if [ -n "$pids" ]; then
        warn "Port $port in use — stopping (PID: $(echo $pids | tr '\n' ' '))"
        echo "$pids" | xargs kill -9 2>/dev/null || true
        sleep 1
    fi
}

#--- Wait until a port is listening -----------------------------------------
wait_for_port() {
    local port=$1
    local name=$2
    local max_wait=$3
    local elapsed=0

    printf "  ${DIM}Waiting for %s...${NC}" "$name"
    while ! lsof -i :"$port" -sTCP:LISTEN >/dev/null 2>&1; do
        if [ $elapsed -ge $max_wait ]; then
            echo ""
            fail "$name failed to start within ${max_wait}s"
            fail "Check log: $4"
            return 1
        fi
        sleep 1
        elapsed=$((elapsed + 1))
    done
    echo -e "\r\033[K"
    ok "$name is ready  ${DIM}(port $port, ${elapsed}s)${NC}"
}

#--- Verify a single API endpoint -------------------------------------------
check_endpoint() {
    local label=$1
    local frontend_path=$2
    local method=${3:-GET}
    local status

    status=$(curl -s -o /dev/null -w "%{http_code}" -X "$method" \
             "${FRONTEND_URL}${frontend_path}" 2>/dev/null || echo "000")

    if [ "$status" = "000" ]; then
        printf "  ${RED}✗${NC}  %-28s → %-3s  ${DIM}(connection failed)${NC}\n" "$label" "$status"
        return 1
    elif [ "$status" -ge 200 ] && [ "$status" -lt 500 ]; then
        printf "  ${GREEN}✓${NC}  %-28s → ${GREEN}%-3s${NC}\n" "$label" "$status"
        return 0
    else
        printf "  ${YELLOW}△${NC}  %-28s → ${YELLOW}%-3s${NC}\n" "$label" "$status"
        return 0
    fi
}

#--- Cleanup on exit --------------------------------------------------------
cleanup() {
    echo ""
    info "Shutting down TruthLens..."
    [ -n "$BACKEND_PID" ]  && kill "$BACKEND_PID"  2>/dev/null && ok "AI Core stopped"
    [ -n "$FRONTEND_PID" ] && kill "$FRONTEND_PID" 2>/dev/null && ok "Dashboard stopped"
    exit 0
}
trap cleanup SIGINT SIGTERM

#============================================================================
# Main
#============================================================================
clear
echo ""
echo -e "${BOLD}${CYAN}╔══════════════════════════════════════════════╗${NC}"
echo -e "${BOLD}${CYAN}║       TruthLens — Starting All Services      ║${NC}"
echo -e "${BOLD}${CYAN}╚══════════════════════════════════════════════╝${NC}"
echo ""

#--- 1) Free up ports ------------------------------------------------------
kill_port $BACKEND_PORT
kill_port $FRONTEND_PORT

#--- 2) Start AI Core Backend (FastAPI + Uvicorn) --------------------------
info "Starting AI Core Backend (FastAPI, port $BACKEND_PORT)..."
PYTHONPATH="$AI_CORE_DIR/src" \
    python3 "$AI_CORE_DIR/src/api/server.py" \
    > "$BACKEND_LOG" 2>&1 &
BACKEND_PID=$!

#--- 3) Build & Start Frontend Dashboard (Production) ---------------------
info "Building Frontend Dashboard..."
cd "$DASHBOARD_DIR"
npx vite build --logLevel silent 2>/dev/null || true
info "Starting Frontend Dashboard (Production, port $FRONTEND_PORT)..."
node serve.mjs > "$FRONTEND_LOG" 2>&1 &
FRONTEND_PID=$!
cd "$PROJECT_ROOT"

#--- 4) Wait for both servers ----------------------------------------------
echo ""
wait_for_port $BACKEND_PORT  "AI Core Backend"    30 "$BACKEND_LOG"
wait_for_port $FRONTEND_PORT "Frontend Dashboard"  20 "$FRONTEND_LOG"

#--- 5) Verify Backend health ----------------------------------------------
echo ""
info "Checking Backend health..."
HEALTH=$(curl -s "$BACKEND_URL/health" 2>/dev/null)
BACKEND_STATUS=$(echo "$HEALTH" | python3 -c "import sys,json; print(json.load(sys.stdin).get('status','?'))" 2>/dev/null || echo "error")
if [ "$BACKEND_STATUS" = "healthy" ]; then
    ok "AI Core health: ${GREEN}healthy${NC}"
else
    warn "AI Core health: $BACKEND_STATUS"
fi

#--- 6) Verify ALL API endpoint routing (Frontend → Backend) ---------------
echo ""
echo -e "${BOLD}  API Endpoint Routing Verification${NC}"
echo -e "  ${DIM}Frontend (localhost:$FRONTEND_PORT) → Backend (localhost:$BACKEND_PORT)${NC}"
echo -e "  ${DIM}────────────────────────────────────────────${NC}"

PASS=0
TOTAL=0

# Auth & User Management
for ep in \
    "auth/login:/api/v1/auth/login:POST" \
    "users/me:/api/v1/users/me:GET" \
    "organizations/me:/api/v1/organizations/me:GET" \
    ; do
    IFS=: read -r label path method <<< "$ep"
    check_endpoint "$label" "$path" "$method" && PASS=$((PASS+1))
    TOTAL=$((TOTAL+1))
done

# Detection & Analysis
for ep in \
    "detect/upload:/api/v1/detect/upload:POST" \
    "detect/history:/api/v1/detect/history:GET" \
    "detect/analytics:/api/v1/detect/analytics:GET" \
    "detection/dm:/api/v1/detection/dm:GET" \
    "detection/three-class:/api/v1/detection/three-class:GET" \
    ; do
    IFS=: read -r label path method <<< "$ep"
    check_endpoint "$label" "$path" "$method" && PASS=$((PASS+1))
    TOTAL=$((TOTAL+1))
done

# AI Agent & Pipeline
for ep in \
    "agents/config:/api/v1/agents/config:GET" \
    "pipeline/config:/api/v1/pipeline/config:GET" \
    "autogen/config:/api/v1/autogen/config:GET" \
    "debate/history:/api/v1/debate/history:GET" \
    ; do
    IFS=: read -r label path method <<< "$ep"
    check_endpoint "$label" "$path" "$method" && PASS=$((PASS+1))
    TOTAL=$((TOTAL+1))
done

# Multi-Agent Framework (Rev 4.0)
for ep in \
    "multi-agent/frameworks:/api/v1/multi-agent/frameworks:GET" \
    "multi-agent/config:/api/v1/multi-agent/config:GET" \
    "multi-agent/guardrails:/api/v1/multi-agent/guardrails:GET" \
    "multi-agent/a2a/status:/api/v1/multi-agent/a2a/status:GET" \
    ; do
    IFS=: read -r label path method <<< "$ep"
    check_endpoint "$label" "$path" "$method" && PASS=$((PASS+1))
    TOTAL=$((TOTAL+1))
done

# Inference & Ollama
for ep in \
    "inference/status:/api/v1/inference/status:GET" \
    "ollama/status:/api/v1/ollama/status:GET" \
    "ollama/models:/api/v1/ollama/models:GET" \
    ; do
    IFS=: read -r label path method <<< "$ep"
    check_endpoint "$label" "$path" "$method" && PASS=$((PASS+1))
    TOTAL=$((TOTAL+1))
done

# Rev 3.0 — XAI, Realtime, Threat-Intel, Forensic
for ep in \
    "xai/deep-dive:/api/v1/xai/deep-dive:GET" \
    "realtime/status:/api/v1/realtime/status:GET" \
    "threat-intel/matrix:/api/v1/threat-intel/matrix:GET" \
    "forensic-report/data:/api/v1/forensic-report/data:GET" \
    "fingerprint-db:/api/v1/fingerprint-db:GET" \
    "defense/status:/api/v1/defense/status:GET" \
    "distillation/status:/api/v1/distillation/status:GET" \
    ; do
    IFS=: read -r label path method <<< "$ep"
    check_endpoint "$label" "$path" "$method" && PASS=$((PASS+1))
    TOTAL=$((TOTAL+1))
done

# ADAG & MC-Fusion & Ontology
for ep in \
    "adag/status:/api/v1/adag/status:GET" \
    "mc-fusion/simulate:/api/v1/mc-fusion/simulate:POST" \
    "ontology/status:/api/v1/ontology/status:GET" \
    "ontology/modules:/api/v1/ontology/modules:GET" \
    "ontology/violations:/api/v1/ontology/violations:GET" \
    ; do
    IFS=: read -r label path method <<< "$ep"
    check_endpoint "$label" "$path" "$method" && PASS=$((PASS+1))
    TOTAL=$((TOTAL+1))
done

# Usage & Report
for ep in \
    "usage/stats:/api/v1/usage/stats:GET" \
    ; do
    IFS=: read -r label path method <<< "$ep"
    check_endpoint "$label" "$path" "$method" && PASS=$((PASS+1))
    TOTAL=$((TOTAL+1))
done

echo -e "  ${DIM}────────────────────────────────────────────${NC}"
if [ $PASS -eq $TOTAL ]; then
    echo -e "  ${GREEN}${BOLD}All $TOTAL endpoints routed successfully${NC}"
else
    echo -e "  ${YELLOW}${BOLD}$PASS / $TOTAL endpoints passed${NC}"
fi

#--- 7) Open Firefox -------------------------------------------------------
echo ""
info "Opening Firefox..."
firefox "$FRONTEND_URL" &>/dev/null &
disown

#--- 8) Summary ------------------------------------------------------------
echo ""
echo -e "${BOLD}${GREEN}╔══════════════════════════════════════════════╗${NC}"
echo -e "${BOLD}${GREEN}║         TruthLens is running!                ║${NC}"
echo -e "${BOLD}${GREEN}╚══════════════════════════════════════════════╝${NC}"
echo ""
echo -e "  ${BOLD}Services${NC}"
echo -e "    Backend  (AI Core)   ${DIM}→${NC}  http://localhost:$BACKEND_PORT"
echo -e "    Frontend (Dashboard) ${DIM}→${NC}  $FRONTEND_URL"
echo -e "    API Docs (Swagger)   ${DIM}→${NC}  $BACKEND_URL/docs"
echo ""
echo -e "  ${BOLD}Logs${NC}"
echo -e "    Backend  ${DIM}→${NC}  $BACKEND_LOG"
echo -e "    Frontend ${DIM}→${NC}  $FRONTEND_LOG"
echo ""
echo -e "  Press ${YELLOW}Ctrl+C${NC} to stop all services."
echo ""

# Keep script alive so trap can handle Ctrl+C
wait
