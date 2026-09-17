from datetime import datetime, timezone
from database import db

class MedicineKnowledge(db.Model):
    __tablename__ = 'medicine_knowledge'
    
    id = db.Column(db.Integer, primary_key=True)
    canonical_name = db.Column(db.String(255), nullable=False, index=True)
    generic_name = db.Column(db.String(255), nullable=False, index=True)
    brand_names = db.Column(db.JSON, default=list)
    active_ingredients = db.Column(db.JSON, default=list)
    strengths = db.Column(db.JSON, default=list)
    dosage_forms = db.Column(db.JSON, default=list)
    therapeutic_class = db.Column(db.String(150), default='', index=True)
    manufacturer = db.Column(db.String(255), default='')
    country = db.Column(db.String(80), default='Global / India / US')
    
    uses = db.Column(db.Text, default='')
    indications = db.Column(db.JSON, default=list)
    contraindications = db.Column(db.Text, default='')
    warnings = db.Column(db.Text, default='')
    precautions = db.Column(db.Text, default='')
    common_side_effects = db.Column(db.JSON, default=list)
    serious_side_effects = db.Column(db.JSON, default=list)
    interactions = db.Column(db.JSON, default=list)
    storage = db.Column(db.Text, default='Store below 25°C in a dry place away from direct sunlight.')
    pregnancy_information = db.Column(db.Text, default='')
    missed_dose_information = db.Column(db.Text, default='')
    overdose_information = db.Column(db.Text, default='')
    
    source = db.Column(db.String(100), default='RxNorm / DailyMed / IPC / openFDA')
    source_url = db.Column(db.String(500), default='https://dailymed.nlm.nih.gov')
    source_version = db.Column(db.String(50), default='2026.1')
    last_verified_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    data_completeness = db.Column(db.Float, default=0.95)
    
    # Relationships
    brands = db.relationship('MedicineBrand', backref='medicine', lazy='dynamic', cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'canonical_name': self.canonical_name,
            'generic_name': self.generic_name,
            'brand_names': self.brand_names or [],
            'active_ingredients': self.active_ingredients or [],
            'strengths': self.strengths or [],
            'dosage_forms': self.dosage_forms or [],
            'therapeutic_class': self.therapeutic_class,
            'manufacturer': self.manufacturer,
            'country': self.country,
            'uses': self.uses,
            'indications': self.indications or [],
            'contraindications': self.contraindications,
            'warnings': self.warnings,
            'precautions': self.precautions,
            'common_side_effects': self.common_side_effects or [],
            'serious_side_effects': self.serious_side_effects or [],
            'interactions': self.interactions or [],
            'storage': self.storage,
            'pregnancy_information': self.pregnancy_information,
            'missed_dose_information': self.missed_dose_information,
            'overdose_information': self.overdose_information,
            'source': self.source,
            'source_url': self.source_url,
            'source_version': self.source_version,
            'last_verified_at': self.last_verified_at.isoformat() if self.last_verified_at else None,
            'data_completeness': self.data_completeness
        }

class Ingredient(db.Model):
    __tablename__ = 'ingredients'
    
    id = db.Column(db.Integer, primary_key=True)
    canonical_name = db.Column(db.String(255), unique=True, nullable=False, index=True)
    synonyms = db.Column(db.JSON, default=list)
    rxnorm_code = db.Column(db.String(50), nullable=True)
    description = db.Column(db.Text, default='')
    
    def to_dict(self):
        return {
            'id': self.id,
            'canonical_name': self.canonical_name,
            'synonyms': self.synonyms or [],
            'rxnorm_code': self.rxnorm_code,
            'description': self.description
        }

class MedicineBrand(db.Model):
    __tablename__ = 'medicine_brands'
    
    id = db.Column(db.Integer, primary_key=True)
    medicine_knowledge_id = db.Column(db.Integer, db.ForeignKey('medicine_knowledge.id', ondelete='CASCADE'), nullable=False, index=True)
    brand_name = db.Column(db.String(255), nullable=False, index=True)
    manufacturer = db.Column(db.String(255), default='')
    country = db.Column(db.String(80), default='Global / India / US')
    source = db.Column(db.String(100), default='RxNorm / DailyMed / IPC')
    
    def to_dict(self):
        return {
            'id': self.id,
            'medicine_knowledge_id': self.medicine_knowledge_id,
            'brand_name': self.brand_name,
            'manufacturer': self.manufacturer,
            'country': self.country,
            'source': self.source
        }

class MedicineInteraction(db.Model):
    __tablename__ = 'medicine_interactions'
    
    id = db.Column(db.Integer, primary_key=True)
    ingredient_a = db.Column(db.String(255), nullable=False, index=True)
    ingredient_b = db.Column(db.String(255), nullable=False, index=True)
    severity = db.Column(db.String(50), default='Moderate')  # Major, Moderate, Minor
    interaction_description = db.Column(db.Text, default='')
    clinical_management = db.Column(db.Text, default='')
    source = db.Column(db.String(100), default='openFDA / DrugBank Reference')
    
    def to_dict(self):
        return {
            'id': self.id,
            'ingredient_a': self.ingredient_a,
            'ingredient_b': self.ingredient_b,
            'severity': self.severity,
            'interaction_description': self.interaction_description,
            'clinical_management': self.clinical_management,
            'source': self.source
        }
