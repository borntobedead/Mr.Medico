import secrets
import hashlib
from datetime import datetime, timezone, timedelta
from database import db
from models.user import User
from models.session import UserSession
from models.auth_token import PasswordResetToken
from services.security_service import SecurityService

class AuthService:
    @staticmethod
    def parse_user_agent(user_agent_str: str) -> tuple[str, str, str]:
        """Extracts rough device, browser, and OS from User-Agent string."""
        if not user_agent_str:
            return "Unknown Device", "Unknown Browser", "Unknown OS"
            
        ua = user_agent_str.lower()
        
        # OS
        if "windows" in ua:
            os_name = "Windows"
        elif "macintosh" in ua or "mac os" in ua:
            os_name = "macOS"
        elif "android" in ua:
            os_name = "Android"
        elif "iphone" in ua or "ipad" in ua:
            os_name = "iOS"
        elif "linux" in ua:
            os_name = "Linux"
        else:
            os_name = "Other OS"
            
        # Browser
        if "edg" in ua:
            browser = "Microsoft Edge"
        elif "chrome" in ua and "safari" in ua and "edg" not in ua:
            browser = "Google Chrome"
        elif "safari" in ua and "chrome" not in ua:
            browser = "Apple Safari"
        elif "firefox" in ua:
            browser = "Mozilla Firefox"
        elif "opera" in ua or "opr" in ua:
            browser = "Opera"
        else:
            browser = "Web Browser"
            
        # Device
        if "mobile" in ua or "android" in ua or "iphone" in ua:
            device = f"Mobile ({os_name})"
        elif "ipad" in ua or "tablet" in ua:
            device = f"Tablet ({os_name})"
        else:
            device = f"Desktop ({os_name})"
            
        return device, browser, os_name

    @classmethod
    def create_session(cls, user: User, request, remember: bool = False) -> tuple[str, UserSession]:
        raw_token = secrets.token_urlsafe(32)
        token_hash = UserSession.hash_token(raw_token)
        
        ua_str = ''
        ip = '127.0.0.1'
        if hasattr(request, 'headers') and hasattr(request.headers, 'get'):
            ua_str = request.headers.get('User-Agent', '')
            ip = request.headers.get('X-Forwarded-For', getattr(request, 'remote_addr', '127.0.0.1')).split(',')[0].strip()
        elif hasattr(request, 'environ'):
            ua_str = request.environ.get('HTTP_USER_AGENT', '')
            ip = request.environ.get('REMOTE_ADDR', '127.0.0.1')
        device, browser, os_name = cls.parse_user_agent(ua_str)
        
        lifetime_days = 30 if remember else 1
        expires_at = datetime.now(timezone.utc) + timedelta(days=lifetime_days)
        
        session = UserSession(
            user_id=user.id,
            session_token_hash=token_hash,
            device_name=device,
            browser=browser,
            os=os_name,
            ip_address=ip,
            expires_at=expires_at,
            is_revoked=False
        )
        db.session.add(session)
        db.session.commit()
        
        SecurityService.log_event(
            event_type='SESSION_CREATED',
            severity='INFO',
            user_id=user.id,
            ip_address=ip,
            details=f"Session established for {user.username} on {device} ({browser})"
        )
        return raw_token, session

    @classmethod
    def validate_session_token(cls, raw_token: str) -> User | None:
        if not raw_token:
            return None
        token_hash = UserSession.hash_token(raw_token)
        session = UserSession.query.filter_by(session_token_hash=token_hash).first()
        if session and session.is_valid():
            session.touch()
            db.session.commit()
            return session.user
        return None

    @classmethod
    def revoke_session(cls, session_id: int, user_id: int) -> bool:
        session = UserSession.query.filter_by(id=session_id, user_id=user_id).first()
        if session and not session.is_revoked:
            session.revoke()
            db.session.commit()
            SecurityService.log_event(
                event_type='SESSION_REVOKED',
                severity='INFO',
                user_id=user_id,
                details=f"User session {session_id} manually revoked"
            )
            return True
        return False

    @classmethod
    def revoke_all_other_sessions(cls, user_id: int, current_raw_token: str = None) -> int:
        current_hash = UserSession.hash_token(current_raw_token) if current_raw_token else None
        active_sessions = UserSession.query.filter(
            UserSession.user_id == user_id,
            UserSession.is_revoked == False
        ).all()
        
        revoked_count = 0
        for s in active_sessions:
            if current_hash and s.session_token_hash == current_hash:
                continue
            s.revoke()
            revoked_count += 1
            
        db.session.commit()
        SecurityService.log_event(
            event_type='ALL_OTHER_SESSIONS_REVOKED',
            severity='HIGH',
            user_id=user_id,
            details=f"Revoked {revoked_count} other active sessions for user"
        )
        return revoked_count

    @classmethod
    def create_password_reset_token(cls, email: str) -> tuple[User | None, str | None]:
        """Creates a single-use 15-minute reset token. Always returns without leaking account existence."""
        if not email:
            return None, None
            
        user = User.query.filter_by(email=email.strip().lower()).first()
        if not user:
            # Anti-enumeration: log event internally but return None
            SecurityService.log_event(
                event_type='PASSWORD_RESET_REQUEST_UNKNOWN',
                severity='LOW',
                details=f"Password reset requested for unregistered email: {email[:3]}***"
            )
            return None, None
            
        # Invalidate existing active tokens for this user
        existing_tokens = PasswordResetToken.query.filter_by(user_id=user.id, used_at=None).all()
        for t in existing_tokens:
            t.mark_used()
            
        raw_token = secrets.token_urlsafe(32)
        token_hash = PasswordResetToken.hash_token(raw_token)
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)
        
        reset_token = PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=expires_at
        )
        db.session.add(reset_token)
        db.session.commit()
        
        SecurityService.log_event(
            event_type='PASSWORD_RESET_TOKEN_ISSUED',
            severity='INFO',
            user_id=user.id,
            details=f"Password reset token generated for {user.username} (expires in 15m)"
        )
        return user, raw_token

    @classmethod
    def validate_password_reset_token(cls, raw_token: str) -> PasswordResetToken | None:
        if not raw_token:
            return None
        token_hash = PasswordResetToken.hash_token(raw_token)
        token_obj = PasswordResetToken.query.filter_by(token_hash=token_hash).first()
        if token_obj and token_obj.is_valid():
            return token_obj
        return None

    @classmethod
    def reset_password_with_token(cls, raw_token: str, new_password: str) -> tuple[bool, str]:
        token_obj = cls.validate_password_reset_token(raw_token)
        if not token_obj:
            return False, "This password reset link is invalid or has expired."
            
        user = token_obj.user
        user.set_password(new_password)
        user.failed_login_attempts = 0
        user.locked_until = None
        token_obj.mark_used()
        
        # Invalidate all existing sessions on password reset for security
        cls.revoke_all_other_sessions(user.id, current_raw_token=None)
        db.session.commit()
        
        SecurityService.log_event(
            event_type='PASSWORD_RESET_SUCCESS',
            severity='HIGH',
            user_id=user.id,
            details=f"Password successfully reset for {user.username}. All active sessions invalidated."
        )
        return True, "Your password has been successfully reset. Please log in with your new password."
