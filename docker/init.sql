"""Initialize PostgreSQL with required extensions and indexes."""
-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Create database if not exists (handled by Docker)
-- But we can create additional extensions

-- Create indexes for performance (bonus, some already in models)
CREATE INDEX IF NOT EXISTS idx_analyses_org_status 
    ON analyses (organization_id, status) 
    WHERE status != 'completed';

CREATE INDEX IF NOT EXISTS idx_analyses_created_desc 
    ON analyses (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_usage_logs_org_date 
    ON usage_logs (organization_id, date DESC);

CREATE INDEX IF NOT EXISTS idx_search_cache_expires 
    ON search_cache (expires_at) 
    WHERE expires_at > NOW();

-- Materialized view for analytics (daily usage summary)
CREATE MATERIALIZED VIEW IF NOT EXISTS daily_org_usage AS
SELECT 
    organization_id,
    DATE(date) as day,
    COUNT(*) as analyses_count,
    SUM(analyses_count) as total_analyses,
    SUM(groq_tokens_used) as total_tokens,
    SUM(groq_cost_usd) as total_cost
FROM usage_logs
WHERE date >= NOW() - INTERVAL '30 days'
GROUP BY organization_id, DATE(date)
WITH DATA;

-- Refresh function
CREATE OR REPLACE FUNCTION refresh_daily_org_usage()
RETURNS void AS $$
BEGIN
    REFRESH MATERIALIZED VIEW daily_org_usage;
END;
$$ LANGUAGE plpgsql;

-- Function to safely check rate limits
CREATE OR REPLACE FUNCTION check_rate_limit(
    p_organization_id UUID,
    p_resource_type TEXT,
    p_limit INTEGER
) RETURNS BOOLEAN AS $$
DECLARE
    current_count INTEGER;
BEGIN
    -- Count requests in last hour
    SELECT COUNT(*) INTO current_count
    FROM usage_logs
    WHERE organization_id = p_organization_id
    AND date > NOW() - INTERVAL '1 hour';
    
    RETURN current_count < p_limit;
END;
$$ LANGUAGE plpgsql;
