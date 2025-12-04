benchmark_programmatic_scores
```SQL
-- Sequence and defined type
CREATE SEQUENCE IF NOT EXISTS benchmark_programmatic_scores_id_seq;

-- Table Definition
CREATE TABLE "public"."benchmark_programmatic_scores" (
    "id" int4 NOT NULL DEFAULT nextval('benchmark_programmatic_scores_id_seq'::regclass),
    "score" float8 NOT NULL,
    "original_task_id" varchar(255) NOT NULL,
    "run_id" varchar(255),
    "trial_number" int4 NOT NULL,
    "ranges_compared" jsonb DEFAULT '[]'::jsonb,
    "golden_query_hash" varchar(64),
    "num_ranges" int4,
    "model" varchar(100),
    "timestamp" timestamptz NOT NULL,
    "execution_time_ms" int4,
    "golden_file" text,
    "output_file" text,
    "metadata" jsonb DEFAULT '{}'::jsonb,
    "created_at" timestamptz DEFAULT CURRENT_TIMESTAMP,
    "verification_type" varchar(100),
    "target_url" text,
    "tags" jsonb,
    "annotated_output_file" text,
    PRIMARY KEY ("id")
);


-- Indices
CREATE INDEX idx_prog_original_task_id ON public.benchmark_programmatic_scores USING btree (original_task_id);
CREATE INDEX idx_prog_timestamp ON public.benchmark_programmatic_scores USING btree ("timestamp");
CREATE INDEX idx_prog_run_id ON public.benchmark_programmatic_scores USING btree (run_id);
CREATE INDEX idx_prog_score ON public.benchmark_programmatic_scores USING btree (score);
CREATE INDEX idx_prog_golden_query_hash ON public.benchmark_programmatic_scores USING btree (golden_query_hash);
```

benchmark_runs
```SQL
-- Table Definition
CREATE TABLE "public"."benchmark_runs" (
    "run_id" varchar(255) NOT NULL,
    "benchmark_type" varchar(20) NOT NULL CHECK ((benchmark_type)::text = ANY (ARRAY[('shortcut'::character varying)::text, ('longcut'::character varying)::text, ('external'::character varying)::text])),
    "target_url" text,
    "api_url" text,
    "agent_commit_id" varchar(64),
    "created_at" timestamptz DEFAULT CURRENT_TIMESTAMP,
    "total_tasks" int4 NOT NULL,
    "expected_verifications_per_task" int4 DEFAULT 0,
    "expected_programmatic_per_task" int4 DEFAULT 0,
    "completed_stage1" int4 DEFAULT 0,
    "failed_stage1" int4 DEFAULT 0,
    "completed_verifications" int4 DEFAULT 0,
    "completed_programmatic" int4 DEFAULT 0,
    "fully_complete" bool DEFAULT false,
    "completed_at" timestamptz,
    "metadata" jsonb DEFAULT '{}'::jsonb,
    PRIMARY KEY ("run_id")
);


-- Indices
CREATE INDEX idx_benchmark_runs_run_id ON public.benchmark_runs USING btree (run_id);
CREATE INDEX idx_benchmark_runs_fully_complete ON public.benchmark_runs USING btree (fully_complete);
CREATE INDEX idx_benchmark_runs_created_at ON public.benchmark_runs USING btree (created_at DESC);
CREATE INDEX idx_benchmark_runs_type ON public.benchmark_runs USING btree (benchmark_type);
```

benchmark_test_cases
```SQL
-- Table Definition
CREATE TABLE "public"."benchmark_test_cases" (
    "task_id" varchar(255) NOT NULL,
    "uuid" uuid DEFAULT gen_random_uuid(),
    "user_query" text NOT NULL,
    "golden_query" text,
    "verifiers_dict" jsonb DEFAULT '{"check_content": true, "check_formatting": true}'::jsonb,
    "supplementary_files" jsonb DEFAULT '[]'::jsonb,
    "tags" jsonb DEFAULT '[]'::jsonb,
    "created_at" timestamptz DEFAULT CURRENT_TIMESTAMP,
    "updated_at" timestamptz DEFAULT CURRENT_TIMESTAMP,
    "golden_diff" text,
    "extracted_ranges" jsonb DEFAULT '[]'::jsonb,
    "golden_query_hash" varchar(64),
    "verification_script_path" varchar(255),
    "metadata" jsonb,
    "initial_file" text,
    "reference_file" text,
    PRIMARY KEY ("task_id")
);

-- Column descriptions:
-- uuid: Auto-generated unique identifier for the test case
-- verifiers_dict: Configuration for verification behavior
--   - "check_content": Whether to verify cell content accuracy (default: true)
--   - "check_formatting": Whether to verify cell formatting (default: true)
-- initial_file: Path to the input spreadsheet template file
-- reference_file: Path to the golden/expected output file for verification

-- Metadata field structure:
-- The metadata JSONB column stores additional task information including:
--   - "username": Creator of the task (extracted from JWT authorization header)
-- Example: {"username": "alice123"}

-- Indices
CREATE INDEX idx_benchmark_test_cases_task_id ON public.benchmark_test_cases USING btree (task_id);
CREATE INDEX idx_benchmark_test_cases_tags ON public.benchmark_test_cases USING gin (tags);
CREATE INDEX idx_benchmark_test_cases_extracted_ranges ON public.benchmark_test_cases USING gin (extracted_ranges);
CREATE INDEX idx_benchmark_test_cases_metadata_username ON public.benchmark_test_cases ((metadata->>'username'));
```

benchmark_verification_scores (deprecated)
```SQL
-- Sequence and defined type
CREATE SEQUENCE IF NOT EXISTS benchmark_verification_scores_id_seq;

-- Table Definition
CREATE TABLE "public"."benchmark_verification_scores" (
    "id" int4 NOT NULL DEFAULT nextval('benchmark_verification_scores_id_seq'::regclass),
    "score" float8 NOT NULL,
    "target_url" text,
    "model" varchar(100),
    "run_id" varchar(255),
    "verification_run_number" int4 NOT NULL,
    "trial_number" int4 NOT NULL,
    "original_task_id" varchar(255),
    "timestamp" timestamptz NOT NULL,
    "tags" jsonb,
    "execution_time_ms" int4,
    "golden_reason" text,
    "created_at" timestamptz DEFAULT CURRENT_TIMESTAMP,
    "existing_run_id" varchar(255),
    "completeness" float8,
    "accuracy" float8,
    "placement" float8,
    PRIMARY KEY ("id")
);


-- Indices
CREATE INDEX idx_original_task_id ON public.benchmark_verification_scores USING btree (original_task_id);
CREATE INDEX idx_verification_run_number ON public.benchmark_verification_scores USING btree (verification_run_number);
CREATE INDEX idx_trial_number ON public.benchmark_verification_scores USING btree (trial_number);
CREATE INDEX idx_timestamp ON public.benchmark_verification_scores USING btree ("timestamp");
CREATE INDEX idx_model ON public.benchmark_verification_scores USING btree (model);
CREATE INDEX idx_run_id ON public.benchmark_verification_scores USING btree (run_id);
CREATE INDEX idx_score ON public.benchmark_verification_scores USING btree (score);
CREATE INDEX idx_tags ON public.benchmark_verification_scores USING gin (tags);
CREATE INDEX idx_existing_run_id ON public.benchmark_verification_scores USING btree (existing_run_id);
```