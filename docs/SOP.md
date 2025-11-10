# Monitoring and Escalation SOP

Standard operating procedure followed by NetPulse and by the analyst on shift.

## 1. Scope
All targets in `netpulse.yaml`: network devices (ping), name resolution (DNS), services (TCP), websites (HTTP/HTTPS), certificates (TLS) and server health (CPU, RAM, disk).

## 2. Severity levels

| Severity | Meaning | Example | Acknowledge within |
|---|---|---|---|
| Critical | Core network or many users affected | Gateway unreachable | 5 min |
| High | Important service down or server near capacity | DNS failing, disk above 90% | 15 min |
| Medium | Single service degraded | Website returns 500, certificate expiring in under 14 days | 30 min |
| Low | Lab or non production target | Test web server down | Next business hour |

## 3. Detection rules
1. Every target is checked every `interval_seconds` (default 30 s).
2. One failure is logged but does not alert. This filters packet loss and short blips.
3. `fail_threshold` consecutive failures (default 3) open an incident at L1 and send a notification.
4. The first successful check after that closes the incident and records the downtime.

## 4. Analyst actions (L1)
1. Acknowledge the incident on the dashboard with your name and a short note.
2. Verify the alert manually:
   - Ping or traceroute the host.
   - `nslookup` / `dig` for DNS issues.
   - `curl -I` the URL for HTTP issues.
   - `nc -zv host port` for TCP services.
   - `openssl s_client -connect host:443` for certificate issues.
3. Decide: false positive, known maintenance, or real outage.
4. Real outage: collect evidence (timestamps, error message, scope) and contact the owning team.
5. Record every step in the incident note.

## 5. Escalation (L2)
- An incident not acknowledged within `l2_after_minutes` (default 15) escalates to L2 automatically.
- L1 escalates manually when the issue cannot be resolved with the checks above, more than one target is affected, or a security cause is suspected (for example unexpected open ports, certificate changed, traffic spike).

## 6. Shift handover
At the end of each shift run:

```bash
uv run netpulse report --hours 8 --analyst "<name>" -o reports/shift.md
```

Review the open incidents list and add handover notes before passing over.
