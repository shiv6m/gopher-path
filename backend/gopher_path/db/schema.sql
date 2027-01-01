-- Gopher Path schema (PostgreSQL 16 + pgvector)
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS colleges (
    code        TEXT PRIMARY KEY,          -- e.g. TCSE, TCLA, TCSM (Carlson)
    name        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS courses (
    code              TEXT PRIMARY KEY,    -- "CSCI 4041"
    subject           TEXT NOT NULL,       -- "CSCI"
    number            TEXT NOT NULL,       -- "4041", "3211W"
    title             TEXT NOT NULL,
    description       TEXT,
    credits_min       NUMERIC,
    credits_max       NUMERIC,
    college_code      TEXT REFERENCES colleges(code),
    department        TEXT,
    lib_ed            TEXT[] NOT NULL DEFAULT '{}',
    writing_intensive BOOLEAN NOT NULL DEFAULT FALSE,
    typically_offered TEXT,
    grading_basis     TEXT,
    repeatable        TEXT,
    exclusions        TEXT,                -- "credit will not be granted if..."
    prereq_text       TEXT,                -- raw prose, always shown to users
    catalog_url       TEXT,
    source_id         TEXT,                -- catalog page id
    embedding         vector(1536),        -- filled by embed step (week 3)
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS courses_subject_idx ON courses (subject);
CREATE INDEX IF NOT EXISTS courses_college_idx ON courses (college_code);
CREATE INDEX IF NOT EXISTS courses_fts_idx ON courses
    USING GIN (to_tsvector('english', coalesce(title, '') || ' ' || coalesce(description, '')));

-- Prerequisites as AND-of-OR groups:
--   (CSCI 2011 OR MATH 2283) AND CSCI 2041
--   -> rows (4041, group 0, 2011), (4041, group 0, 2283), (4041, group 1, 2041)
CREATE TABLE IF NOT EXISTS prereqs (
    course_code   TEXT NOT NULL REFERENCES courses(code) ON DELETE CASCADE,
    group_no      INT  NOT NULL,
    requires_code TEXT NOT NULL,           -- may point at a course not in the catalog
    PRIMARY KEY (course_code, group_no, requires_code)
);
CREATE INDEX IF NOT EXISTS prereqs_requires_idx ON prereqs (requires_code);

-- Majors/minors and their requirements (week 2).
CREATE TABLE IF NOT EXISTS programs (
    id            TEXT PRIMARY KEY,        -- catalog program id
    name          TEXT NOT NULL,           -- "Computer Science B.S."
    college_code  TEXT REFERENCES colleges(code),
    kind          TEXT,                    -- major, minor, certificate
    requirements  JSONB,                   -- parsed requirement tree
    catalog_url   TEXT,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Course lists a student chose to save from an APAS upload. Only the parsed
-- course lines are kept, never the PDF; the random id is the only key.
CREATE TABLE IF NOT EXISTS saved_courses (
    id          TEXT PRIMARY KEY,
    courses     JSONB NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Semester plans shared by link. The random id in the link is the only key.
CREATE TABLE IF NOT EXISTS saved_plans (
    id          TEXT PRIMARY KEY,
    semesters   JSONB NOT NULL,
    completed   JSONB NOT NULL DEFAULT '[]',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
