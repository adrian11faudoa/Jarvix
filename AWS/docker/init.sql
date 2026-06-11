-- JARVIX PostgreSQL initialization
-- Runs on first container startup

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";  -- For fast text search

-- Grant permissions
GRANT ALL PRIVILEGES ON DATABASE jarvix TO jarvix;

-- Set timezone
SET timezone = 'UTC';
