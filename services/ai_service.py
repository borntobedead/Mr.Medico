import re
from datetime import date
from typing import Dict, Any, List
from models.medicine import Medicine
from services.expiry_service import ExpiryService

class AIService:
    """Intelligent Mr. Medico AI Copilot with strict medical safety guardrails and database retrieval."""
    
    MEDICAL_SAFETY_DISCLAIMER = (
        "\n\n*⚠️ Medical Disclaimer: Mr. Medico is an inventory and informational management assistant. "
        "It does not provide clinical diagnosis, prescribe treatments, or recommend dosage changes. "
        "Always consult a qualified doctor or pharmacist for medical advice.*"
    )
    
    DIAGNOSIS_KEYWORDS = [
        'diagnose', 'symptoms of', 'what disease', 'do i have cancer', 'why do i have chest pain',
        'what illness', 'heart attack', 'cure my'
    ]
    
    DOSAGE_CHANGE_KEYWORDS = [
        'double my dose', 'increase my dosage', 'stop taking', 'should i quit', 'change dose',
        'skip my medicine'
    ]

    @classmethod
    def process_query(cls, user_id: int, message: str, api_key: str = '') -> Dict[str, Any]:
        """Routes user query to database retrieval or general educational explanation."""
        query = message.strip().lower()
        
        # 1. Safety Guardrail: Clinical diagnosis refusal
        if any(kw in query for kw in cls.DIAGNOSIS_KEYWORDS):
            return {
                'response': (
                    "I cannot diagnose medical conditions or evaluate acute symptoms. "
                    "If you or someone else is experiencing severe symptoms or a medical emergency, "
                    "please contact your local emergency medical services or visit a healthcare provider immediately."
                    + cls.MEDICAL_SAFETY_DISCLAIMER
                ),
                'source': 'SAFETY_GUARD',
                'intent': 'DIAGNOSIS_ATTEMPT'
            }
            
        # 2. Safety Guardrail: Prescription or dosage alteration refusal
        if any(kw in query for kw in cls.DOSAGE_CHANGE_KEYWORDS):
            return {
                'response': (
                    "I cannot recommend altering, increasing, or stopping your prescribed medication regimen. "
                    "Dosage modifications must only be made under the direct supervision of your prescribing physician or doctor."
                    + cls.MEDICAL_SAFETY_DISCLAIMER
                ),
                'source': 'SAFETY_GUARD',
                'intent': 'DOSAGE_ALTERATION_ATTEMPT'
            }
            
        # 3. Database Inventory Queries (Factual, zero hallucination)
        if any(w in query for w in ['expired', 'expire', 'expiring']):
            return cls._handle_expiry_query(user_id, query)
            
        if any(w in query for w in ['low stock', 'out of stock', 'restock', 'shortage', 'quantity', 'stock']):
            return cls._handle_stock_query(user_id, query)
            
        if any(w in query for w in ['how many', 'total medicine', 'inventory size', 'summary', 'count']):
            return cls._handle_summary_query(user_id)
            
        if any(w in query for w in ['do i have', 'find', 'search', 'check for', 'lookup']):
            return cls._handle_medicine_lookup(user_id, query)

        # 4. General Educational / Fallback AI
        if api_key:
            try:
                ai_text = cls._call_gemini_educational(query, api_key)
                return {
                    'response': ai_text + cls.MEDICAL_SAFETY_DISCLAIMER,
                    'source': 'GENERAL_EDUCATIONAL_AI',
                    'intent': 'EDUCATIONAL_QUERY'
                }
            except Exception as e:
                print(f"[AIService] Gemini text error: {e}")
                
        # Default helpful guidance
        return {
            'response': (
                "Hello! I am your **Mr. Medico AI Copilot**. Here is what I can help you with from your inventory:\n\n"
                "• *'Which medicines are expiring this month?'*\n"
                "• *'Do I have any expired medicines?'*\n"
                "• *'Which medicines are low on stock?'*\n"
                "• *'Do I have Paracetamol in my cabinet?'*\n"
                "• *'Give me an inventory summary.'*\n\n"
                "How can I assist your medicine management today?"
                + cls.MEDICAL_SAFETY_DISCLAIMER
            ),
            'source': 'ASSISTANT_OVERVIEW',
            'intent': 'HELP'
        }

    @classmethod
    def _handle_expiry_query(cls, user_id: int, query: str) -> Dict[str, Any]:
        """Answers questions about expired and soon-to-expire medicines directly from DB."""
        today = date.today()
        
        if 'already expired' in query or 'have expired' in query or 'are expired' in query:
            expired_meds = Medicine.query.filter(
                Medicine.user_id == user_id,
                Medicine.expiry_date < today
            ).all()
            
            if not expired_meds:
                msg = "✅ **Database Check**: You currently have **no expired medicines** in your inventory! Everything is within its valid date."
            else:
                msg = f"⚠️ **Database Check**: You have **{len(expired_meds)} expired medicine(s)** in your inventory:\n\n"
                for m in expired_meds:
                    msg += f"• **{m.name}** ({m.dosage or m.category}) — Expired on **{m.expiry_date.strftime('%d %b %Y')}** ({m.quantity} {m.form}s remaining)\n"
                msg += "\n*Recommendation: Safely separate and dispose of expired medicines according to your local guidelines.*"
                
            return {'response': msg + cls.MEDICAL_SAFETY_DISCLAIMER, 'source': 'DATABASE_INFORMATION', 'intent': 'EXPIRED_QUERY'}
            
        # Expiring soon / this month
        expiring_meds = ExpiryService.get_medicines_expiring_soon(user_id, days_threshold=30, limit=15)
        if not expiring_meds:
            msg = "✅ **Database Check**: Good news! You have **no medicines expiring within the next 30 days**."
        else:
            msg = f"🔔 **Database Check**: You have **{len(expiring_meds)} medicine(s)** expiring within the next 30 days:\n\n"
            for m in expiring_meds:
                msg += f"• **{m.name}** — {m.status_label} (Batch: {m.batch_number or 'N/A'}, Qty: {m.quantity})\n"
                
        return {'response': msg + cls.MEDICAL_SAFETY_DISCLAIMER, 'source': 'DATABASE_INFORMATION', 'intent': 'EXPIRING_SOON_QUERY'}

    @classmethod
    def _handle_stock_query(cls, user_id: int, query: str) -> Dict[str, Any]:
        """Answers questions regarding inventory shortage."""
        low_stock = ExpiryService.get_low_stock_medicines(user_id, limit=15)
        
        if not low_stock:
            msg = "📦 **Database Check**: All your medicines are currently above their minimum stock thresholds! No immediate restocks needed."
        else:
            msg = f"🛒 **Database Check**: You have **{len(low_stock)} medicine(s)** running low on stock:\n\n"
            for m in low_stock:
                status = "OUT OF STOCK" if m.quantity <= 0 else f"Low ({m.quantity} left, minimum {m.minimum_stock})"
                msg += f"• **{m.name}** — **{status}**\n"
            msg += "\nYou can view and manage these on your **Restock Page**."
            
        return {'response': msg + cls.MEDICAL_SAFETY_DISCLAIMER, 'source': 'DATABASE_INFORMATION', 'intent': 'STOCK_QUERY'}

    @classmethod
    def _handle_summary_query(cls, user_id: int) -> Dict[str, Any]:
        """Gives a quick statistical overview of the user's inventory."""
        summary = ExpiryService.get_dashboard_summary(user_id)
        msg = (
            f"📊 **Mr. Medico Inventory Snapshot**:\n\n"
            f"• **Total Medicines**: {summary['total_medicines']}\n"
            f"• **Safe Items**: {summary['safe_medicines']}\n"
            f"• **Expiring Soon (≤30 days)**: {summary['expiring_soon']}\n"
            f"• **Already Expired**: {summary['expired_medicines']}\n"
            f"• **Low Stock Items**: {summary['low_stock_medicines']}\n"
            f"• **Added This Month**: {summary['added_this_month']}"
        )
        return {'response': msg + cls.MEDICAL_SAFETY_DISCLAIMER, 'source': 'DATABASE_INFORMATION', 'intent': 'SUMMARY_QUERY'}

    @classmethod
    def _handle_medicine_lookup(cls, user_id: int, query: str) -> Dict[str, Any]:
        """Searches user's cabinet for specific named medicine."""
        clean = re.sub(r'(do i have|find|search for|check for|lookup|in my inventory|\?)', '', query).strip()
        if not clean:
            return {'response': "Please provide the name of the medicine you would like me to check in your inventory."}
            
        results = Medicine.query.filter(
            Medicine.user_id == user_id,
            db.or_(
                Medicine.name.ilike(f'%{clean}%'),
                Medicine.generic_name.ilike(f'%{clean}%')
            )
        ).all()
        
        if not results:
            msg = f"🔍 **Database Check**: I could not find any medicine matching '**{clean}**' in your inventory."
        else:
            msg = f"🔍 **Database Check**: Found **{len(results)}** match(es) in your inventory:\n\n"
            for m in results:
                msg += f"• **{m.name}** ({m.dosage}) — {m.quantity} {m.form}(s), Expiry: **{m.expiry_date.strftime('%d %b %Y')}** [{m.expiry_status}]\n"
                
        return {'response': msg + cls.MEDICAL_SAFETY_DISCLAIMER, 'source': 'DATABASE_INFORMATION', 'intent': 'LOOKUP_QUERY'}

    @classmethod
    def _call_gemini_educational(cls, query: str, api_key: str) -> str:
        """Invokes Gemini for general educational explanations with strict grounding."""
        from google import genai
        client = genai.Client(api_key=api_key)
        
        system_instruction = (
            "You are Mr. Medico AI, a helpful health information and medicine inventory assistant. "
            "Explain pharmacological terms and general drug information accurately and concisely. "
            "Never provide personal clinical prescriptions or recommend stopping/starting treatments. "
            "Prefix answers with '[GENERAL EDUCATIONAL INFO]'."
        )
        
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=query,
            config={'system_instruction': system_instruction}
        )
        return response.text.strip()
