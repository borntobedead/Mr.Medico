# Mr. Medico — API Security & Access Controls

## 1. Authentication Architecture
- **Session-Based Authentication**: Implemented using `Flask-Login`.
- **Password Storage**: Passwords are hashed using Passlib PBKDF2-SHA256 with dynamic salt generation. Plaintext passwords are never logged or stored.
- **Session Security**:
  - `SESSION_COOKIE_HTTPONLY = True` (mitigates XSS extraction).
  - `SESSION_COOKIE_SAMESITE = 'Lax'` (mitigates cross-site request forgery).
  - `SESSION_COOKIE_SECURE = True` in production environments (enforces HTTPS transmission).

## 2. Authorization & Insecure Direct Object Reference (IDOR) Defenses
Every stateful endpoint operating on medicines, batches, notifications, or family profiles strictly binds queries to `current_user.id`:
```python
# Guaranteed User Isolation Pattern
medicine = Medicine.query.filter_by(id=medicine_id, user_id=current_user.id).first_or_404()
```
Attempting to access an item belonging to another user yields an immediate HTTP 404 (or 403), preventing data disclosure or ID enumeration.

## 3. Rate Limiting & Abuse Prevention
- An in-memory sliding-window rate limiter is provided in `SecurityService.check_rate_limit(key, limit, window)`.
- Protects brute-force vectors such as `/auth/login`, `/scanner/barcode`, and `/api/chat`.
- Suspicious requests trigger an entry in the `SecurityEvent` log with `severity='HIGH'` or `'CRITICAL'`.

## 4. Input Sanitization & SQL Injection Prevention
- All database operations are mediated by **SQLAlchemy ORM**, which utilizes parameterized queries exclusively. Raw SQL string concatenation is strictly prohibited.
- User-supplied file names in OCR/image uploads are sanitized using `werkzeug.utils.secure_filename` and prefixed with UUIDs to avoid directory traversal (`../`).
- Rendered templates use Jinja2 auto-escaping to mitigate Cross-Site Scripting (XSS).

## 5. Security Headers
All HTTP responses include:
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: SAMEORIGIN`
- `X-XSS-Protection: 1; mode=block`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy: camera=(self), microphone=(), geolocation=()`
