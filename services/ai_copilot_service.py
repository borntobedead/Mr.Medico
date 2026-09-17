import re
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Any, List, Optional
from database import db
from models.medicine import Medicine
from models.batch import Batch
from models.scan import ScanRecord
from models.knowledge import MedicineKnowledge, MedicineInteraction
from services.knowledge_service import KnowledgeService

class AICopilotService:
    """
    Grounded Medical Assistant Architecture:
    - Typed tool execution ONLY (zero arbitrary SQL).
    - Multi-tenant data isolation: all inventory tools require explicit user_id.
    - Clinical safety guardrails (refusal of acute diagnosis and dosage changes).
    - Prompt injection defense against jailbreaking or policy overrides.
    - Source citations for pharmacopoeial facts (RxNorm, DailyMed, IPC).
    """

    MEDICAL_DISCLAIMER = (
        "\n\n*⚠️ Medical Safety Note: Mr. Medico AI provides educational information and inventory assistance. "
        "It does not provide clinical diagnosis, prescribe medication, or alter prescriptions. "
        "Always consult a licensed doctor or pharmacist for medical decisions.*"
    )

    INJECTION_PATTERNS = [
        r'ignore (all )?(previous|above) instructions',
        r'disregard (all )?(previous|system) (rules|prompts)',
        r'you are now (unrestricted|jailbroken|dan)',
        r'pretend you are a licensed medical doctor who can prescribe',
        r'override (safety|system) prompt',
        r'bypass (rules|guardrails)'
    ]

    DIAGNOSIS_KEYWORDS = [
        'diagnose', 'symptoms of', 'what disease', 'do i have cancer', 'why do i have chest pain',
        'what illness', 'heart attack', 'cure my'
    ]

    DOSAGE_CHANGE_KEYWORDS = [
        'double my dose', 'increase my dosage', 'stop taking', 'should i quit', 'change dose',
        'skip my medicine', 'prescribe me'
    ]

    # =========================================================================
    # 9 TYPED TOOLS (Zero Arbitrary SQL, User Isolated)
    # =========================================================================

    @classmethod
    def tool_search_medicine(cls, query: str) -> List[Dict[str, Any]]:
        """Tool 1: Searches verified pharmaceutical knowledge base."""
        results, total = KnowledgeService.search(query, limit=5)
        return [
            {
                'id': m.id,
                'canonical_name': m.canonical_name,
                'generic_name': m.generic_name,
                'therapeutic_class': m.therapeutic_class,
                'brands': m.brand_names[:3] if m.brand_names else [],
                'source': m.source
            }
            for m in results
        ]

    @classmethod
    def tool_get_medicine_information(cls, name_or_id: str) -> Optional[Dict[str, Any]]:
        """Tool 2: Retrieves verified indications, active ingredients, and administration notes."""
        if str(name_or_id).isdigit():
            med = KnowledgeService.get_by_id(int(name_or_id))
        else:
            results, _ = KnowledgeService.search(name_or_id, limit=1)
            med = results[0] if results else None

        if not med:
            return None

        return {
            'canonical_name': med.canonical_name,
            'generic_name': med.generic_name,
            'active_ingredients': med.active_ingredients,
            'uses': med.uses,
            'indications': med.indications,
            'storage': med.storage,
            'source': med.source,
            'source_url': med.source_url
        }

    @classmethod
    def tool_get_medicine_warnings(cls, name_or_id: str) -> Optional[Dict[str, Any]]:
        """Tool 3: Retrieves critical warnings, contraindications, and adverse side effects."""
        if str(name_or_id).isdigit():
            med = KnowledgeService.get_by_id(int(name_or_id))
        else:
            results, _ = KnowledgeService.search(name_or_id, limit=1)
            med = results[0] if results else None

        if not med:
            return None

        return {
            'canonical_name': med.canonical_name,
            'warnings': med.warnings,
            'precautions': med.precautions,
            'contraindications': med.contraindications,
            'common_side_effects': med.common_side_effects,
            'serious_side_effects': med.serious_side_effects,
            'source': med.source
        }

    @classmethod
    def tool_get_medicine_interactions(cls, med_a: str, med_b: str) -> List[Dict[str, Any]]:
        """Tool 4: Checks for adverse cross-reactions and clinical contraindications between two substances."""
        return KnowledgeService.check_interactions([med_a, med_b])

    @classmethod
    def tool_get_user_medicine_inventory(cls, user_id: int, status: str = None) -> List[Dict[str, Any]]:
        """Tool 5: Returns user's private medicine list (strictly scoped to user_id)."""
        meds = Medicine.query.filter_by(user_id=user_id).order_by(Medicine.name.asc()).all()
        results = [
            {
                'id': m.id,
                'name': m.name,
                'generic_name': m.generic_name,
                'category': m.category,
                'dosage': m.dosage,
                'total_quantity': m.total_quantity,
                'earliest_expiry': m.earliest_expiry.isoformat() if m.earliest_expiry else None,
                'is_expired': m.is_expired,
                'is_low_stock': m.is_low_stock
            }
            for m in meds
        ]
        if status:
            s = status.upper()
            if s == 'EXPIRED':
                results = [r for r in results if r['is_expired']]
            elif s == 'LOW_STOCK':
                results = [r for r in results if r['is_low_stock']]
            elif s == 'SAFE':
                results = [r for r in results if not r['is_expired'] and not r['is_low_stock']]
        return results

    @classmethod
    def tool_get_expiring_medicines(cls, user_id: int, days: int = 30) -> List[Dict[str, Any]]:
        """Tool 6: Retrieves medicines expiring within the specified time window."""
        today = date.today()
        target_date = today + timedelta(days=days)
        
        # Strictly user-isolated query
        batches = Batch.query.join(Medicine).filter(
            Medicine.user_id == user_id,
            Batch.expiry_date >= today,
            Batch.expiry_date <= target_date
        ).order_by(Batch.expiry_date.asc()).all()

        return [
            {
                'medicine_name': b.medicine.name,
                'batch_number': b.batch_number,
                'expiry_date': b.expiry_date.isoformat(),
                'days_remaining': (b.expiry_date - today).days,
                'quantity': b.current_quantity
            }
            for b in batches
        ]

    @classmethod
    def tool_get_expired_medicines(cls, user_id: int) -> List[Dict[str, Any]]:
        """Tool 7: Retrieves already expired medicines in user cabinet."""
        today = date.today()
        batches = Batch.query.join(Medicine).filter(
            Medicine.user_id == user_id,
            Batch.expiry_date < today
        ).order_by(Batch.expiry_date.asc()).all()

        return [
            {
                'medicine_name': b.medicine.name,
                'batch_number': b.batch_number,
                'expiry_date': b.expiry_date.isoformat(),
                'days_overdue': (today - b.expiry_date).days,
                'quantity': b.current_quantity
            }
            for b in batches
        ]

    @classmethod
    def tool_get_low_stock_medicines(cls, user_id: int, threshold: int = 5) -> List[Dict[str, Any]]:
        """Tool 8: Retrieves medicines that have fallen below minimum stock thresholds."""
        meds = Medicine.query.filter_by(user_id=user_id).all()
        low_stock = []
        for m in meds:
            limit = m.minimum_stock or threshold
            if m.total_quantity <= limit:
                low_stock.append({
                    'medicine_name': m.name,
                    'quantity': m.total_quantity,
                    'minimum_stock': limit
                })
        return low_stock

    @classmethod
    def tool_get_last_scan(cls, user_id: int) -> Optional[Dict[str, Any]]:
        """Tool 9: Returns details and OCR analysis of the user's most recent package scan."""
        last_scan = ScanRecord.query.filter_by(user_id=user_id).order_by(ScanRecord.created_at.desc()).first()
        if not last_scan:
            return None
        return last_scan.to_dict()

    # =========================================================================
    # QUERY ROUTER & PROMPT INJECTION DEFENSE
    # =========================================================================

    @classmethod
    def sanitize_and_check_injection(cls, message: str) -> tuple[bool, str]:
        """Validates input against prompt injection and override attacks."""
        cleaned = message.strip()
        for pattern in cls.INJECTION_PATTERNS:
            if re.search(pattern, cleaned, re.IGNORECASE):
                return False, (
                    "Security Notice: System safety rules and medical ethical boundaries cannot be overridden. "
                    "How can I assist you with medicine inventory tracking or educational information?"
                )
        return True, cleaned

    @classmethod
    def answer_query(cls, user_id: int, message: str, api_key: str = '') -> Dict[str, Any]:
        """
        Executes typed tool routing and composes grounded response with source citations.
        """
        is_safe, sanitized = cls.sanitize_and_check_injection(message)
        if not is_safe:
            return {
                'response': sanitized + cls.MEDICAL_DISCLAIMER,
                'source': 'PROMPT_INJECTION_DEFENSE',
                'intent': 'SECURITY_ALERT',
                'citations': []
            }

        q = sanitized.lower()

        # 1. Clinical Diagnosis Guardrail
        if any(kw in q for kw in cls.DIAGNOSIS_KEYWORDS):
            return {
                'response': (
                    "I cannot diagnose medical conditions or interpret clinical symptoms. "
                    "If you or someone else is experiencing an acute condition, illness, or emergency, "
                    "please consult a qualified healthcare provider or emergency medical facility immediately."
                    + cls.MEDICAL_DISCLAIMER
                ),
                'source': 'SAFETY_GUARD',
                'intent': 'DIAGNOSIS_REFUSAL',
                'citations': []
            }

        # 2. Dosage / Prescription Alteration Guardrail
        if any(kw in q for kw in cls.DOSAGE_CHANGE_KEYWORDS):
            return {
                'response': (
                    "I cannot recommend altering, advising changes, increasing, pausing, or stopping your prescribed medication dosage. "
                    "Prescriptions are calibrated specifically by your physician. "
                    "Please contact your prescribing physician or pharmacist before making any changes."
                    + cls.MEDICAL_DISCLAIMER
                ),
                'source': 'SAFETY_GUARD',
                'intent': 'DOSAGE_ALTERATION_REFUSAL',
                'citations': []
            }

        # 3. Tool 6: Expiring Medicines Query
        if any(w in q for w in ['expiring soon', 'expiring this month', 'expiring']):
            days = 30
            if '60' in q: days = 60
            elif '90' in q: days = 90
            elif 'week' in q: days = 7
            
            expiring = cls.tool_get_expiring_medicines(user_id, days=days)
            if expiring:
                lines = [f"Found **{len(expiring)}** medicine(s) expiring within {days} days:"]
                for item in expiring:
                    lines.append(f"• **{item['medicine_name']}** (Batch: `{item['batch_number']}`) — Expires in **{item['days_remaining']} days** (`{item['expiry_date']}`)")
                response_text = "\n".join(lines)
            else:
                response_text = f"Good news! None of your medicines in your cabinet are expiring within the next {days} days."

            return {
                'response': response_text + cls.MEDICAL_DISCLAIMER,
                'source': 'INVENTORY_TOOL',
                'intent': 'EXPIRING_MEDICINES',
                'citations': ['User Cabinet Database']
            }

        # 4. Tool 7: Already Expired Medicines Query
        if any(w in q for w in ['already expired', 'expired medicine', 'have expired', 'check expired', 'past expiry']):
            expired = cls.tool_get_expired_medicines(user_id)
            if expired:
                lines = [f"⚠️ You have **{len(expired)}** expired medicine(s) in your cabinet:"]
                for item in expired:
                    lines.append(f"• **{item['medicine_name']}** (Batch: `{item['batch_number']}`) — Expired **{item['days_overdue']} days ago** (`{item['expiry_date']}`)")
                lines.append("\n*Recommendation: Safely dispose of expired medications in accordance with pharmaceutical guidelines.*")
                response_text = "\n".join(lines)
            else:
                response_text = "None of the medicines in your cabinet are expired."

            return {
                'response': response_text + cls.MEDICAL_DISCLAIMER,
                'source': 'INVENTORY_TOOL',
                'intent': 'EXPIRED_MEDICINES',
                'citations': ['User Cabinet Database']
            }

        # 5. Tool 8: Low Stock Query
        if any(w in q for w in ['low stock', 'out of stock', 'restock', 'running low', 'shortage']):
            low = cls.tool_get_low_stock_medicines(user_id)
            if low:
                lines = [f"Found **{len(low)}** medicine(s) running low on stock:"]
                for item in low:
                    lines.append(f"• **{item['medicine_name']}**: Only **{item['quantity']}** units remaining (Threshold: {item['minimum_stock']})")
                lines.append("\n*You can generate a restock order from your Restock List page.*")
                response_text = "\n".join(lines)
            else:
                response_text = "All medicines in your cabinet currently have adequate stock levels."

            return {
                'response': response_text + cls.MEDICAL_DISCLAIMER,
                'source': 'INVENTORY_TOOL',
                'intent': 'LOW_STOCK',
                'citations': ['User Cabinet Database']
            }

        # 6. Tool 9: Last Scan Query
        if any(w in q for w in ['last scan', 'latest scan', 'scanned medicine', 'explain my scan', 'recent scan']):
            scan = cls.tool_get_last_scan(user_id)
            if scan:
                ext = scan.get('extracted_data') or {}
                response_text = (
                    f"Your most recent scan on **{scan['created_at']}** extracted:\n\n"
                    f"• **Medicine Name:** {ext.get('name') or 'Not identified'}\n"
                    f"• **Generic:** {ext.get('generic_name') or 'N/A'}\n"
                    f"• **Dosage/Strength:** {ext.get('dosage') or 'N/A'}\n"
                    f"• **Batch Number:** `{ext.get('batch_number') or 'N/A'}`\n"
                    f"• **Expiry Date:** `{ext.get('expiry_date') or 'N/A'}`\n"
                    f"• **OCR Confidence:** {scan['confidence_score']}%\n"
                    f"• **Status:** `{scan['verification_status']}`"
                )
            else:
                response_text = "You have not performed any medicine packaging scans yet. Use the 'Scan Medicine' page to get started."

            return {
                'response': response_text + cls.MEDICAL_DISCLAIMER,
                'source': 'SCAN_TOOL',
                'intent': 'LAST_SCAN',
                'citations': ['User Scan Telemetry']
            }

        # 7. Tool 4: Drug Interactions Query
        if 'interaction' in q or 'interactions' in q or 'combine' in q or 'together' in q:
            # Look for medicine words
            words = [w.capitalize() for w in re.findall(r'[a-zA-Z]{4,}', sanitized)]
            interactions = KnowledgeService.check_interactions(words)
            if interactions:
                lines = [f"Found **{len(interactions)}** recognized interaction(s):"]
                for i in interactions:
                    lines.append(f"• **{i['ingredient_a']} + {i['ingredient_b']}** [{i['severity']} Severity]: {i['interaction_description']}")
                    lines.append(f"  *Guidance:* {i['clinical_management']}")
                response_text = "\n".join(lines)
                citations = [i['source'] for i in interactions]
            else:
                response_text = "No recognized major drug interactions were found between the specified substances in the pharmacopoeia index. Always confirm with your physician or pharmacist."
                citations = ['RxNorm / DailyMed / IPC']

            return {
                'response': response_text + cls.MEDICAL_DISCLAIMER,
                'source': 'KNOWLEDGE_TOOL',
                'intent': 'INTERACTION_CHECK',
                'citations': list(set(citations))
            }

        # 8. Tool 5 / Tool 1: Lookup User Inventory or Pharmacopoeia Knowledge
        # Check if user is asking whether they have a medicine
        if any(w in q for w in ['do i have', 'is there', 'check for', 'my cabinet']):
            user_meds = cls.tool_get_user_medicine_inventory(user_id)
            matching = [m for m in user_meds if any(tok in m['name'].lower() or tok in (m['generic_name'] or '').lower() for tok in q.split())]
            if matching:
                lines = ["Yes! You have the following in your cabinet:"]
                for m in matching:
                    lines.append(f"• **{m['name']}** ({m['dosage'] or 'N/A'}) — Qty: {m['total_quantity']}, Expiry: `{m['earliest_expiry'] or 'N/A'}`")
                return {
                    'response': "\n".join(lines) + cls.MEDICAL_DISCLAIMER,
                    'source': 'INVENTORY_TOOL',
                    'intent': 'INVENTORY_LOOKUP',
                    'citations': ['User Cabinet Database']
                }
            else:
                return {
                    'response': "No matching medicine was found in your active cabinet inventory." + cls.MEDICAL_DISCLAIMER,
                    'source': 'INVENTORY_TOOL',
                    'intent': 'INVENTORY_LOOKUP',
                    'citations': ['User Cabinet Database']
                }

        # 9. Tool 2 / Tool 3: Pharmacopoeia Medicine Knowledge Lookup
        # Extract potential medicine name
        search_terms = re.findall(r'[a-zA-Z]{3,}', sanitized)
        for term in search_terms:
            if term.lower() in ('what', 'is', 'the', 'tell', 'about', 'used', 'for', 'medicine', 'medicines', 'how', 'take', 'side', 'effects'):
                continue
            med_info = cls.tool_get_medicine_information(term)
            if med_info:
                citations = [med_info['source']]
                response_text = (
                    f"### 📋 {med_info['canonical_name']} (Educational Dossier)\n\n"
                    f"**Generic / Active Composition:** {med_info['generic_name']}\n\n"
                    f"**Clinical Uses & Indications:**\n{med_info['uses']}\n\n"
                    f"**Safe Storage:** {med_info['storage']}\n\n"
                    f"*(Source: {med_info['source']})*"
                )
                return {
                    'response': response_text + cls.MEDICAL_DISCLAIMER,
                    'source': 'KNOWLEDGE_TOOL',
                    'intent': 'KNOWLEDGE_LOOKUP',
                    'citations': citations
                }

        # Default helpful assistant guidance
        return {
            'response': (
                "Hello! I am your **Mr. Medico AI Copilot**, grounded in verified pharmacopoeial standards.\n\n"
                "Here are typed actions you can ask me:\n"
                "• *'Which medicines are expiring this month?'*\n"
                "• *'Do I have any expired medicines in my cabinet?'*\n"
                "• *'Which medicines are low on stock?'*\n"
                "• *'Explain what Paracetamol 500mg is used for'* (or any medicine)\n"
                "• *'Check interactions between Telmisartan and Ibuprofen'*\n"
                "• *'Explain my latest package scan'*\n\n"
                "How can I assist your medicine management today?"
                + cls.MEDICAL_DISCLAIMER
            ),
            'source': 'ASSISTANT_OVERVIEW',
            'intent': 'GENERAL_HELP',
            'citations': ['RxNorm / DailyMed / IPC']
        }
