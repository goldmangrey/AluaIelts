"""Add inactive one-time AI tickets and personal generation admissions."""

from alembic import op

revision = "20261120_0014"
down_revision = "20261117_0013"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "CREATE TABLE personal_ai_review_jobs (\n\tid UUID NOT NULL, \n\towner"
        " VARCHAR(100) NOT NULL, \n\tmodule VARCHAR(16) NOT NULL, \n\tattempt_"
        "id VARCHAR(36) NOT NULL, \n\tquestion_id VARCHAR(100) NOT NULL, \n\ti"
        "nput_hash VARCHAR(64) NOT NULL, \n\tstatus VARCHAR(24) NOT NULL, \n\t"
        "fence BIGINT NOT NULL, \n\tlease_token UUID, \n\tlease_expires_at TIM"
        "ESTAMP WITH TIME ZONE, \n\toverall_deadline_at TIMESTAMP WITH TIME "
        "ZONE, \n\tattempt_count BIGINT NOT NULL, \n\tnext_retry_at TIMESTAMP "
        "WITH TIME ZONE, \n\tlast_error_code VARCHAR(64), \n\tcreated_at TIMES"
        "TAMP WITH TIME ZONE NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZO"
        "NE NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_personal_ai_inpu"
        "t UNIQUE (owner, module, attempt_id, question_id, input_hash), \n\t"
        "CONSTRAINT ck_personal_ai_module CHECK (module IN ('reading','lis"
        "tening')), \n\tCONSTRAINT ck_personal_ai_hash CHECK (input_hash ~ '"
        "^[0-9a-f]{64}$'), \n\tCONSTRAINT ck_personal_ai_status CHECK (statu"
        "s IN ('running','completed','retryable_failed','revoked')), \n\tCON"
        "STRAINT ck_personal_ai_fence CHECK (fence >= 1 AND attempt_count "
        ">= 1), \n\tCONSTRAINT ck_personal_ai_times CHECK (updated_at >= cre"
        "ated_at), \n\tCONSTRAINT ck_personal_ai_lease CHECK ((status='runni"
        "ng' AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL "
        "AND overall_deadline_at IS NOT NULL AND lease_expires_at > update"
        "d_at AND lease_expires_at <= overall_deadline_at AND next_retry_a"
        "t IS NULL AND last_error_code IS NULL) OR (status<>'running' AND "
        "lease_token IS NULL AND lease_expires_at IS NULL AND overall_dead"
        "line_at IS NULL)), \n\tCONSTRAINT ck_personal_ai_retry CHECK ((stat"
        "us='retryable_failed' AND next_retry_at IS NOT NULL AND next_retr"
        "y_at >= updated_at AND last_error_code IS NOT NULL) OR (status<>'"
        "retryable_failed' AND next_retry_at IS NULL)), \n\tCONSTRAINT ck_pe"
        "rsonal_ai_error CHECK (last_error_code IS NULL OR last_error_code"
        " ~ '^[a-z][a-z0-9_]{0,63}$')\n)"
    )
    op.execute(
        "CREATE INDEX ix_personal_ai_expiry ON personal_ai_review_jobs (le"
        "ase_expires_at) WHERE status='running'"
    )
    op.execute(
        "CREATE TABLE ai_inference_tickets (\n\tid UUID NOT NULL, \n\tstate VA"
        "RCHAR(16) NOT NULL, \n\tmodule VARCHAR(16) NOT NULL, \n\tscope VARCHA"
        "R(16) NOT NULL, \n\towner VARCHAR(100) NOT NULL, \n\tattempt_id VARCH"
        "AR(36) NOT NULL, \n\tquestion_id VARCHAR(100) NOT NULL, \n\tinput_has"
        "h VARCHAR(64) NOT NULL, \n\tcontext_fingerprint VARCHAR(64) NOT NUL"
        "L, \n\tcontext_digest VARCHAR(64) NOT NULL, \n\tsource_digest VARCHAR"
        "(64), \n\trequest_body_sha256 VARCHAR(64) NOT NULL, \n\tkid VARCHAR(3"
        "2) NOT NULL, \n\taudience VARCHAR(64) NOT NULL, \n\tclaim_identity VA"
        "RCHAR(64) NOT NULL, \n\tclaim_fence BIGINT NOT NULL, \n\tclaim_token_"
        "digest VARCHAR(64) NOT NULL, \n\tissued_at TIMESTAMP WITH TIME ZONE"
        " NOT NULL, \n\texpires_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tgene"
        "ration_deadline_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tconsumed_"
        "at TIMESTAMP WITH TIME ZONE, \n\tredemption_id UUID, \n\trevoked_at T"
        "IMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_ai_t"
        "icket_generation UNIQUE (scope, claim_identity, claim_fence), \n\tC"
        "ONSTRAINT ck_ai_ticket_module CHECK (module IN ('reading','listen"
        "ing')), \n\tCONSTRAINT ck_ai_ticket_scope CHECK (scope IN ('shared'"
        ",'personal')), \n\tCONSTRAINT ck_ai_ticket_state CHECK (state IN ('"
        "issued','consumed','expired','revoked')), \n\tCONSTRAINT ck_ai_tick"
        "et_fence CHECK (claim_fence >= 1), \n\tCONSTRAINT ck_ai_ticket_expi"
        "ry CHECK (expires_at > issued_at AND expires_at <= issued_at + in"
        "terval '15 seconds' AND generation_deadline_at >= expires_at), \n\t"
        "CONSTRAINT ck_ai_ticket_hashes CHECK (input_hash ~ '^[0-9a-f]{64}"
        "$' AND context_fingerprint ~ '^[0-9a-f]{64}$' AND context_digest "
        "~ '^[0-9a-f]{64}$' AND request_body_sha256 ~ '^[0-9a-f]{64}$' AND"
        " claim_token_digest ~ '^[0-9a-f]{64}$'), \n\tCONSTRAINT ck_ai_ticke"
        "t_claim CHECK ((scope='shared' AND claim_identity ~ '^[0-9a-f]{64"
        "}$' AND source_digest IS NOT NULL AND source_digest ~ '^[0-9a-f]{"
        "64}$') OR (scope='personal' AND source_digest IS NULL AND claim_i"
        "dentity ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a"
        "-f]{12}$')), \n\tCONSTRAINT ck_ai_ticket_state_times CHECK ((state="
        "'consumed' AND consumed_at IS NOT NULL AND redemption_id IS NOT N"
        "ULL AND consumed_at >= issued_at AND consumed_at < expires_at AND"
        " revoked_at IS NULL) OR (state='revoked' AND revoked_at IS NOT NU"
        "LL AND revoked_at >= issued_at AND consumed_at IS NULL AND redemp"
        "tion_id IS NULL) OR (state IN ('issued','expired') AND consumed_a"
        "t IS NULL AND redemption_id IS NULL AND revoked_at IS NULL))\n)"
    )
    op.execute(
        "CREATE INDEX ix_ai_ticket_cleanup ON ai_inference_tickets (expire"
        "s_at) WHERE state<>'issued'"
    )
    op.execute(
        "CREATE INDEX ix_ai_ticket_expiry ON ai_inference_tickets (expires_at) WHERE state='issued'"
    )


def downgrade():
    op.drop_table("ai_inference_tickets")
    op.drop_table("personal_ai_review_jobs")
