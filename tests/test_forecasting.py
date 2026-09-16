import pytest
from datetime import date, timedelta
from database import db
from models.medicine import Medicine
from models.batch import Batch
from models.timeline import MedicineTimeline
from services.forecasting_service import ForecastingService

def test_forecast_depletion_calculation():
    """Verifies that run-rate depletion forecasting produces days of supply and stockout date."""
    med = Medicine(
        id=1,
        name="Metformin 500mg",
        dosage="500mg",
        quantity=60,
        minimum_stock=6,
        expiry_date=date.today() + timedelta(days=180)
    )
    # 60 units / 2.0 estimated_weekly_rate = 30 weeks of supply
    forecasts = ForecastingService.forecast_depletion([med])
    assert len(forecasts) == 1
    f = forecasts[0]
    assert f['medicine_id'] == 1
    assert f['current_stock'] == 60
    assert f['estimated_weekly_rate'] == 2.0
    assert f['estimated_weeks'] == 30.0
    assert f['status'] == 'HEALTHY'

def test_waste_analytics_calculation():
    """Verifies waste metrics calculation for expired medicines."""
    expired_med = Medicine(
        id=1,
        name="Expired Amoxicillin",
        quantity=15,
        category='capsule',
        expiry_date=date.today() - timedelta(days=10)
    )
    safe_med = Medicine(
        id=2,
        name="Safe Vitamin C",
        quantity=30,
        category='tablet',
        expiry_date=date.today() + timedelta(days=90)
    )

    waste = ForecastingService.calculate_waste_analytics([expired_med, safe_med])
    assert waste['expired_medicines_count'] == 1
    assert waste['expired_units_count'] == 15
    assert waste['highest_waste_category'] == 'Capsule'
    assert waste['category_waste']['capsule'] == 15
    assert waste['waste_rate_pct'] == 50.0
