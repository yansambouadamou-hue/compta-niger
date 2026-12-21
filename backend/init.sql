-- 1. Rôles et Utilisateurs
CREATE TYPE user_role AS ENUM ('ADMIN', 'CHEF_COMPTABLE', 'SAISIE', 'LECTURE');
CREATE TYPE entry_status AS ENUM ('DRAFT', 'POSTED', 'REVERSED');
CREATE TYPE account_type AS ENUM ('ACTIF', 'PASSIF', 'CHARGE', 'PRODUIT', 'TRESORERIE');

CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name       VARCHAR(150) NOT NULL,
    email           VARCHAR(150) UNIQUE NOT NULL,
    password_hash   TEXT NOT NULL,
    role            user_role NOT NULL DEFAULT 'SAISIE',
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_by      UUID REFERENCES users(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Exercices fiscaux
CREATE TABLE fiscal_periods (
    id              SERIAL PRIMARY KEY,
    label           VARCHAR(50) NOT NULL UNIQUE,
    start_date      DATE NOT NULL,
    end_date        DATE NOT NULL,
    is_closed       BOOLEAN NOT NULL DEFAULT FALSE,
    closed_by       UUID REFERENCES users(id),
    closed_at       TIMESTAMPTZ
);

-- 3. Plan comptable (SYSCOHADA)
CREATE TABLE accounts (
    id              SERIAL PRIMARY KEY,
    code            VARCHAR(20) NOT NULL UNIQUE,
    name            VARCHAR(200) NOT NULL,
    account_class   SMALLINT NOT NULL CHECK (account_class BETWEEN 1 AND 8),
    type            account_type NOT NULL,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE
);

-- 4. Journaux
CREATE TABLE journals (
    id              SERIAL PRIMARY KEY,
    code            VARCHAR(10) NOT NULL UNIQUE,
    name            VARCHAR(100) NOT NULL
);

-- 5. En-têtes d'écritures comptables
CREATE TABLE journal_entries (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    fiscal_period_id INT NOT NULL REFERENCES fiscal_periods(id),
    journal_id      INT NOT NULL REFERENCES journals(id),
    entry_number    VARCHAR(50) UNIQUE,
    entry_date      DATE NOT NULL,
    reference       VARCHAR(100),
    description     TEXT NOT NULL,
    status          entry_status NOT NULL DEFAULT 'DRAFT',
    created_by      UUID NOT NULL REFERENCES users(id),
    posted_by       UUID REFERENCES users(id),
    posted_at       TIMESTAMPTZ,
    reversal_of     UUID REFERENCES journal_entries(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Lignes d'écritures (débit / crédit en XOF entier)
CREATE TABLE journal_lines (
    id              BIGSERIAL PRIMARY KEY,
    entry_id        UUID NOT NULL REFERENCES journal_entries(id) ON DELETE RESTRICT,
    account_id      INT NOT NULL REFERENCES accounts(id),
    label           VARCHAR(255),
    debit_xof       BIGINT NOT NULL DEFAULT 0 CHECK (debit_xof >= 0),
    credit_xof      BIGINT NOT NULL DEFAULT 0 CHECK (credit_xof >= 0),
    CHECK ((debit_xof > 0 AND credit_xof = 0) OR (credit_xof > 0 AND debit_xof = 0))
);

-- 7. Journal d'audit inviolable
CREATE TABLE audit_logs (
    id              BIGSERIAL PRIMARY KEY,
    user_id         UUID REFERENCES users(id),
    action          VARCHAR(100) NOT NULL,
    entity_type     VARCHAR(50) NOT NULL,
    entity_id       TEXT,
    details         JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Seed: Exercice 2026
INSERT INTO fiscal_periods (label, start_date, end_date)
VALUES ('2026', '2026-01-01', '2026-12-31')
ON CONFLICT (label) DO NOTHING;

-- Seed: Journaux standards
INSERT INTO journals (code, name) VALUES
  ('ACH', 'Achats'),
  ('VTE', 'Ventes'),
  ('BNQ', 'Banque'),
  ('CAI', 'Caisse'),
  ('OD',  'Opérations Diverses')
ON CONFLICT (code) DO NOTHING;

-- Seed: Extrait du plan comptable SYSCOHADA
INSERT INTO accounts (code, name, account_class, type) VALUES
  ('101', 'Capital social', 1, 'PASSIF'),
  ('121', 'Report à nouveau créditeur', 1, 'PASSIF'),
  ('401', 'Fournisseurs', 4, 'PASSIF'),
  ('411', 'Clients', 4, 'ACTIF'),
  ('422', 'Personnel, rémunérations dues', 4, 'PASSIF'),
  ('443', 'État, TVA facturée', 4, 'PASSIF'),
  ('445', 'État, TVA récupérable', 4, 'ACTIF'),
  ('521', 'Banques locales', 5, 'TRESORERIE'),
  ('571', 'Caisse', 5, 'TRESORERIE'),
  ('601', 'Achats de marchandises', 6, 'CHARGE'),
  ('605', 'Autres achats (eau, électricité, fournitures)', 6, 'CHARGE'),
  ('622', 'Locations et charges locatives', 6, 'CHARGE'),
  ('661', 'Rémunérations directes versées au personnel', 6, 'CHARGE'),
  ('701', 'Ventes de marchandises', 7, 'PRODUIT'),
  ('706', 'Services vendus', 7, 'PRODUIT')
ON CONFLICT (code) DO NOTHING;
