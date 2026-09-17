#!/usr/bin/env python3
"""
scripts/validate_medicine_records.py
------------------------------------
Audit and retroactive sanitization script for Mr.Medico database records.
Scans Medicine, ScanRecord, and MedicineFieldEvidence tables for:
  - Technical identifiers / filenames posing as medicine names (e.g., pasted_*, IMG_*, DSC_*)
  - Filename-like brand names, generic names, batch numbers, or manufacturers
  - Missing or blank medicine names
  - False high confidence scores on technical values

Supports:
  --dry-run (default): Scan and generate audit report without altering database
  --fix: Safely sanitize contaminated fields in database
"""

import sys
import os
import json
import argparse
from datetime import datetime, timezone

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app
from database import db
from models.medicine import Medicine
from models.scan import ScanRecord
from models.field_evidence import MedicineFieldEvidence
from services.medicine_field_validator import MedicineFieldValidator


def audit_medicine_records(fix_mode=False):
    """
    Audits Medicine, ScanRecord, and MedicineFieldEvidence tables.
    Returns audit statistics dictionary.
    """
    stats = {
        'medicines_scanned': 0,
        'medicines_suspicious_name': 0,
        'medicines_filename_brand': 0,
        'medicines_missing_name': 0,
        'medicines_invalid_fields': 0,
        'medicines_fixed': 0,
        'scan_records_scanned': 0,
        'scan_records_suspicious': 0,
        'scan_records_fixed': 0,
        'evidence_scanned': 0,
        'evidence_suspicious': 0,
        'evidence_fixed': 0,
        'issues': []
    }

    print("=" * 70)
    print("🔍 MR.MEDICO DATABASE INTEGRITY AUDIT")
    print(f"Mode: {'FIX (APPLY CHANGES)' if fix_mode else 'DRY RUN (REPORT ONLY)'}")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 70)

    # 1. Audit Medicine records
    medicines = Medicine.query.all()
    stats['medicines_scanned'] = len(medicines)
    print(f"\n[1/3] Scanning {len(medicines)} Medicine records...")

    for med in medicines:
        med_modified = False
        issues_for_med = []

        # Check name
        if not med.name or not med.name.strip():
            stats['medicines_missing_name'] += 1
            issues_for_med.append(f"Medicine #{med.id}: Name is missing/blank")
        elif MedicineFieldValidator.is_technical_identifier(med.name):
            stats['medicines_suspicious_name'] += 1
            issues_for_med.append(f"Medicine #{med.id}: Suspicious technical name '{med.name}'")
            if fix_mode:
                note_append = f" [Sanitized from invalid filename: {med.name}]"
                med.notes = ((med.notes or "") + note_append).strip()
                med.name = "Unverified Medicine (Manual Name Required)"
                med_modified = True

        # Check brand_name
        if med.brand_name and MedicineFieldValidator.is_technical_identifier(med.brand_name):
            stats['medicines_filename_brand'] += 1
            issues_for_med.append(f"Medicine #{med.id}: Technical identifier in brand_name '{med.brand_name}'")
            if fix_mode:
                med.brand_name = ""
                med_modified = True

        # Check generic_name
        if med.generic_name and MedicineFieldValidator.is_technical_identifier(med.generic_name):
            stats['medicines_invalid_fields'] += 1
            issues_for_med.append(f"Medicine #{med.id}: Technical identifier in generic_name '{med.generic_name}'")
            if fix_mode:
                med.generic_name = ""
                med_modified = True

        # Check batch_number
        if med.batch_number and MedicineFieldValidator.is_technical_identifier(med.batch_number):
            stats['medicines_invalid_fields'] += 1
            issues_for_med.append(f"Medicine #{med.id}: Technical identifier in batch_number '{med.batch_number}'")
            if fix_mode:
                med.batch_number = ""
                med_modified = True

        # Check manufacturer
        if med.manufacturer and MedicineFieldValidator.is_technical_identifier(med.manufacturer):
            stats['medicines_invalid_fields'] += 1
            issues_for_med.append(f"Medicine #{med.id}: Technical identifier in manufacturer '{med.manufacturer}'")
            if fix_mode:
                med.manufacturer = ""
                med_modified = True

        if issues_for_med:
            stats['issues'].extend(issues_for_med)

        if med_modified:
            stats['medicines_fixed'] += 1

    # 2. Audit ScanRecord records
    scan_records = ScanRecord.query.all()
    stats['scan_records_scanned'] = len(scan_records)
    print(f"[2/3] Scanning {len(scan_records)} ScanRecord records...")

    for scan in scan_records:
        scan_modified = False
        if scan.extracted_json:
            try:
                extracted = json.loads(scan.extracted_json)
                if isinstance(extracted, dict):
                    extracted_modified = False
                    for key in ['name', 'brand_name', 'generic_name', 'batch_number', 'manufacturer']:
                        val = extracted.get(key)
                        if val and isinstance(val, str) and MedicineFieldValidator.is_technical_identifier(val):
                            stats['scan_records_suspicious'] += 1
                            stats['issues'].append(f"ScanRecord #{scan.id}: Technical identifier in extracted '{key}': '{val}'")
                            if fix_mode:
                                extracted[key] = None
                                extracted_modified = True

                    if extracted_modified:
                        scan.extracted_json = json.dumps(extracted)
                        scan_modified = True
            except Exception:
                pass

        if scan_modified:
            stats['scan_records_fixed'] += 1

    # 3. Audit MedicineFieldEvidence records
    evidences = MedicineFieldEvidence.query.all()
    stats['evidence_scanned'] = len(evidences)
    print(f"[3/3] Scanning {len(evidences)} MedicineFieldEvidence records...")

    for ev in evidences:
        ev_modified = False
        val = ev.field_value
        if val and MedicineFieldValidator.is_technical_identifier(val):
            stats['evidence_suspicious'] += 1
            stats['issues'].append(f"Evidence #{ev.id} (Field '{ev.field_name}'): Technical identifier '{val}'")
            if fix_mode:
                ev.field_value = None
                ev.confidence = 0.0
                ev_modified = True

        if ev_modified:
            stats['evidence_fixed'] += 1

    # Commit fixes if in fix mode
    if fix_mode:
        total_fixed = stats['medicines_fixed'] + stats['scan_records_fixed'] + stats['evidence_fixed']
        if total_fixed > 0:
            db.session.commit()
            print(f"\n💾 Successfully committed changes for {total_fixed} records.")
        else:
            print("\n💾 No changes needed. Database is clean.")

    # Print Summary Report
    print("\n" + "=" * 70)
    print("📊 AUDIT RESULTS SUMMARY")
    print("=" * 70)
    print(f"Total Medicine Records Scanned:          {stats['medicines_scanned']}")
    print(f"  - Suspicious Medicine Names:          {stats['medicines_suspicious_name']}")
    print(f"  - Filename-like Brand Names:          {stats['medicines_filename_brand']}")
    print(f"  - Missing/Blank Names:                {stats['medicines_missing_name']}")
    print(f"  - Other Invalid Technical Fields:     {stats['medicines_invalid_fields']}")
    if fix_mode:
        print(f"  - Total Medicine Records Cleaned:     {stats['medicines_fixed']}")
    print(f"Total Scan Records Scanned:              {stats['scan_records_scanned']}")
    print(f"  - Records with Suspicious JSON Fields:{stats['scan_records_suspicious']}")
    if fix_mode:
        print(f"  - Total Scan Records Cleaned:         {stats['scan_records_fixed']}")
    print(f"Total Evidence Records Scanned:          {stats['evidence_scanned']}")
    print(f"  - Suspicious Evidence Records:        {stats['evidence_suspicious']}")
    if fix_mode:
        print(f"  - Total Evidence Records Cleaned:     {stats['evidence_fixed']}")
    print("=" * 70)

    total_issues = (stats['medicines_suspicious_name'] + 
                    stats['medicines_filename_brand'] + 
                    stats['medicines_missing_name'] + 
                    stats['medicines_invalid_fields'] + 
                    stats['scan_records_suspicious'] + 
                    stats['evidence_suspicious'])

    if total_issues == 0:
        print("✅ INTEGRITY CHECK PASSED: Zero filename leaks or technical identifiers found.")
    else:
        print(f"⚠️ FOUND {total_issues} DATA INTEGRITY ISSUES:")
        for idx, issue in enumerate(stats['issues'][:20], 1):
            print(f"  {idx}. {issue}")
        if len(stats['issues']) > 20:
            print(f"  ... and {len(stats['issues']) - 20} more issues.")

        if not fix_mode:
            print("\n💡 Run with --fix to automatically sanitize contaminated fields.")

    print("=" * 70)
    return stats


def main():
    parser = argparse.ArgumentParser(description="Audit and validate Mr.Medico medicine records against filename leakage.")
    parser.add_argument('--fix', action='store_true', help="Safely sanitize invalid fields in the database.")
    parser.add_argument('--dry-run', action='store_true', help="Run audit without modifying database (default).")
    args = parser.parse_args()

    fix_mode = args.fix and not args.dry_run

    app = create_app()
    with app.app_context():
        audit_medicine_records(fix_mode=fix_mode)


if __name__ == '__main__':
    main()
