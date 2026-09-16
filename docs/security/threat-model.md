# Mr. Medico — STRIDE Threat Model & Security Posture

## 1. Overview
Mr. Medico is a privacy-first smart medicine management platform. Because medical and prescription data constitutes sensitive personal data under GDPR, HIPAA, and DPDP Act, the application adopts a zero-trust, defense-in-depth security model.

---

## 2. STRIDE Threat Analysis Matrix

| Threat Category | Potential Threat Vector | Mitigation Strategy & Controls in Mr. Medico |
| :--- | :--- | :--- |
| **Spoofing** | Credential stuffing, session hijacking, brute-force login attempts | • Passlib PBKDF2/SHA256 password hashing with auto-salting.<br>• Sliding-window rate limiter (5 failed attempts trigger cooldown).<br>• Session cookies flagged with `HttpOnly`, `SameSite=Lax`, and `Secure` in production.<br>• Telemetry logging of all authentication events into `SecurityEvent`. |
| **Tampering** | Modifying medicine expiry dates, dosages, or stock levels belonging to another user (IDOR) | • Strict row-level user isolation: all queries filter explicitly by `user_id == current_user.id`.<br>• Immutable audit log (`MedicineTimeline`) for every dosage change, stock modification, and batch import.<br>• Server-side input validation and type casting on every route. |
| **Repudiation** | Denying who marked a medicine disposed, administered, or deleted | • Immutable `MedicineTimeline` events recording timestamp, user ID, event type, and delta.<br>• Audit trail preserved for historical compliance and audit review. |
| **Information Disclosure** | Exposure of user prescription records or medical history via API or reports | • Authentication wall (`@login_required`) across all non-public endpoints.<br>• HTTP Security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: strict-origin-when-cross-origin`).<br>• Local/serverless ephemeral storage: uploads saved in secure folders with UUID sanitization. |
| **Denial of Service** | Flooding AI chat endpoints, barcode parsing, or CSV batch uploads | • `SecurityService.check_rate_limit()` enforces rate limits per IP and endpoint.<br>• CSV file size capped at 5 MB.<br>• Serverless timeout guards (15s ceiling on Vercel Functions). |
| **Elevation of Privilege** | Normal user attempting to access admin functions or another family account | • Role-based user isolation; users can only see their own cabinet and authorized family members linked to their account.<br>• No implicit trust placed in client-supplied identifiers (`medicine_id`, `family_member_id`). |

---

## 3. Data Protection & Privacy Principles
1. **Zero Third-Party Ad Trackers**: No third-party behavioral analytics, trackers, or marketing pixels.
2. **Right to Access & Portability**: Complete cabinet data exportable via `/privacy/export` in standardized JSON.
3. **Right to Be Forgotten**: Full hard deletion via `/privacy/delete-account`, cascading across medicines, batches, family profiles, timelines, and notifications.
