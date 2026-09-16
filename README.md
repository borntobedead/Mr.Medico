# 💊 Mr. Medico — Smart Medicine Management Platform

> **Smart Medicine Management, Simplified & Secured.**  
> A modern healthcare SaaS application for medicine inventory, deterministic expiry tracking, GS1 barcode and camera OCR packaging scanning, digital medicine passports, consumption run-rate forecasting, multi-tier notifications, visual analytics, family profiles, smart CSV bulk import, and GDPR/DPDP privacy vault.

[![Live App](https://img.shields.io/badge/Live-mr--medico.vercel.app-2563eb?style=for-the-badge&logo=vercel)](https://mr-medico.vercel.app)
[![CI Status](https://img.shields.io/badge/CI-Passing-10b981?style=for-the-badge&logo=githubactions)](https://github.com/borntobedead/Mr.Medico/actions)
[![Python](https://img.shields.io/badge/Python-3.12-blue?style=for-the-badge&logo=python)](https://python.org)
[![Security](https://img.shields.io/badge/OWASP-Hardened-purple?style=for-the-badge&logo=owasp)](docs/security/threat-model.md)
[![PWA](https://img.shields.io/badge/PWA-Ready-orange?style=for-the-badge&logo=pwa)](static/manifest.json)

---

## 🌟 Overview

**Mr. Medico** transforms household, clinic, and personal medicine cabinets into an organized, intelligent inventory. It eliminates costly medication waste, prevents accidental ingestion of expired drugs, alerts users to critical low-stock thresholds, and provides AI-powered natural language queries over the user's private cabinet.

*⚠️ **Medical Disclaimer**: Mr. Medico is an inventory and informational tracking tool. It does not provide clinical diagnosis, prescribe treatments, or alter medical dosages. Always consult a qualified physician or pharmacist.*

---

## ✨ Key Platform Features

1. **🏠 Action-First Today Intelligence (`/today`)**: Real-time triage center categorizing items requiring immediate action today: expired items, items expiring in 7 days, and critically low stock with instant single-click disposal.
2. **🪪 Digital Medicine Passport (`/medicines/<id>/passport`)**: Official printable card and digital credential displaying verification status, QR code, batch details, dosage instructions, manufacturer, and immutable activity history.
3. **📷 Hybrid Scanner with Confidence Scoring (`/scanner`)**:
   - Camera OCR scanning with Gemini 2.5 Flash and token fallback.
   - 0–100% extraction confidence scoring with interactive color-coded progress bars.
   - Client-side & server-side **GS1 Barcode / QR Code parsing** supporting GTIN (01), Batch (10), and YYMMDD Expiry (17).
   - Human-in-the-loop review modal preventing uncertain data commits.
4. **📈 Inventory Depletion Forecasting & Waste Analytics (`/analytics`)**:
   - Daily consumption run-rate calculation based on dosing schedules.
   - Days-of-supply remaining and predicted stock-out dates.
   - Financial waste analytics estimating financial loss from expired inventory.
5. **📁 Smart CSV Bulk Import (`/medicines/import`)**:
   - Auto-mapping fuzzy column headers (`name`, `expiry`, `dosage`, `quantity`, `batch`, `storage`).
   - Flexible date parser accepting ISO, European, US, and GS1 date formats.
   - Live pre-import verification table with duplicate detection and sample CSV downloads.
6. **🛡️ Privacy Vault & Security Center (`/security`, `/privacy`)**:
   - Live security health audit and sliding-window rate-limiting telemetry.
   - GDPR / DPDP compliant JSON data vault export (`/privacy/export`).
   - Self-service account purge (`/privacy/delete-account`) with cascading cleanup.
7. **📱 Progressive Web App (PWA) & Offline Support**:
   - Installable on mobile and desktop via `manifest.json` and high-res app icons.
   - Service worker (`sw.js`) with cache-first asset caching and network-first navigation fallback.
8. **⏱️ Deterministic Expiry Engine**: Mathematical, non-hallucinatory date calculations classifying inventory into `EXPIRED`, `EXPIRING_TODAY`, `EXPIRING_WITHIN_7_DAYS`, `EXPIRING_WITHIN_30_DAYS`, and `SAFE`.
9. **🔔 Multi-Tier Notification Center**: Deduplicated alerts for 30-day deadlines, weekly warnings, expiry day notifications, and low-stock reminders.
10. **👨‍👩‍👧 Family Member Profiles**: Isolate medications by family members (Mother, Father, Child, Self) to avoid accidental medication mix-ups.
11. **🤖 Mr. Medico AI Assistant**: Context-aware RAG querying over private cabinet data with strict clinical safety guardrails.
12. **🌓 High-Contrast Dark & Light Mode**: Accessible design tokens with zero non-visible text defects across light, dark, and high-contrast environments.

---

## 🏗️ Architecture & Directory Structure

```
Mr.Medico/
├── app.py                      # Application Factory (`create_app()`)
├── config.py                   # Environment configuration (Dev, Testing, Prod)
├── database.py                 # SQLAlchemy database instance
├── requirements.txt            # Pinned dependencies
├── vercel.json                 # Vercel Serverless routing & build spec
├── api/
│   └── index.py                # Serverless WSGI entrypoint
│
├── models/                     # Normalized Database Layer
│   ├── user.py                 # Authentication & password hashing
│   ├── medicine.py             # Core medicine inventory model
│   ├── batch.py                # Batch tracking & recall status
│   ├── timeline.py             # Immutable audit events
│   ├── scan.py                 # Barcode/OCR scan telemetry
│   ├── security_event.py       # Rate limiting & auth event log
│   ├── family.py               # Family member profiles
│   └── notification.py         # In-app notifications
│
├── routes/                     # Blueprint Architecture
│   ├── auth.py                 # Login, signup, password reset
│   ├── dashboard.py            # Main cabinet overview & stats
│   ├── today.py                # Priority triage & rapid disposal
│   ├── medicines.py            # CRUD, Passport, and CSV import
│   ├── scanner.py              # Camera OCR & GS1 barcode parsing
│   ├── calendar.py             # Expiry calendar grid
│   ├── analytics.py            # Depletion forecasting & waste analytics
│   ├── security.py             # Security health & privacy vault
│   ├── family.py               # Family profile management
│   ├── ai.py                   # AI Copilot RAG queries
│   └── reports.py              # Printable audit reports & CSV exports
│
├── services/                   # Business Logic & Algorithms
│   ├── barcode_service.py      # GS1 AI, EAN-13, and UPC-A decoder
│   ├── csv_service.py          # CSV fuzzy mapping & date normalizer
│   ├── forecasting_service.py  # Run-rate & waste valuation calculations
│   ├── ocr_service.py          # Gemini Vision & heuristic parser
│   ├── expiry_service.py       # Deterministic expiry horizon classifier
│   └── security_service.py     # Sliding-window rate limiter & health checks
│
├── static/                     # Frontend Assets
│   ├── manifest.json           # PWA Web App Manifest
│   ├── sw.js                   # Service Worker offline cache
│   ├── icons/                  # 192x192 & 512x512 PWA icons
│   ├── css/style.css           # Healthcare design system
│   ├── css/dark-mode.css       # Contrast-tested dark mode overrides
│   └── js/                     # Modular vanilla JS controllers
│
├── docs/security/              # OWASP Security Documentation
│   ├── threat-model.md         # STRIDE threat matrix
│   ├── api-security.md         # Authentication, IDOR, & rate limiting
│   ├── incident-response.md    # SLA & credential rotation playbooks
│   └── privacy.md              # GDPR / DPDP governance & data rights
│
└── tests/                      # Automated Pytest Suite
    ├── test_auth.py
    ├── test_medicines.py
    ├── test_expiry.py
    ├── test_security.py
    └── test_forecasting.py
```

---

## 🚀 Quickstart & Local Setup

### 1. Clone the Repository
```bash
git clone https://github.com/borntobedead/Mr.Medico.git
cd Mr.Medico
```

### 2. Create and Activate Virtual Environment
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables
```bash
cp .env.example .env
```
Inside `.env`:
```ini
FLASK_ENV=development
SECRET_KEY=replace-with-a-random-secret-key
DATABASE_URL=sqlite:///instance/mr_medico.db

# Optional: Set your Gemini API Key for AI OCR Vision and Chat
GEMINI_API_KEY=your_gemini_api_key_here
```

### 5. Run the Server
```bash
python app.py
```
Open **`http://127.0.0.1:5000`** in your browser.

---

## 🧪 Automated Testing

Execute the comprehensive unit and security test suite:
```bash
pytest tests/ -v
```

---

## 🌐 Production Deployment

Mr. Medico is configured for one-click deployment on **Vercel** with ephemeral SQLite or serverless Postgres:
```bash
npm install -g vercel
vercel --prod
```
Live production deployment: **[https://mr-medico.vercel.app](https://mr-medico.vercel.app)**

---

## 👥 Authors & Acknowledgments

* Developed by **Vedant Khare** ([@borntobedead](https://github.com/borntobedead))
* Built with Flask, Bootstrap 5, and Google Gemini API.
