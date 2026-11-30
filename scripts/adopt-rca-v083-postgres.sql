\set ON_ERROR_STOP on

BEGIN;

DO $$
BEGIN
    IF (SELECT count(*) FROM schema_migrations) <> 1 OR NOT EXISTS (
        SELECT 1 FROM schema_migrations WHERE version = 119 AND NOT dirty
    ) THEN
        RAISE EXCEPTION 'Expected a clean private v0.8.3 migration at version 119';
    END IF;

    IF to_regclass('agent_prompts') IS NOT NULL
        OR to_regclass('agent_run_suspensions') IS NOT NULL
        OR to_regclass('rca_schema_migrations') IS NOT NULL THEN
        RAISE EXCEPTION 'Found an unexpected upstream or RCA migration table';
    END IF;

    IF (SELECT count(*) FROM information_schema.columns
        WHERE table_schema = current_schema() AND (
            (table_name = 'knowledge_bases' AND column_name = 'category'
                AND data_type = 'character varying' AND character_maximum_length = 64 AND is_nullable = 'NO')
            OR (table_name = 'messages' AND column_name = 'execution_result' AND data_type = 'jsonb')
        )) <> 2 OR to_regclass('idx_knowledge_bases_tenant_category') IS NULL THEN
        RAISE EXCEPTION 'Expected the private RCA columns and category index';
    END IF;
END
$$;

CREATE TABLE rca_schema_migrations (version bigint PRIMARY KEY, dirty boolean NOT NULL);
INSERT INTO rca_schema_migrations (version, dirty) VALUES (1, FALSE);
UPDATE schema_migrations SET version = 118 WHERE version = 119;

COMMIT;
