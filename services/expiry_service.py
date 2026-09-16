from datetime import date, datetime, timedelta
from typing import Dict, List, Any
from sqlalchemy import func
from database import db
from models.medicine import Medicine

class ExpiryService:
    """Deterministic business logic engine for medicine expiry and stock health."""
    
    @staticmethod
    def get_dashboard_summary(user_id: int) -> Dict[str, Any]:
        """Calculates exact real-time inventory and expiry metrics for a user."""
        today = date.today()
        first_day_of_month = today.replace(day=1)
        
        medicines = Medicine.query.filter_by(user_id=user_id).all()
        
        total = len(medicines)
        safe = 0
        expiring_today = 0
        expiring_7_days = 0
        expiring_30_days = 0
        expiring_90_days = 0
        expired = 0
        low_stock = 0
        out_of_stock = 0
        added_this_month = 0
        
        for med in medicines:
            days = (med.expiry_date - today).days
            if days < 0:
                expired += 1
            elif days == 0:
                expiring_today += 1
            elif 1 <= days <= 7:
                expiring_7_days += 1
            elif 8 <= days <= 30:
                expiring_30_days += 1
            elif 31 <= days <= 90:
                expiring_90_days += 1
            else:
                safe += 1
                
            if med.quantity <= 0:
                out_of_stock += 1
            elif med.quantity <= med.minimum_stock:
                low_stock += 1
                
            if med.created_at and med.created_at.date() >= first_day_of_month:
                added_this_month += 1
                
        expiring_soon = expiring_today + expiring_7_days + expiring_30_days
        
        return {
            'total_medicines': total,
            'safe_medicines': safe,
            'expiring_soon': expiring_soon,
            'expired_medicines': expired,
            'low_stock_medicines': low_stock,
            'out_of_stock_medicines': out_of_stock,
            'added_this_month': added_this_month,
            'expiring_today': expiring_today,
            'expiring_7_days': expiring_7_days,
            'expiring_30_days': expiring_30_days,
            'expiring_90_days': expiring_90_days
        }

    @staticmethod
    def get_medicines_expiring_soon(user_id: int, days_threshold: int = 30, limit: int = 10) -> List[Medicine]:
        """Returns medicines expiring in <= days_threshold days (including expired), sorted earliest first."""
        today = date.today()
        target_date = today + timedelta(days=days_threshold)
        
        return Medicine.query.filter(
            Medicine.user_id == user_id,
            Medicine.expiry_date <= target_date
        ).order_by(Medicine.expiry_date.asc()).limit(limit).all()

    @staticmethod
    def get_low_stock_medicines(user_id: int, limit: int = 10) -> List[Medicine]:
        """Returns medicines whose quantity is at or below minimum_stock."""
        return Medicine.query.filter(
            Medicine.user_id == user_id,
            Medicine.quantity <= Medicine.minimum_stock
        ).order_by(Medicine.quantity.asc()).limit(limit).all()

    @staticmethod
    def get_calendar_events(user_id: int, year: int, month: int) -> Dict[str, List[Dict[str, Any]]]:
        """Returns a mapping of 'YYYY-MM-DD' to list of medicines expiring on that date for calendar render."""
        import calendar
        _, num_days = calendar.monthrange(year, month)
        start_date = date(year, month, 1)
        end_date = date(year, month, num_days)
        
        medicines = Medicine.query.filter(
            Medicine.user_id == user_id,
            Medicine.expiry_date >= start_date,
            Medicine.expiry_date <= end_date
        ).order_by(Medicine.expiry_date.asc()).all()
        
        events: Dict[str, List[Dict[str, Any]]] = {}
        for med in medicines:
            date_str = med.expiry_date.strftime('%Y-%m-%d')
            if date_str not in events:
                events[date_str] = []
            events[date_str].append({
                'id': med.id,
                'name': med.name,
                'category': med.category,
                'quantity': med.quantity,
                'status': med.expiry_status,
                'badge_class': med.status_badge_class
            })
            
        return events

    @staticmethod
    def get_analytics_breakdown(user_id: int) -> Dict[str, Any]:
        """Calculates actual database distributions for charts."""
        today = date.today()
        medicines = Medicine.query.filter_by(user_id=user_id).all()
        
        # Category distribution
        categories: Dict[str, int] = {}
        expiry_buckets = {
            'Expired': 0,
            '1-7 Days': 0,
            '8-30 Days': 0,
            '31-90 Days': 0,
            '90+ Days (Safe)': 0
        }
        stock_buckets = {
            'In Stock': 0,
            'Low Stock': 0,
            'Out of Stock': 0
        }
        
        # Monthly additions over the last 6 months
        monthly_counts: Dict[str, int] = {}
        for i in range(5, -1, -1):
            m_date = today.replace(day=1) - timedelta(days=i*28)
            label = m_date.strftime('%b %Y')
            monthly_counts[label] = 0
            
        for med in medicines:
            # Categories
            cat = (med.category or 'Other').capitalize()
            categories[cat] = categories.get(cat, 0) + 1
            
            # Expiry
            days = (med.expiry_date - today).days
            if days < 0:
                expiry_buckets['Expired'] += 1
            elif days <= 7:
                expiry_buckets['1-7 Days'] += 1
            elif days <= 30:
                expiry_buckets['8-30 Days'] += 1
            elif days <= 90:
                expiry_buckets['31-90 Days'] += 1
            else:
                expiry_buckets['90+ Days (Safe)'] += 1
                
            # Stock
            if med.quantity <= 0:
                stock_buckets['Out of Stock'] += 1
            elif med.quantity <= med.minimum_stock:
                stock_buckets['Low Stock'] += 1
            else:
                stock_buckets['In Stock'] += 1
                
            # Monthly additions
            if med.created_at:
                c_label = med.created_at.strftime('%b %Y')
                if c_label in monthly_counts:
                    monthly_counts[c_label] += 1
                    
        return {
            'categories': categories,
            'expiry_buckets': expiry_buckets,
            'stock_buckets': stock_buckets,
            'monthly_additions': monthly_counts
        }
