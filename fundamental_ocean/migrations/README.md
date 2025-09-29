# Database Migrations

This directory contains PostgreSQL database migrations for the fundamental-ocean project.

## 📁 Structure

```
fundamental_ocean/migrations/
├── README.md                           # This file
├── migrate.py                          # Migration runner script
├── 000_migration_tracker.sql           # Creates migration tracking table
├── 001_initial_schema.sql              # Initial database schema
├── 002_add_langgraph_trace_column.sql  # Add langgraph_trace column
└── ...                                 # Future migrations
```

## 🚀 Usage

### Run all pending migrations
```bash
cd /path/to/fundamental-ocean
python fundamental_ocean/migrations/migrate.py
```

### Check migration status
```bash
python fundamental_ocean/migrations/migrate.py --status
```

### Run migrations up to specific version
```bash
python fundamental_ocean/migrations/migrate.py --target 2
```

## 📝 Creating New Migrations

1. **Naming Convention**: `{version}_{description}.sql`
   - Version: 3-digit zero-padded number (e.g., `003`, `010`, `042`)
   - Description: Snake_case description (e.g., `add_user_table`, `create_indexes`)

2. **Example**: `003_add_user_preferences.sql`

3. **Template**:
```sql
-- Migration 003: Add user preferences table
-- Created: YYYY-MM-DD
-- Description: Brief description of what this migration does

-- Your SQL here
CREATE TABLE user_preferences (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id TEXT NOT NULL,
    preferences JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
```

## 🔍 Migration Tracking

- Migrations are tracked in the `schema_migrations` table
- Each migration has a version number, filename, description, and checksum
- The system prevents running the same migration twice
- Checksums help detect if migration files have been modified

## ⚠️ Best Practices

1. **Never modify existing migrations** - Create new ones instead
2. **Test migrations** on a copy of production data first
3. **Backup database** before running migrations in production
4. **Use transactions** - Migrations automatically rollback on error
5. **Keep migrations small** - One logical change per migration
6. **Add comments** - Document what and why you're changing

## 🛠️ Current Schema

The database tracks:
- **Tasks**: Benchmark task definitions
- **Agent Traces**: Conversation history and execution details
- **Traces**: User and benchmark execution traces
- **Verification Results**: Verification scores and traces

## 🔧 Environment Setup

Make sure your `.env` file has the correct database connection:
```bash
DATABASE_URL=postgresql://user:password@host:port/database
```

## 🆘 Troubleshooting

### Migration fails with "relation does not exist"
- Run `python migrate.py --status` to check current state
- Ensure migrations are run in order
- Check if you need to create the database first

### Migration tracking table missing
- Run migration 000 first: `psql $DATABASE_URL -f 000_migration_tracker.sql`

### Want to reset everything
```sql
-- ⚠️ DANGER: This drops all data!
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;
-- Then run migrations from scratch
```
