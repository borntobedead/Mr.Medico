# 💊 Mr. Medico — Smart Medicine Management Platform

> **Smart Medicine Management, Simplified.**  
> A modern healthcare SaaS application for medicine inventory, deterministic expiry tracking, camera OCR packaging scanning, multi-tier notifications, visual analytics, family profiles, and AI-assisted cabinet management.

---

## 🌟 Overview

**Mr. Medico** transforms household and personal medicine storage into an organized, intelligent inventory. It eliminates medication waste, prevents accidental ingestion of expired medicines, keeps track of critical low-stock thresholds, and provides AI-powered natural language queries over your cabinet.

*⚠️ **Medical Disclaimer**: Mr. Medico is an inventory and informational tracking tool. It does not provide clinical diagnosis, prescribe treatments, or alter medical dosages. Always consult a qualified healthcare professional or pharmacist.*

---

## ✨ Key Features

1. **🏠 Smart Dashboard**: Real-time KPI counters (Total Medicines, Safe, Expiring Soon, Expired, Low Stock, Added This Month), expiring medicine alerts, quick restock alerts, and interactive Chart.js mini charts.
2. **💊 Comprehensive Medicine Inventory (CRUD)**: Track trade name, generic/salt name, brand, manufacturer, category, dosage, form, batch number, manufacturing date, and expiry date.
3. **⏱️ Deterministic Expiry Engine**: Non-hallucinatory, exact date calculations classifying medicines into:
   - 🔴 `EXPIRED` (Past expiry date)
   - 🚨 `EXPIRING_TODAY` (Expires today)
   - 🟠 `EXPIRING_WITHIN_7_DAYS` (Within 1 week)
   - 🟡 `EXPIRING_WITHIN_30_DAYS` (Within 1 month)
   - 🔵 `EXPIRING_WITHIN_90_DAYS` (Within 3 months)
   - 🟢 `SAFE` (> 90 days remaining)
4. **📷 Camera Packaging Scanner & OCR**:
   - Live camera capture via HTML5 `getUserMedia` or image upload.
   - Powered by Gemini 2.5 Flash Multimodal Vision with fallback regex token parsing.
   - **Human-in-the-loop verification form**: Never blindly saves uncertain OCR results.
5. **🔔 Multi-Tier Notification Center**: Automatic deduplicated alerts for 30-day warnings, 7-day deadlines, expiry day, expired status, and low stock thresholds.
6. **📅 Interactive Expiry Calendar**: Monthly calendar grid highlighting days when medicines expire with modal drill-downs.
7. **📊 Visual Analytics & Trends**: Interactive Chart.js visual distributions for medicine categories, expiry horizons, stock health, and 6-month monthly additions.
8. **🛒 Restock Management**: Auto-generated restock checklist of depleted or low-stock medicines with quick in-place quantity updates.
9. **👨‍👩‍👧 Family Profiles Mode**: Assign medicines to specific family members (Mother, Father, Child, Self) to avoid accidental medication mix-ups.
10. **🤖 Mr. Medico AI Copilot**:
    - Context-aware RAG querying over the user's real database (*"What is expiring this month?"*, *"Do I have paracetamol?"*).
    - Clinical safety guardrails (strictly refuses medical diagnosis or prescription alterations).
11. **📄 Inventory Audits & Reports**: One-click CSV export and printable PDF-ready formal audit reports.
12. **🌓 Dark / Light / System Mode**: Persistent theme switcher using CSS design tokens.
13. **🎭 1-Click Demo Mode**: Built-in realistic sample data loader for live hackathon, SIH, and portfolio evaluations.

---

## 🏗️ System Architecture

```
Mr.Medico/
├── app.py                      # Application Factory (`create_app()`)
├── config.py                   # Environment configuration classes
├── database.py                 # SQLAlchemy database instance
├── requirements.txt            # Pinned dependencies
├── .env.example                # Sample environment variables template
├── .gitignore                  # Production gitignore
│
├── models/                     # Normalized Database Layer
│   ├── user.py                 # User authentication & password hashing
│   ├── medicine.py             # Medicine inventory model & status properties
│   ├── family.py               # Family member profiles
│   └── notification.py         # Notifications with read status
│
├── routes/                     # Modular Controller Blueprints
│   ├── auth.py                 # Login, register, logout, profile
│   ├── dashboard.py            # Dashboard view & statistics
│   ├── medicines.py            # Complete CRUD, filtering & AJAX stock updates
│   ├── scanner.py              # Camera stream & packaging OCR
│   ├── calendar.py             # Monthly calendar & day modals
│   ├── analytics.py            # Analytics charts
│   ├── restock.py              # Restock checklist
│   ├── notifications.py        # In-app alert center
│   ├── family.py               # Family member profiles
│   ├── ai.py                   # Mr. Medico AI assistant
│   ├── reports.py              # CSV export & printable report
│   ├── demo.py                 # 1-Click Demo Data loader & clearer
│   └── api.py                  # Standardized REST API endpoints
│
├── services/                   # Core Business Logic Layer
│   ├── expiry_service.py       # Deterministic date calculation & metrics
│   ├── notification_service.py # Alert generation & deduplication
│   ├── ocr_service.py          # Gemini Vision & heuristic OCR extraction
│   ├── medicine_parser.py      # Regex token extraction for dates & strength
│   ├── ai_service.py           # Grounded AI assistant with safety boundaries
│   └── report_service.py       # CSV generator & printable report data
│
├── static/                     # Presentation Assets
│   ├── css/style.css           # Healthcare SaaS design system
│   ├── css/dark-mode.css       # Dark mode design tokens
│   ├── js/main.js              # Theme switcher & stock AJAX
│   ├── js/scanner.js           # HTML5 camera capture & OCR submit
│   ├── js/calendar.js          # Interactive calendar modal handler
│   ├── js/analytics.js         # Chart.js initialization
│   └── js/ai_chat.js           # AI chat stream & typing indicators
│
├── templates/                  # Jinja2 Healthcare SaaS UI Templates
│   ├── base.html               # Master shell with sidebar & mobile bottom bar
│   ├── dashboard.html          # Overview dashboard
│   ├── auth/                   # Login, signup, profile
│   ├── medicines/              # Index directory, detail view, add/edit form
│   ├── scanner/                # Camera scanner & verification
│   ├── calendar/               # Expiry calendar
│   ├── analytics/              # Chart analytics
│   ├── restock/                # Restock checklist
│   ├── notifications/          # Alert center
│   ├── family/                 # Family profiles
│   ├── ai/                     # AI assistant
│   ├── reports/                # Report hub & printable document
│   └── errors/                 # 404 & 500 error pages
│
└── tests/                      # Automated Test Suite (13 tests, 100% pass)
```

---

## 🛠️ Tech Stack

* **Backend**: Python 3.12, Flask 3.1, Flask-SQLAlchemy 3.1, Flask-Login 0.6, Werkzeug 3.1
* **Database**: SQLite (default zero-config local), PostgreSQL/MySQL ready via `DATABASE_URL`
* **AI & Vision**: Google Gemini 2.5 Flash (`google-genai` SDK), Pillow 12.3
* **Frontend**: HTML5, Jinja2, Bootstrap 5.3, FontAwesome 6, Chart.js 4, Custom CSS variables
* **Testing**: Pytest 9.1

---

## 🚀 Installation & Setup

### 1. Clone the repository
```bash
git clone https://github.com/borntobedead/Mr.Medico.git
cd Mr.Medico
```

### 2. Create and activate a virtual environment
```bash
# Linux / macOS
python3 -m venv venv
source venv/bin/activate

# Windows
python -m venv venv
venv\Scripts\activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Inside `.env`:
```ini
FLASK_ENV=development
SECRET_KEY=replace-with-a-random-secret-key
DATABASE_URL=sqlite:///instance/mr_medico.db

# Optional: Set your Gemini API Key to enable AI Vision OCR and AI Assistant
GEMINI_API_KEY=your_gemini_api_key_here
```
*(Note: Mr. Medico runs 100% locally even without an API key using built-in heuristic parsing and local database retrieval!)*

### 5. Run the Application
```bash
python app.py
```
Open your browser and navigate to: **`http://127.0.0.1:5000`**

---

## 🧪 Running Automated Tests

Mr. Medico includes a comprehensive unit and integration test suite:
```bash
pytest tests/ -v
```
Tests cover authentication, user isolation security, deterministic expiry calculations, stock threshold triggers, OCR heuristic parsing, and REST API endpoints.

---

## 🔒 Security Architecture

* **Strict User Data Isolation**: Every database query is scoped to `current_user.id`. ID parameter tampering across users returns `404 Not Found`.
* **Password Security**: Strong password hashing using PBKDF2 with SHA-256 via Werkzeug (`generate_password_hash`).
* **Upload Validation**: Enforces MIME type checks, image extension whitelisting (`.jpg`, `.jpeg`, `.png`, `.webp`), 8 MB file size limits, and randomized UUID filenames to prevent path traversal.
* **Environment Isolation**: No hardcoded API keys or secrets in source code.

---

## 👥 Authors & Acknowledgments

* Developed by **Vedant Khare** ([@borntobedead](https://github.com/borntobedead))
* Built with Flask, Bootstrap, and Google Gemini API.
