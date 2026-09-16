# Mr. Medico — Incident Response Playbook

## 1. Objective & Scope
This document outlines standard operational response workflows in the event of a suspected security incident, authentication breach, or telemetry alert on the Mr. Medico platform.

## 2. Severity Classification

| Level | Definition | Response SLA | Action Required |
| :--- | :--- | :--- | :--- |
| **SEV-1 (Critical)** | Confirmed database leak, remote code execution, widespread data compromise | < 1 hour | Immediate service isolation, API revocation, key rotation |
| **SEV-2 (High)** | Target account brute-force attack, repeated rate-limit violations, anomalous deletion spikes | < 4 hours | IP blocklist update, user password reset enforcement |
| **SEV-3 (Medium)** | OCR parsing exceptions with malicious payloads, unexpected 500 errors | < 24 hours | Payload review, regex patch, sanitized test case addition |
| **SEV-4 (Low)** | Informational telemetry alerts, minor dependency warnings | Routine sprint | Dependency upgrade, configuration audit |

## 3. Playbook: Credential Compromise & Secret Rotation
1. **Rotate Application Secrets**:
   - Update `SECRET_KEY` in Vercel environment variables immediately. This invalidates all active user sessions.
   - Update `GEMINI_API_KEY` in the Google AI Studio console and update Vercel environment variable.
2. **Review Security Events**:
   - Query `/security` dashboard for recent `FAILED_LOGIN` or `RATE_LIMIT_EXCEEDED` events.
   - Trace origin IP addresses and trigger temporary IP blocking.
3. **Notify Impacted Users**:
   - Notify users whose accounts experienced unauthorized attempts.

## 4. Playbook: Emergency Data Deletion / GDPR Request
1. User can initiate immediate self-service account purge via `/privacy/delete-account`.
2. Manual administrative purge:
   ```python
   user = User.query.filter_by(email="target@example.com").first()
   if user:
       db.session.delete(user)
       db.session.commit()
   ```
   All associated medicines, batches, family profiles, timelines, and security logs will be purged via SQLAlchemy cascade.
