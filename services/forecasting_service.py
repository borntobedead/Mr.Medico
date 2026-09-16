from datetime import date, timedelta
from typing import List, Dict, Any
from models.medicine import Medicine

class ForecastingService:
    """Provides transparent inventory depletion forecasting and medicine waste analytics."""
    
    @staticmethod
    def forecast_depletion(medicines: List[Medicine]) -> List[Dict[str, Any]]:
        """Calculates estimated stock-out horizon for active medicines."""
        today = date.today()
        forecasts = []
        
        for med in medicines:
            if med.quantity <= 0:
                forecasts.append({
                    'medicine_id': med.id,
                    'name': med.name,
                    'current_stock': 0,
                    'form': med.form,
                    'estimated_weeks': 0,
                    'stockout_date': today.strftime('%d %b %Y'),
                    'status': 'DEPLETED'
                })
                continue
                
            # Estimated depletion rate:
            # If minimum_stock exists, use proportional run-rate; default ~1.5 units per week
            estimated_weekly_rate = max(1.0, med.minimum_stock / 3.0)
            estimated_weeks = round(med.quantity / estimated_weekly_rate, 1)
            projected_days = int(estimated_weeks * 7)
            projected_date = today + timedelta(days=projected_days)
            
            forecasts.append({
                'medicine_id': med.id,
                'name': med.name,
                'current_stock': med.quantity,
                'form': med.form,
                'estimated_weekly_rate': estimated_weekly_rate,
                'estimated_weeks': estimated_weeks,
                'stockout_date': projected_date.strftime('%d %b %Y'),
                'status': 'HEALTHY' if estimated_weeks > 4 else 'DEPLETING_SOON'
            })
            
        return forecasts

    @staticmethod
    def calculate_waste_analytics(medicines: List[Medicine]) -> Dict[str, Any]:
        """Calculates transparent waste metrics based on expired medicines in cabinet."""
        today = date.today()
        expired_items = [m for m in medicines if m.expiry_date < today]
        
        total_expired_count = len(expired_items)
        total_expired_units = sum(m.quantity for m in expired_items)
        
        # Category breakdown of waste
        category_waste: Dict[str, int] = {}
        for m in expired_items:
            cat = m.category or 'other'
            category_waste[cat] = category_waste.get(cat, 0) + m.quantity
            
        highest_waste_category = max(category_waste, key=category_waste.get) if category_waste else 'None'
        
        return {
            'expired_medicines_count': total_expired_count,
            'expired_units_count': total_expired_units,
            'category_waste': category_waste,
            'highest_waste_category': highest_waste_category.capitalize(),
            'waste_rate_pct': round((total_expired_count / len(medicines) * 100) if medicines else 0, 1)
        }
