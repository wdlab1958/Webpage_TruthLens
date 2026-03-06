# TruthLens Load Tests

## Setup

```bash
pip install locust
```

## Run

```bash
# Web UI mode
locust -f tests/load/locustfile.py --host http://localhost:7000

# Headless mode (50 users, 5 users/sec spawn rate, 5 min duration)
locust -f tests/load/locustfile.py --host http://localhost:7000 --headless -u 50 -r 5 -t 5m

# Custom parameters
locust -f tests/load/locustfile.py --host http://localhost:7000 --headless -u 100 -r 10 -t 10m --csv results
```

Open http://localhost:8089 for the Locust web UI.
