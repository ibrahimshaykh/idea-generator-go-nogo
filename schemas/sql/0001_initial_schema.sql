-- 0001_initial_schema.sql : EVERY table of Guide Figure 1. FROZEN. OWNER: JOINT.
-- Executed by migrations/versions/0001_initial_schema.py. Streams add columns/tables only through their own
-- Alembic branch (app | kb), never by editing this file.

CREATE TABLE users (
    id          TEXT PRIMARY KEY,
    email       TEXT NOT NULL UNIQUE,
    hash        TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE profiles (
    user_id          TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    skills           TEXT[] NOT NULL DEFAULT '{}',
    hours            NUMERIC(6,2) NOT NULL CHECK (hours > 0),          -- hours_per_week
    weeks_available  NUMERIC(6,2) NOT NULL DEFAULT 12 CHECK (weeks_available > 0),
    team             INTEGER NOT NULL CHECK (team >= 1),               -- team_size
    compute          TEXT NOT NULL CHECK (compute IN ('laptop','free_gpu','paid')),
    goal             TEXT NOT NULL CHECK (goal IN ('startup','portfolio','course_project')),
    interests        TEXT[] NOT NULL DEFAULT '{}',
    profile_version  INTEGER NOT NULL DEFAULT 1,                       -- part of every cache key
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE ideas (
    id        TEXT PRIMARY KEY,
    user_id   TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title     TEXT NOT NULL,
    source    TEXT NOT NULL CHECK (source IN ('own','generated'))
);

CREATE TABLE idea_versions (
    idea_id     TEXT NOT NULL REFERENCES ideas(id) ON DELETE CASCADE,
    version     INTEGER NOT NULL CHECK (version >= 1),
    text        TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    id          BIGSERIAL UNIQUE,                                      -- version_id referenced by verdicts
    PRIMARY KEY (idea_id, version)
);

CREATE TABLE verdicts (
    id          BIGSERIAL PRIMARY KEY,
    version_id  BIGINT NOT NULL REFERENCES idea_versions(id) ON DELETE CASCADE,
    verdict     TEXT NOT NULL CHECK (verdict IN ('GO','PIVOT','NO-GO','INSUFFICIENT_EVIDENCE')), -- never BORDERLINE
    stability   TEXT NOT NULL CHECK (stability IN ('STABLE','BORDERLINE')),
    score       NUMERIC(6,2),
    confidence  NUMERIC(5,4),
    run_id      TEXT NOT NULL,
    versions    JSONB NOT NULL,                                        -- {engine, rubrics, profile_weights}
    card        JSONB NOT NULL,                                        -- full Verdict JSON
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE dimension_scores (
    verdict_id  BIGINT NOT NULL REFERENCES verdicts(id) ON DELETE CASCADE,
    dimension   TEXT NOT NULL CHECK (dimension IN ('demand_pain','competition','differentiation','feasibility','risk','learning')),
    score       NUMERIC(3,2) CHECK (score BETWEEN 0 AND 5),            -- NULL = abstained
    conf        NUMERIC(4,3) NOT NULL CHECK (conf BETWEEN 0 AND 1),
    evidence    TEXT[] NOT NULL DEFAULT '{}',
    rubric_version TEXT NOT NULL,
    model       TEXT NOT NULL,
    PRIMARY KEY (verdict_id, dimension)
);

CREATE TABLE approvals (
    run_id    TEXT NOT NULL,
    action    TEXT NOT NULL,
    decision  TEXT NOT NULL CHECK (decision IN ('pending','approved','declined')),
    cost_usd  NUMERIC(10,4),
    decided_at TIMESTAMPTZ,
    PRIMARY KEY (run_id, action)
);

CREATE TABLE traces_index (
    run_id   TEXT PRIMARY KEY,
    cost     NUMERIC(10,4) NOT NULL DEFAULT 0,
    latency  INTEGER NOT NULL DEFAULT 0,
    status   TEXT NOT NULL CHECK (status IN ('running','done','failed','stopped_budget','awaiting_approval')),
    kind     TEXT NOT NULL DEFAULT 'validate' CHECK (kind IN ('discover','validate','eval')),
    started_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE conversations (
    idea_id  TEXT PRIMARY KEY REFERENCES ideas(id) ON DELETE CASCADE,
    turns    JSONB NOT NULL DEFAULT '[]'
);

-- ---------------- knowledge base (M6, M7) ----------------
CREATE TABLE niches (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE,
    size         INTEGER NOT NULL DEFAULT 0,
    trend_slope  DOUBLE PRECISION NOT NULL DEFAULT 0,
    status       TEXT NOT NULL DEFAULT 'flat' CHECK (status IN ('rising','flat','saturated'))
);

CREATE TABLE cards (
    id         TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    one_liner  TEXT NOT NULL,
    problem    TEXT NOT NULL DEFAULT '',
    customer   TEXT NOT NULL DEFAULT '',
    niche      TEXT REFERENCES niches(id),
    stage      TEXT NOT NULL DEFAULT 'unknown',
    funding_usd BIGINT,
    text       TEXT NOT NULL,
    published_at DATE,
    dedupe_key TEXT NOT NULL UNIQUE                                     -- sha256(canonical url) : repeatable ingestion
);

CREATE TABLE card_sources (
    card_id     TEXT NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
    platform    TEXT NOT NULL,
    url         TEXT NOT NULL,
    fetched_at  TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (card_id, url)
);

CREATE TABLE niche_stats (
    niche_id   TEXT NOT NULL REFERENCES niches(id) ON DELETE CASCADE,
    month      DATE NOT NULL,                                           -- first day of month
    launches   INTEGER NOT NULL DEFAULT 0,
    mentions   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (niche_id, month)
);

CREATE TABLE ingestion_runs (
    run_id   TEXT PRIMARY KEY,
    source   TEXT NOT NULL,
    added    INTEGER NOT NULL DEFAULT 0,
    dropped  INTEGER NOT NULL DEFAULT 0,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ
);

-- vector store: chunk metadata mirror (embeddings live in Qdrant collection `chunks`)
CREATE TABLE chunks (
    chunk_id   TEXT PRIMARY KEY CHECK (chunk_id ~ '^card_[0-9a-f]+#c[0-9]+$'),
    card_id    TEXT NOT NULL REFERENCES cards(id) ON DELETE CASCADE,    -- no chunk without a card id
    ord        INTEGER NOT NULL,
    text       TEXT NOT NULL,
    date       DATE,
    tsv        TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
    CHECK (split_part(chunk_id, '#', 1) = card_id)
);
CREATE INDEX chunks_tsv_idx ON chunks USING GIN (tsv);
CREATE INDEX chunks_card_idx ON chunks (card_id);
CREATE INDEX cards_niche_idx ON cards (niche);
CREATE INDEX idea_versions_idea_idx ON idea_versions (idea_id);
CREATE INDEX verdicts_run_idx ON verdicts (run_id);
