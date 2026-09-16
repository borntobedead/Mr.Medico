import csv
import io
from datetime import datetime, date
from typing import List, Dict, Any
from models.medicine import Medicine
from services.expiry_service import ExpiryService

class ReportService:
    """Generates CSV and print-ready reports of the user's medicine inventory."""
    
    @staticmethod
    def generate_csv(user_id: int) -> str:
        """Exports the user's complete inventory as a clean CSV string."""
        medicines = Medicine.query.filter_by(user_id=user_id).order_by(Medicine.expiry_date.asc()).all()
        
        output = io.StringIO()
        writer = csv.writer(output)
        
        # CSV Headers
        writer.writerow([
            'Medicine ID',
            'Name',
            'Generic Name',
            'Brand Name',
            'Manufacturer',
            'Category',
            'Dosage',
            'Form',
            'Quantity',
            'Minimum Stock',
            'Stock Status',
            'Batch Number',
            'Manufacturing Date',
            'Expiry Date',
            'Days Until Expiry',
            'Expiry Status',
            'Family Member',
            'Storage Condition',
            'Prescription Required',
            'Notes'
        ])
        
        for m in medicines:
            writer.writerow([
                m.id,
                m.name,
                m.generic_name,
                m.brand_name,
                m.manufacturer,
                m.category,
                m.dosage,
                m.form,
                m.quantity,
                m.minimum_stock,
                m.stock_status,
                m.batch_number,
                m.manufacturing_date.strftime('%Y-%m-%d') if m.manufacturing_date else '',
                m.expiry_date.strftime('%Y-%m-%d') if m.expiry_date else '',
                m.days_until_expiry,
                m.expiry_status,
                m.family_member.name if m.family_member else 'Unassigned',
                m.storage_condition,
                'Yes' if m.prescription_required else 'No',
                m.notes
            ])
            
        return output.getvalue()

    @staticmethod
    def get_report_data(user_id: int) -> Dict[str, Any]:
        """Gathers aggregated metrics and sorted inventory for printable report."""
        summary = ExpiryService.get_dashboard_summary(user_id)
        medicines = Medicine.query.filter_by(user_id=user_id).order_by(Medicine.expiry_date.asc()).all()
        
        return {
            'generated_at': datetime.now().strftime('%d %B %Y, %I:%M %p'),
            'summary': summary,
            'medicines': medicines
        }
