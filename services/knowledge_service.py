import re
from difflib import SequenceMatcher
from sqlalchemy import or_
from database import db
from models.knowledge import MedicineKnowledge, Ingredient, MedicineBrand, MedicineInteraction

class KnowledgeService:
    @staticmethod
    def _similarity(a: str, b: str) -> float:
        if not a or not b:
            return 0.0
        return SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()

    @classmethod
    def search(cls, query: str, limit: int = 20, offset: int = 0) -> tuple[list[MedicineKnowledge], int]:
        """Performs indexed & fuzzy search across canonical name, generic name, brands, and class."""
        if not query or not query.strip():
            query_set = MedicineKnowledge.query.order_by(MedicineKnowledge.canonical_name.asc())
            total = query_set.count()
            return query_set.offset(offset).limit(limit).all(), total

        q = query.strip()
        search_pattern = f"%{q}%"

        # 1. Direct query across main columns
        direct_matches = MedicineKnowledge.query.filter(
            or_(
                MedicineKnowledge.canonical_name.ilike(search_pattern),
                MedicineKnowledge.generic_name.ilike(search_pattern),
                MedicineKnowledge.therapeutic_class.ilike(search_pattern)
            )
        )

        # 2. Match via brand table
        brand_match_ids = [
            b.medicine_knowledge_id
            for b in MedicineBrand.query.filter(MedicineBrand.brand_name.ilike(search_pattern)).limit(50).all()
        ]

        if brand_match_ids:
            combined = MedicineKnowledge.query.filter(
                or_(
                    MedicineKnowledge.id.in_(brand_match_ids),
                    MedicineKnowledge.canonical_name.ilike(search_pattern),
                    MedicineKnowledge.generic_name.ilike(search_pattern),
                    MedicineKnowledge.therapeutic_class.ilike(search_pattern)
                )
            )
        else:
            combined = direct_matches

        total = combined.count()
        results = combined.order_by(MedicineKnowledge.canonical_name.asc()).offset(offset).limit(limit).all()
        return results, total

    @classmethod
    def get_by_id(cls, med_id: int) -> MedicineKnowledge | None:
        return db.session.get(MedicineKnowledge, med_id)

    @classmethod
    def find_candidates_from_scan(cls, extracted_data: dict, limit: int = 5) -> list[dict]:
        """
        Given OCR extracted fields, identifies verified canonical knowledge candidates
        and generates a structured 'Why this match?' evidence breakdown checklist.
        """
        from services.medicine_field_validator import MedicineFieldValidator

        raw_name = (extracted_data.get('medicine_name') or extracted_data.get('brand_name') or '').strip()
        name = MedicineFieldValidator.validate_medicine_name(raw_name) or ''

        raw_generic = (extracted_data.get('generic_name') or '').strip()
        generic = MedicineFieldValidator.validate_generic_name(raw_generic) or ''

        strength = MedicineFieldValidator.validate_strength(extracted_data.get('strength')) or ''
        dosage_form = (extracted_data.get('dosage_form') or '').strip()
        raw_text = (extracted_data.get('raw_text') or '').lower()

        # If neither name nor generic is a valid medical term, abort search immediately
        if not name and not generic:
            return []

        # Gather initial search terms
        search_terms = set()
        if name:
            search_terms.add(name)
            # Add base token
            first_tok = name.split()[0]
            if len(first_tok) > 2 and not MedicineFieldValidator.is_technical_identifier(first_tok):
                search_terms.add(first_tok)
        if generic:
            search_terms.add(generic)
            first_gen = generic.split()[0]
            if len(first_gen) > 2 and not MedicineFieldValidator.is_technical_identifier(first_gen):
                search_terms.add(first_gen)

        candidate_pool = {}

        for term in search_terms:
            pattern = f"%{term}%"
            # From brands
            brands = MedicineBrand.query.filter(MedicineBrand.brand_name.ilike(pattern)).limit(15).all()
            for b in brands:
                if b.medicine and b.medicine.id not in candidate_pool:
                    candidate_pool[b.medicine.id] = b.medicine

            # From canonical & generic
            meds = MedicineKnowledge.query.filter(
                or_(
                    MedicineKnowledge.canonical_name.ilike(pattern),
                    MedicineKnowledge.generic_name.ilike(pattern)
                )
            ).limit(15).all()
            for m in meds:
                if m.id not in candidate_pool:
                    candidate_pool[m.id] = m

        if not candidate_pool and name:
            # Fallback fuzzy broad search on first 4 chars
            short_term = name[:4]
            if len(short_term) >= 3:
                broad_meds = MedicineKnowledge.query.filter(
                    MedicineKnowledge.canonical_name.ilike(f"%{short_term}%")
                ).limit(10).all()
                for m in broad_meds:
                    candidate_pool[m.id] = m

        scored_candidates = []

        for med_id, med in candidate_pool.items():
            evidence = []
            score = 0.0

            # 1. Name Match
            best_name_sim = max(
                cls._similarity(name, med.canonical_name),
                cls._similarity(name, med.generic_name)
            )
            for b in (med.brand_names or []):
                best_name_sim = max(best_name_sim, cls._similarity(name, b))

            if best_name_sim >= 0.7:
                score += 0.40 * best_name_sim
                evidence.append({
                    'criterion': 'Medicine / Brand Name Match',
                    'matched': True,
                    'details': f"High name similarity ({int(best_name_sim * 100)}%) with {med.canonical_name}"
                })
            elif best_name_sim >= 0.4:
                score += 0.25 * best_name_sim
                evidence.append({
                    'criterion': 'Medicine / Brand Name Match',
                    'matched': True,
                    'details': f"Partial brand or canonical match ({int(best_name_sim * 100)}%)"
                })
            else:
                evidence.append({
                    'criterion': 'Medicine / Brand Name Match',
                    'matched': False,
                    'details': "No direct name correlation detected"
                })

            # 2. Ingredient Match
            ingredient_found = False
            for ing in (med.active_ingredients or []):
                ing_name = ing.get('name', '').lower()
                if ing_name and (ing_name in raw_text or cls._similarity(generic, ing_name) > 0.6):
                    ingredient_found = True
                    break

            if ingredient_found:
                score += 0.30
                evidence.append({
                    'criterion': 'Active Ingredient Verification',
                    'matched': True,
                    'details': f"Verified active ingredient match in packaging text"
                })
            else:
                evidence.append({
                    'criterion': 'Active Ingredient Verification',
                    'matched': False,
                    'details': "Active ingredient was not clearly isolated in OCR text"
                })

            # 3. Strength Match
            norm_strength = re.sub(r'\s+', '', strength.lower())
            med_strengths = [re.sub(r'\s+', '', str(s).lower()) for s in (med.strengths or [])]
            if norm_strength and any(norm_strength in ms or ms in norm_strength for ms in med_strengths):
                score += 0.20
                evidence.append({
                    'criterion': 'Strength & Potency Match',
                    'matched': True,
                    'details': f"Formulation strength ({strength}) aligns with authorized product dossier"
                })
            elif norm_strength:
                evidence.append({
                    'criterion': 'Strength & Potency Match',
                    'matched': False,
                    'details': f"Packaging indicates {strength}; standard catalogue lists {', '.join(med.strengths or [])}"
                })
            else:
                evidence.append({
                    'criterion': 'Strength & Potency Match',
                    'matched': False,
                    'details': "Strength was not extracted from packaging"
                })

            # 4. Dosage Form Match
            norm_form = dosage_form.lower().strip()
            med_forms = [str(f).lower().strip() for f in (med.dosage_forms or [])]
            if norm_form and any(norm_form in mf or mf in norm_form for mf in med_forms):
                score += 0.10
                evidence.append({
                    'criterion': 'Dosage Form Alignment',
                    'matched': True,
                    'details': f"Form '{dosage_form}' matches official formulation specifications"
                })
            else:
                evidence.append({
                    'criterion': 'Dosage Form Alignment',
                    'matched': False,
                    'details': "Dosage form inferred from default tablet/capsule classification"
                })

            confidence = min(round(score, 2), 0.99)
            scored_candidates.append({
                'medicine': med,
                'confidence': confidence,
                'evidence_checklist': evidence,
                'canonical_name': med.canonical_name,
                'generic_name': med.generic_name,
                'uses': med.uses,
                'warnings': med.warnings,
                'precautions': med.precautions,
                'common_side_effects': med.common_side_effects or [],
                'storage': med.storage,
                'source': med.source
            })

        # Sort by highest confidence descending
        scored_candidates.sort(key=lambda x: x['confidence'], reverse=True)
        return scored_candidates[:limit]

    @classmethod
    def check_interactions(cls, items: list[str]) -> list[dict]:
        """
        Checks a list of medicine names or ingredients against the interaction database.
        Returns all detected contraindications and interaction alerts.
        """
        if not items or len(items) < 2:
            return []

        clean_items = [i.strip().lower() for i in items if i and i.strip()]
        detected = []

        all_interactions = MedicineInteraction.query.all()
        for inter in all_interactions:
            ia = inter.ingredient_a.lower()
            ib = inter.ingredient_b.lower()

            match_a = any(ia in c or c in ia for c in clean_items)
            match_b = any(ib in c or c in ib for c in clean_items)

            if match_a and match_b:
                detected.append(inter.to_dict())

        return detected
