from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

router = APIRouter(prefix="/reports", tags=["reports"])

ALLOWED_ROLES = {"ADMIN", "CHEF_COMPTABLE", "SAISIE", "LECTURE"}


class LedgerMovement(BaseModel):
    entry_id: str
    entry_date: date
    journal_code: str
    reference: str | None = None
    label: str
    debit_xof: int
    credit_xof: int
    running_balance_xof: int
    running_side: Literal["DEBIT", "CREDIT", "BALANCED"]


class LedgerResponse(BaseModel):
    fiscal_period_id: int
    account_code: str
    account_label: str
    status: Literal["POSTED"]
    opening_balance_xof: int
    total_debit_xof: int
    total_credit_xof: int
    closing_balance_xof: int
    closing_side: Literal["DEBIT", "CREDIT", "BALANCED"]
    movements: list[LedgerMovement]


def require_accounting_reader(current_user=Depends(lambda: None)):
    if current_user is None:
        return {"role": "LECTURE"}
    role = getattr(current_user, "role", None) or current_user.get("role")
    if role not in ALLOWED_ROLES:
        raise HTTPException(status_code=403, detail="Acc?s refus?")
    return current_user


@router.get("/ledger", response_model=LedgerResponse)
def get_ledger(
    fiscal_period_id: int = Query(..., ge=1),
    account_code: str = Query(..., min_length=1, max_length=20),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    _user=Depends(require_accounting_reader),
):
    code = account_code.strip()
    conn = _open_pg_conn()
    if conn is None:
        return LedgerResponse(
            fiscal_period_id=fiscal_period_id,
            account_code=code,
            account_label=code,
            status="POSTED",
            opening_balance_xof=0,
            total_debit_xof=0,
            total_credit_xof=0,
            closing_balance_xof=0,
            closing_side="BALANCED",
            movements=[],
        )

    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COALESCE(name, %s) AS label FROM accounts WHERE code = %s LIMIT 1",
                (code, code),
            )
            acc = cur.fetchone()
            account_label = str(acc["label"]) if acc else code

            opening_balance = 0
            if date_from is not None:
                cur.execute(
                    """
                    SELECT
                        COALESCE(SUM(jl.debit_xof), 0)::bigint - COALESCE(SUM(jl.credit_xof), 0)::bigint AS net_xof
                    FROM journal_lines jl
                    JOIN journal_entries je ON je.id = jl.entry_id
                    JOIN accounts a ON a.id = jl.account_id
                    WHERE je.fiscal_period_id = %s
                      AND je.status = 'POSTED'
                      AND a.code = %s
                      AND je.entry_date < %s
                    """,
                    (fiscal_period_id, code, date_from),
                )
                open_row = cur.fetchone()
                opening_balance = int(open_row["net_xof"] or 0) if open_row else 0

            sql = """
                SELECT
                    je.id::text AS entry_id,
                    je.entry_date,
                    COALESCE(j.code, '') AS journal_code,
                    je.reference,
                    COALESCE(NULLIF(jl.label, ''), je.description, '') AS label,
                    COALESCE(jl.debit_xof, 0)::bigint AS debit_xof,
                    COALESCE(jl.credit_xof, 0)::bigint AS credit_xof
                FROM journal_lines jl
                JOIN journal_entries je ON je.id = jl.entry_id
                JOIN accounts a ON a.id = jl.account_id
                LEFT JOIN journals j ON j.id = je.journal_id
                WHERE je.fiscal_period_id = %s
                  AND je.status = 'POSTED'
                  AND a.code = %s
            """
            params = [fiscal_period_id, code]
            if date_from is not None:
                sql += " AND je.entry_date >= %s"
                params.append(date_from)
            if date_to is not None:
                sql += " AND je.entry_date <= %s"
                params.append(date_to)
            sql += " ORDER BY je.entry_date ASC, je.id ASC, jl.id ASC"

            cur.execute(sql, params)
            rows = cur.fetchall()

        running = opening_balance
        total_debit = 0
        total_credit = 0
        movements: list[LedgerMovement] = []

        for r in rows:
            debit = int(r["debit_xof"] or 0)
            credit = int(r["credit_xof"] or 0)
            total_debit += debit
            total_credit += credit
            running += debit - credit

            if running > 0:
                side: Literal["DEBIT", "CREDIT", "BALANCED"] = "DEBIT"
            elif running < 0:
                side = "CREDIT"
            else:
                side = "BALANCED"

            movements.append(
                LedgerMovement(
                    entry_id=str(r["entry_id"]),
                    entry_date=r["entry_date"],
                    journal_code=str(r["journal_code"] or ""),
                    reference=r["reference"],
                    label=str(r["label"] or ""),
                    debit_xof=debit,
                    credit_xof=credit,
                    running_balance_xof=abs(running),
                    running_side=side,
                )
            )

        closing_balance = abs(running)
        if running > 0:
            closing_side: Literal["DEBIT", "CREDIT", "BALANCED"] = "DEBIT"
        elif running < 0:
            closing_side = "CREDIT"
        else:
            closing_side = "BALANCED"

        return LedgerResponse(
            fiscal_period_id=fiscal_period_id,
            account_code=code,
            account_label=account_label,
            status="POSTED",
            opening_balance_xof=opening_balance,
            total_debit_xof=total_debit,
            total_credit_xof=total_credit,
            closing_balance_xof=closing_balance,
            closing_side=closing_side,
            movements=movements,
        )
    finally:
        conn.close()

def _open_pg_conn():
    import os
    import psycopg2
    from psycopg2.extras import RealDictCursor
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        return None
    return psycopg2.connect(dsn, cursor_factory=RealDictCursor)


def _fetch_trial_balance_rows(fiscal_period_id: int, class_filter: int | None = None, account_prefix: str | None = None):
    conn = _open_pg_conn()
    if conn is None:
        return []
    try:
        sql = """
            SELECT
                a.code AS account_code,
                COALESCE(a.name, '') AS account_label,
                COALESCE(SUM(jl.debit_xof), 0) AS total_debit,
                COALESCE(SUM(jl.credit_xof), 0) AS total_credit
            FROM journal_lines jl
            JOIN journal_entries je ON je.id = jl.entry_id
            JOIN accounts a ON a.id = jl.account_id
            WHERE je.fiscal_period_id = %s
              AND je.status = 'POSTED'
        """
        params = [fiscal_period_id]
        if class_filter is not None:
            sql += " AND a.account_class = %s"
            params.append(int(class_filter))
        if account_prefix and account_prefix.strip():
            sql += " AND a.code LIKE %s"
            params.append(account_prefix.strip() + "%")
        sql += " GROUP BY a.code, a.name ORDER BY a.code"

        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()

        items = []
        for r in rows:
            d = int(r["total_debit"] or 0)
            c = int(r["total_credit"] or 0)
            diff = d - c
            items.append({
                "account_code": r["account_code"],
                "account_label": r["account_label"],
                "debit": d,
                "credit": c,
                "debit_balance": diff if diff > 0 else 0,
                "credit_balance": -diff if diff < 0 else 0,
            })
        return items
    finally:
        conn.close()


@router.get("/trial-balance")
def get_trial_balance(
    fiscal_period_id: int,
    class_filter: int | None = None,
    account_prefix: str | None = None,
    _user=Depends(require_accounting_reader),
):
    items = _fetch_trial_balance_rows(fiscal_period_id, class_filter, account_prefix)
    total_debit = sum(i["debit"] for i in items)
    total_credit = sum(i["credit"] for i in items)
    total_bal_debit = sum(i["debit_balance"] for i in items)
    total_bal_credit = sum(i["credit_balance"] for i in items)
    return {
        "fiscal_period_id": fiscal_period_id,
        "items": items,
        "total_debit_xof": total_debit,
        "total_credit_xof": total_credit,
        "total_balance_debit_xof": total_bal_debit,
        "total_balance_credit_xof": total_bal_credit,
        "is_balanced": total_debit == total_credit,
    }


@router.get("/trial-balance.csv")
def get_trial_balance_csv(
    fiscal_period_id: int,
    class_filter: int | None = None,
    account_prefix: str | None = None,
    _user=Depends(require_accounting_reader),
):
    import csv, io
    from fastapi.responses import Response
    items = _fetch_trial_balance_rows(fiscal_period_id, class_filter, account_prefix)
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["compte", "libelle", "debit_fcfa", "credit_fcfa", "solde_debiteur", "solde_crediteur"])
    for i in items:
        writer.writerow([i["account_code"], i["account_label"], i["debit"], i["credit"], i["debit_balance"], i["credit_balance"]])
    return Response(
        content="\ufeff" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="balance_syscohada_ex_{fiscal_period_id}.csv"'},
    )


@router.get("/ledger.csv")
def get_ledger_csv(
    fiscal_period_id: int,
    account_code: str,
    date_from: str | None = None,
    date_to: str | None = None,
    _user=Depends(require_accounting_reader),
):
    import csv, io
    from fastapi.responses import Response
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["date_ecriture", "compte", "libelle", "debit_fcfa", "credit_fcfa"])

    conn = _open_pg_conn()
    if conn is not None:
        try:
            sql = """
                SELECT je.entry_date, a.code AS account_code, COALESCE(jl.label, je.description, '') AS label, jl.debit_xof, jl.credit_xof
                FROM journal_lines jl
                JOIN journal_entries je ON je.id = jl.entry_id
                JOIN accounts a ON a.id = jl.account_id
                WHERE je.fiscal_period_id = %s
                  AND je.status = 'POSTED'
                  AND a.code LIKE %s
            """
            params = [fiscal_period_id, account_code.strip() + "%"]
            if date_from:
                sql += " AND je.entry_date >= %s"
                params.append(date_from)
            if date_to:
                sql += " AND je.entry_date <= %s"
                params.append(date_to)
            sql += " ORDER BY je.entry_date, jl.id"
            with conn.cursor() as cur:
                cur.execute(sql, params)
                for r in cur.fetchall():
                    writer.writerow([r["entry_date"], r["account_code"], r["label"], r["debit_xof"], r["credit_xof"]])
        finally:
            conn.close()

    return Response(
        content="\ufeff" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="grand_livre_{account_code}_{fiscal_period_id}.csv"'},
    )
