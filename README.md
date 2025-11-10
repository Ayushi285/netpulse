<div align="center">

# 📡 NetPulse

**Infrastructure and uptime monitoring with SOP based alerting**

Watches hosts and services · opens incidents only when failures persist · escalates L1 → L2 · writes shift handover reports

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-dashboard-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-storage-003B57?logo=sqlite&logoColor=white)
![Checks](https://img.shields.io/badge/checks-ping_·_tcp_·_dns_·_http_·_tls_·_system-22d3ee)
![Tests](https://img.shields.io/badge/tests-passing-34d399)
![License](https://img.shields.io/badge/license-MIT-818cf8)

<img src="docs/img/dashboard.png" alt="NetPulse NOC console during an outage" width="900">

<sub>Real capture: <code>local-web-server</code> was stopped on purpose. NetPulse opened INC-001, auto resolved it when the service came back, then opened INC-002 when it went down again.</sub>

</div>

---

## Features

| Check | Probe | What it tells you |
|---|---|---|
| `ping` | ICMP echo | Host reachable, round trip time |
| `tcp` | TCP connect | Service port open (SSH 22, RDP 3389, DB 5432, ...) |
| `dns` | DNS query | Name resolves (A, AAAA, MX, ...) |
| `http` | HTTP GET | Expected status code, response time |
| `tls` | TLS handshake | Certificate valid, days until expiry |
| `system` | psutil | CPU, RAM, disk against thresholds |

- **Noise control:** an incident opens only after N consecutive failures, so one dropped packet does not page anyone.
- **Auto resolve** on the first successful check, with downtime recorded.
- **Escalation:** unacknowledged incidents move from L1 to L2 after a set time ([SOP](docs/SOP.md)).
- **NOC console:** availability KPIs, uptime rings, latency sparklines, live countdown, acknowledge button.
- **Shift handover report** in Markdown: uptime per target, incidents, mean time to resolve ([example](docs/sample-report.md)).
- **Webhook** notifications (Slack, Discord, Teams compatible JSON).

## Architecture

```mermaid
flowchart LR
    Y[netpulse.yaml<br/>targets · thresholds · SOP] --> S[asyncio scheduler]
    S --> C1[ping] & C2[tcp] & C3[dns] & C4[http] & C5[tls] & C6[system]
    C1 & C2 & C3 & C4 & C5 & C6 --> DB[(SQLite<br/>results · incidents · incident_log)]
    DB --> A[Alert engine]
    A -->|open · resolve · escalate| N[Log + webhook]
    DB --> API[FastAPI<br/>/api/status · /api/incidents/:id/ack]
    API --> UI[NOC console]
    DB --> R[Shift report]
```

## Incident lifecycle

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Healthy
    Healthy --> Degraded: check fails
    Degraded --> Healthy: check passes
    Degraded --> Open_L1: N consecutive failures
    Open_L1 --> Acknowledged: analyst acks with note
    Open_L1 --> Escalated_L2: no ack within SLA
    Acknowledged --> Resolved: check passes
    Escalated_L2 --> Resolved: check passes
    Open_L1 --> Resolved: check passes
    Resolved --> [*]
```

## Quick start

Requires [uv](https://docs.astral.sh/uv/) and Python 3.14.

```bash
uv sync
uv run netpulse check                                   # every check once, exit code 1 if anything is down
uv run netpulse run                                     # console at http://127.0.0.1:8080
uv run netpulse report --hours 8 --analyst "Ayushi"     # shift handover report
uv run pytest                                           # tests
```

```
UP    gateway-ping      ping      143.3 ms  reply from 1.1.1.1
UP    dns-resolution    dns       327.5 ms  A 104.20.23.154, 172.66.147.243
UP    example-website   http      799.5 ms  status 200
UP    github-tls        tls       317.2 ms  certificate expires in 56 days (2027-01-27)
DOWN  local-web-server  tcp           -     tcp 127.0.0.1:8000 connection refused
```

## Try an outage

1. Start a test service: `python3 -m http.server 8000`
2. Run `uv run netpulse run` and open the console. `local-web-server` is UP.
3. Stop the test service. After 2 failed checks INC-001 opens and the card turns red.
4. Acknowledge it with a note.
5. Start the service again. The incident resolves and the downtime is recorded.
6. Open **Shift report**.

## Configuration

```yaml
interval_seconds: 30
escalation:
  l2_after_minutes: 15
  webhook_url: ""
targets:
  - name: gateway-ping
    kind: ping
    host: 192.168.1.1
    severity: critical
    group: network
  - name: ssh-server
    kind: tcp
    host: 10.0.0.5
    port: 22
    fail_threshold: 3
```

Full example: [`netpulse.yaml`](netpulse.yaml).

## Roadmap

- [ ] SNMP polling for switch and router interfaces
- [ ] Prometheus `/metrics` endpoint + Grafana dashboard
- [ ] Docker Compose deployment
- [ ] Maintenance windows (suppress alerts)
- [ ] Email notifications
