# NetPulse Shift Handover Report

- Window: 2026-12-02 13:27 to 2026-12-02 14:27 UTC (1 h)
- Analyst: Ayushi
- Targets monitored: 7

## Availability

| Target | Type | Uptime | Avg latency | Current state |
|---|---|---|---|---|
| local-machine | system | 100.0% | n/a | UP |
| gateway-ping | ping | 100.0% | 155.3 ms | UP |
| google-dns | ping | 100.0% | 154.3 ms | UP |
| dns-resolution | dns | 100.0% | 287.1 ms | UP |
| example-website | http | 100.0% | 757.8 ms | UP |
| github-tls | tls | 100.0% | 361.8 ms | UP |
| local-web-server | tcp | 44.44% | 1.0 ms | DOWN |

## Incidents

- Total in window: 2 (open 1, resolved 1)
- Mean time to resolve: 0m 6s

| ID | Target | Severity | Opened (UTC) | Level | Acknowledged | Resolved | Detail |
|---|---|---|---|---|---|---|---|
| 2 | local-web-server | low | 2026-12-02 14:27 | L1 | no | OPEN | tcp 127.0.0.1:8000 connection refused |
| 1 | local-web-server | low | 2026-12-02 14:27 | L1 | no | 14:27 | tcp 127.0.0.1:8000 connection refused |

## Handover notes

- [ ] Follow up open incident #2 on local-web-server (L1)
- [ ] Add analyst notes here
