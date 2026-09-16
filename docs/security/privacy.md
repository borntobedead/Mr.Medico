# Mr. Medico — Privacy Architecture & Data Governance

## 1. Core Principles
Mr. Medico is engineered from the ground up to respect patient confidentiality and data autonomy:
- **Data Minimization**: Only the medicine name, dosage, quantity, and expiry date required for tracking are collected.
- **User-Centric Ownership**: Your medicine cabinet is private to your authenticated account. No other user can view or query your medications.
- **Zero Advertising Trackers**: No third-party marketing beacons, Facebook pixels, or Google Ads tags are injected.

## 2. Regulatory Compliance (GDPR & DPDP)

### Right of Access & Data Portability (Article 20 GDPR)
Users can export their entire inventory, family profiles, dosages, batch numbers, and notification logs in a single JSON document at any time:
- Endpoint: `GET /privacy/export`
- Format: Standard machine-readable JSON structure.

### Right to Erasure / Right to Be Forgotten (Article 17 GDPR)
Users have sovereign control to purge their cabinet:
- Endpoint: `POST /privacy/delete-account`
- Effect: Deletes the user record and triggers cascading deletion of all associated medicines, batches, timeline events, notifications, and security logs from active databases.

## 3. Ephemeral Serverless Processing
In production (Vercel Serverless), uploaded medicine images are processed directly in memory or written only to ephemeral `/tmp` storage, which is destroyed when the serverless function terminates. No raw patient photos are stored on long-term public buckets without user consent.
