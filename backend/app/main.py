import os
import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
from typing import List, Optional
from .security import hash_password, verify_password, create_token, require_roles

from app.reports import router as reports_router

app = FastAPI(title="Compta Niger API (SYSCOHADA)")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
origins = [
    "https://compta-niger-web.pages.dev",
    "https://5e16587c.compta-niger-web.pages.dev",
    "http://localhost:8081",
]
)

def get_conn():
    return psycopg2.connect(os.environ["DATABASE_URL"], cursor_factory=RealDictCursor)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class UserCreateIn(BaseModel):
    full_name: str
    email: EmailStr
    password: str
    role: str = "SAISIE"

class LineIn(BaseModel):
    account_code: str
    label: Optional[str] = None
    debit_xof: int = 0
    credit_xof: int = 0

class EntryCreateIn(BaseModel):
    fiscal_period_id: int
    journal_code: str
    entry_date: str
    reference: Optional[str] = None
    description: str
    lines: List[LineIn]

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/auth/login")
def login(data: LoginIn):
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT id, full_name, password_hash, role, is_active FROM users WHERE email = %s", (data.email,))
        u = cur.fetchone()
        if not u or not u["is_active"] or not verify_password(data.password, u["password_hash"]):
            raise HTTPException(status_code=401, detail="Identifiants invalides")
        token = create_token(str(u["id"]), u["role"])
        return {"access_token": token, "role": u["role"], "full_name": u["full_name"]}

@app.post("/users")
def create_user(data: UserCreateIn, admin=Depends(require_roles("ADMIN"))):
    if data.role not in ("ADMIN", "CHEF_COMPTABLE", "SAISIE", "LECTURE"):
        raise HTTPException(status_code=400, detail="Rôle invalide")
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO users (full_name, email, password_hash, role, created_by)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id, full_name, email, role, is_active
            """,
            (data.full_name, data.email, hash_password(data.password), data.role, admin["id"]),
        )
        new_user = cur.fetchone()
        cur.execute(
            "INSERT INTO audit_logs (user_id, action, entity_type, entity_id) VALUES (%s, %s, %s, %s)",
            (admin["id"], "USER_CREATED", "users", str(new_user["id"])),
        )
        conn.commit()
        return new_user

@app.get("/users")
def list_users(admin=Depends(require_roles("ADMIN"))):
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT id, full_name, email, role, is_active, created_at FROM users ORDER BY created_at DESC")
        return cur.fetchall()

@app.post("/entries")
def create_entry(data: EntryCreateIn, user=Depends(require_roles("ADMIN", "CHEF_COMPTABLE", "SAISIE"))):
    if len(data.lines) < 2:
        raise HTTPException(status_code=400, detail="Au moins 2 lignes requises")
    total_debit = sum(l.debit_xof for l in data.lines)
    total_credit = sum(l.credit_xof for l in data.lines)
    if total_debit <= 0 or total_debit != total_credit:
        raise HTTPException(status_code=400, detail="Écriture déséquilibrée (Débit != Crédit)")

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT is_closed FROM fiscal_periods WHERE id = %s", (data.fiscal_period_id,))
        fp = cur.fetchone()
        if not fp or fp["is_closed"]:
            raise HTTPException(status_code=400, detail="Exercice invalide ou clôturé")

        cur.execute("SELECT id FROM journals WHERE code = %s", (data.journal_code,))
        j = cur.fetchone()
        if not j:
            raise HTTPException(status_code=400, detail="Journal introuvable")

        cur.execute(
            """
            INSERT INTO journal_entries (fiscal_period_id, journal_id, entry_date, reference, description, status, created_by)
            VALUES (%s, %s, %s, %s, %s, 'DRAFT', %s)
            RETURNING id
            """,
            (data.fiscal_period_id, j["id"], data.entry_date, data.reference, data.description, user["id"]),
        )
        entry_id = cur.fetchone()["id"]

        for l in data.lines:
            cur.execute("SELECT id FROM accounts WHERE code = %s AND is_active = TRUE", (l.account_code,))
            acc = cur.fetchone()
            if not acc:
                raise HTTPException(status_code=400, detail=f"Compte SYSCOHADA inconnu: {l.account_code}")
            cur.execute(
                """
                INSERT INTO journal_lines (entry_id, account_id, label, debit_xof, credit_xof)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (entry_id, acc["id"], l.label, l.debit_xof, l.credit_xof),
            )

        conn.commit()
        return {"id": str(entry_id), "status": "DRAFT", "total_xof": total_debit}

@app.post("/entries/{entry_id}/post")
def post_entry(entry_id: str, user=Depends(require_roles("ADMIN", "CHEF_COMPTABLE"))):
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT status, journal_id, fiscal_period_id FROM journal_entries WHERE id = %s FOR UPDATE", (entry_id,))
        e = cur.fetchone()
        if not e or e["status"] != "DRAFT":
            raise HTTPException(status_code=400, detail="Écriture introuvable ou déjà validée")

        cur.execute("SELECT code FROM journals WHERE id = %s", (e["journal_id"],))
        j_code = cur.fetchone()["code"]
        cur.execute("SELECT COUNT(*) AS cnt FROM journal_entries WHERE journal_id = %s AND status = 'POSTED'", (e["journal_id"],))
        seq = cur.fetchone()["cnt"] + 1
        entry_number = f"{j_code}-2026-{seq:04d}"

        cur.execute(
            """
            UPDATE journal_entries
            SET status = 'POSTED', entry_number = %s, posted_by = %s, posted_at = NOW()
            WHERE id = %s
            """,
            (entry_number, user["id"], entry_id),
        )
        cur.execute(
            "INSERT INTO audit_logs (user_id, action, entity_type, entity_id) VALUES (%s, %s, %s, %s)",
            (user["id"], "ENTRY_POSTED", "journal_entries", entry_id),
        )
        conn.commit()
        return {"id": entry_id, "entry_number": entry_number, "status": "POSTED"}

app.include_router(reports_router)
