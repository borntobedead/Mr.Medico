-- ==============================================================================
-- MR. MEDICO — PRODUCTION ROW LEVEL SECURITY (RLS) & MULTI-TENANT ISOLATION
-- Target: PostgreSQL 14+ / Supabase
-- Description: Enforces strict cryptographic isolation between user vaults.
-- Supports dual runtime: Supabase Auth (auth.uid()) & Application Context (app.current_user_id)
-- ==============================================================================

-- 1. Enable RLS on all user-scoped tables
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE password_reset_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE medicines ENABLE ROW LEVEL SECURITY;
ALTER TABLE batches ENABLE ROW LEVEL SECURITY;
ALTER TABLE medicine_timeline ENABLE ROW LEVEL SECURITY;
ALTER TABLE scan_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE medicine_field_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE family_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE security_events ENABLE ROW LEVEL SECURITY;

-- 2. Helper function to extract current authenticated user ID
CREATE OR REPLACE FUNCTION get_current_user_id() RETURNS text AS $$
BEGIN
    -- First check Supabase JWT auth.uid()
    IF auth.uid() IS NOT NULL THEN
        RETURN auth.uid()::text;
    END IF;
    -- Fallback to session configuration setting set by application middleware
    RETURN NULLIF(current_setting('app.current_user_id', true), '');
END;
$$ LANGUAGE plpgsql STABLE;

-- 3. Users Table Policies
CREATE POLICY "Users can only read and update their own profile"
ON users FOR ALL
USING (id::text = get_current_user_id())
WITH CHECK (id::text = get_current_user_id());

-- 4. User Sessions Table Policies
CREATE POLICY "Users can manage their own sessions"
ON user_sessions FOR ALL
USING (user_id::text = get_current_user_id())
WITH CHECK (user_id::text = get_current_user_id());

-- 5. Password Reset Tokens Table Policies
CREATE POLICY "Users can access their own reset tokens"
ON password_reset_tokens FOR ALL
USING (user_id::text = get_current_user_id())
WITH CHECK (user_id::text = get_current_user_id());

-- 6. Medicines Table Policies (Strict Vault Isolation)
CREATE POLICY "Strict user medicine vault isolation"
ON medicines FOR ALL
USING (user_id::text = get_current_user_id())
WITH CHECK (user_id::text = get_current_user_id());

-- 7. Batches Table Policies
CREATE POLICY "Strict batch inventory isolation via medicine ownership"
ON batches FOR ALL
USING (
    EXISTS (
        SELECT 1 FROM medicines m
        WHERE m.id = batches.medicine_id
        AND m.user_id::text = get_current_user_id()
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM medicines m
        WHERE m.id = batches.medicine_id
        AND m.user_id::text = get_current_user_id()
    )
);

-- 8. Medicine Timeline Policies
CREATE POLICY "Strict timeline isolation via medicine ownership"
ON medicine_timeline FOR ALL
USING (
    EXISTS (
        SELECT 1 FROM medicines m
        WHERE m.id = medicine_timeline.medicine_id
        AND m.user_id::text = get_current_user_id()
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM medicines m
        WHERE m.id = medicine_timeline.medicine_id
        AND m.user_id::text = get_current_user_id()
    )
);

-- 9. Scan Records Table Policies
CREATE POLICY "User scan history isolation"
ON scan_records FOR ALL
USING (user_id::text = get_current_user_id())
WITH CHECK (user_id::text = get_current_user_id());

-- 10. Medicine Field Evidence Policies
CREATE POLICY "OCR field evidence isolation"
ON medicine_field_evidence FOR ALL
USING (
    EXISTS (
        SELECT 1 FROM scan_records s
        WHERE s.id = medicine_field_evidence.scan_record_id
        AND s.user_id::text = get_current_user_id()
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM scan_records s
        WHERE s.id = medicine_field_evidence.scan_record_id
        AND s.user_id::text = get_current_user_id()
    )
);

-- 11. Family Members Table Policies
CREATE POLICY "Family profiles isolation"
ON family_members FOR ALL
USING (user_id::text = get_current_user_id())
WITH CHECK (user_id::text = get_current_user_id());

-- 12. Notifications Table Policies
CREATE POLICY "User notifications isolation"
ON notifications FOR ALL
USING (user_id::text = get_current_user_id())
WITH CHECK (user_id::text = get_current_user_id());

-- 13. Public Knowledge Base Tables (Read-only for all users)
ALTER TABLE medicine_knowledge ENABLE ROW LEVEL SECURITY;
ALTER TABLE ingredients ENABLE ROW LEVEL SECURITY;
ALTER TABLE medicine_brands ENABLE ROW LEVEL SECURITY;
ALTER TABLE medicine_interactions ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Public read access to verified medicine knowledge"
ON medicine_knowledge FOR SELECT USING (true);

CREATE POLICY "Public read access to ingredients"
ON ingredients FOR SELECT USING (true);

CREATE POLICY "Public read access to medicine brands"
ON medicine_brands FOR SELECT USING (true);

CREATE POLICY "Public read access to medicine interactions"
ON medicine_interactions FOR SELECT USING (true);
