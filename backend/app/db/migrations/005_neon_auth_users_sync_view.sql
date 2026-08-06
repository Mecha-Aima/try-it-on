-- Migration: Create neon_auth.users_sync view over neon_auth.user for backward compatibility
CREATE OR REPLACE VIEW neon_auth.users_sync AS
SELECT 
    id, 
    name AS display_name, 
    email AS primary_email, 
    "createdAt" AS created_at, 
    NULL::timestamp AS deleted_at
FROM neon_auth.user;
