-- ============================================================
--  DBD Company Search App - Supabase Database Schema
--  Run this in Supabase SQL Editor
-- ============================================================

-- Enable extensions
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- ============================================================
-- Main companies table
-- ============================================================
CREATE TABLE IF NOT EXISTS companies (
  id              BIGSERIAL PRIMARY KEY,
  reg_number      TEXT        NOT NULL,
  name            TEXT        NOT NULL,
  entity_type     TEXT,
  status          TEXT,
  business_code   TEXT,
  business_name   TEXT,
  province        TEXT,
  capital         NUMERIC(18,2),
  revenue         NUMERIC(18,2),
  profit          NUMERIC(18,2),
  assets          NUMERIC(18,2),
  equity          NUMERIC(18,2),
  risk_score      SMALLINT    DEFAULT 50,
  risk_level      TEXT        DEFAULT 'ปานกลาง',
  created_at      TIMESTAMPTZ DEFAULT NOW(),
  updated_at      TIMESTAMPTZ DEFAULT NOW()
);

-- Unique index on registration number
CREATE UNIQUE INDEX IF NOT EXISTS idx_companies_reg_number
  ON companies (reg_number);

-- Trigram index for fast partial-match search on name (Thai text)
CREATE INDEX IF NOT EXISTS idx_companies_name_trgm
  ON companies USING gin (name gin_trgm_ops);

-- Regular indexes for filters
CREATE INDEX IF NOT EXISTS idx_companies_province   ON companies (province);
CREATE INDEX IF NOT EXISTS idx_companies_status     ON companies (status);
CREATE INDEX IF NOT EXISTS idx_companies_entity_type ON companies (entity_type);
CREATE INDEX IF NOT EXISTS idx_companies_risk_score ON companies (risk_score);

-- ============================================================
-- Search / usage logs table
-- ============================================================
CREATE TABLE IF NOT EXISTS search_logs (
  id            BIGSERIAL PRIMARY KEY,
  query         TEXT,
  search_type   TEXT,        -- 'name' | 'reg_number' | 'province' | 'status'
  results_count INTEGER,
  session_id    TEXT,
  user_agent    TEXT,
  ip_hash       TEXT,        -- hashed for privacy
  created_at    TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_search_logs_created ON search_logs (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_search_logs_type    ON search_logs (search_type);

-- ============================================================
-- AI analysis logs
-- ============================================================
CREATE TABLE IF NOT EXISTS analysis_logs (
  id            BIGSERIAL PRIMARY KEY,
  reg_number    TEXT,
  company_name  TEXT,
  question      TEXT,
  created_at    TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- Row Level Security (RLS)
-- ============================================================
ALTER TABLE companies    ENABLE ROW LEVEL SECURITY;
ALTER TABLE search_logs  ENABLE ROW LEVEL SECURITY;
ALTER TABLE analysis_logs ENABLE ROW LEVEL SECURITY;

-- Public can read companies (read-only)
CREATE POLICY "public_read_companies"
  ON companies FOR SELECT
  TO anon, authenticated
  USING (true);

-- Public can insert search logs
CREATE POLICY "public_insert_search_logs"
  ON search_logs FOR INSERT
  TO anon, authenticated
  WITH CHECK (true);

-- Only service role can read search logs (admin dashboard)
CREATE POLICY "service_read_search_logs"
  ON search_logs FOR SELECT
  TO service_role
  USING (true);

-- Only service role can read analysis logs
CREATE POLICY "service_read_analysis_logs"
  ON analysis_logs FOR SELECT
  TO service_role
  USING (true);

-- Public can insert analysis logs (just for tracking)
CREATE POLICY "public_insert_analysis_logs"
  ON analysis_logs FOR INSERT
  TO anon, authenticated
  WITH CHECK (true);

-- ============================================================
-- Stored functions for search (to handle pagination)
-- ============================================================

-- Search by company name with pagination
CREATE OR REPLACE FUNCTION search_companies(
  p_name      TEXT     DEFAULT NULL,
  p_reg       TEXT     DEFAULT NULL,
  p_province  TEXT     DEFAULT NULL,
  p_status    TEXT     DEFAULT NULL,
  p_limit     INT      DEFAULT 20,
  p_offset    INT      DEFAULT 0
)
RETURNS TABLE (
  id            BIGINT,
  reg_number    TEXT,
  name          TEXT,
  entity_type   TEXT,
  status        TEXT,
  business_name TEXT,
  province      TEXT,
  capital       NUMERIC,
  revenue       NUMERIC,
  profit        NUMERIC,
  assets        NUMERIC,
  equity        NUMERIC,
  risk_score    SMALLINT,
  risk_level    TEXT,
  total_count   BIGINT
)
LANGUAGE plpgsql SECURITY DEFINER AS $$
BEGIN
  RETURN QUERY
  WITH filtered AS (
    SELECT c.*
    FROM companies c
    WHERE
      (p_name     IS NULL OR c.name ILIKE '%' || p_name || '%')
      AND (p_reg      IS NULL OR c.reg_number = p_reg)
      AND (p_province IS NULL OR c.province = p_province)
      AND (p_status   IS NULL OR c.status = p_status)
  )
  SELECT
    f.id, f.reg_number, f.name, f.entity_type, f.status,
    f.business_name, f.province, f.capital, f.revenue,
    f.profit, f.assets, f.equity, f.risk_score, f.risk_level,
    COUNT(*) OVER() AS total_count
  FROM filtered f
  ORDER BY
    CASE WHEN p_name IS NOT NULL
      THEN similarity(f.name, p_name) END DESC NULLS LAST,
    f.name
  LIMIT  p_limit
  OFFSET p_offset;
END;
$$;

-- Admin statistics function (requires service role)
CREATE OR REPLACE FUNCTION get_admin_stats()
RETURNS JSON
LANGUAGE plpgsql SECURITY DEFINER AS $$
DECLARE
  result JSON;
BEGIN
  SELECT json_build_object(
    'total_searches_today',
      (SELECT COUNT(*) FROM search_logs
       WHERE created_at >= CURRENT_DATE),
    'total_searches_week',
      (SELECT COUNT(*) FROM search_logs
       WHERE created_at >= CURRENT_DATE - INTERVAL '7 days'),
    'total_searches_all',
      (SELECT COUNT(*) FROM search_logs),
    'top_queries',
      (SELECT json_agg(t) FROM (
         SELECT query, COUNT(*) AS cnt
         FROM search_logs
         WHERE query IS NOT NULL AND query != ''
           AND created_at >= CURRENT_DATE - INTERVAL '30 days'
         GROUP BY query
         ORDER BY cnt DESC
         LIMIT 10
       ) t),
    'searches_by_type',
      (SELECT json_agg(t) FROM (
         SELECT search_type, COUNT(*) AS cnt
         FROM search_logs
         WHERE created_at >= CURRENT_DATE - INTERVAL '7 days'
         GROUP BY search_type
         ORDER BY cnt DESC
       ) t),
    'searches_by_day',
      (SELECT json_agg(t) FROM (
         SELECT DATE(created_at) AS day, COUNT(*) AS cnt
         FROM search_logs
         WHERE created_at >= CURRENT_DATE - INTERVAL '30 days'
         GROUP BY day
         ORDER BY day
       ) t),
    'ai_analysis_count',
      (SELECT COUNT(*) FROM analysis_logs
       WHERE created_at >= CURRENT_DATE - INTERVAL '7 days')
  ) INTO result;
  RETURN result;
END;
$$;

-- Grant execute on functions to anon
GRANT EXECUTE ON FUNCTION search_companies TO anon, authenticated;

-- ============================================================
-- Done! Run import_csv.py next to populate data.
-- ============================================================
