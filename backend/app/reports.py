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
    db: Session = Depends(lambda: None),
    _user=Depends(require_accounting_reader),
):
    code = account_code.strip()

    label_row = db.execute(
        text(
            """
            SELECT COALESCE(label, :code) AS label
            FROM syscohada_accounts
            WHERE code = :code
            LIMIT 1
            """
        ),
        {"code": code},
    ).mappings().first()
    account_label = str(label_row["label"]) if label_row else code

    opening_balance = 0
    if date_from is not None:
        open_row = db.execute(
            text(
                """
                SELECT
                    COALESCE(SUM(l.debit_xof), 0)::bigint - COALESCE(SUM(l.credit_xof), 0)::bigint AS net_xof
                FROM journal_entry_lines l
                INNER JOIN journal_entries e ON e.id = l.entry_id
                WHERE e.fiscal_period_id = :fiscal_period_id
                  AND e.status = 'POSTED'
                  AND l.account_code = :account_code
                  AND e.entry_date < :date_from
                """
            ),
            {
                "fiscal_period_id": fiscal_period_id,
                "account_code": code,
                "date_from": date_from,
            },
        ).mappings().one()
        opening_balance = int(open_row["net_xof"])

    sql = """
        SELECT
            e.id::text AS entry_id,
            e.entry_date,
            e.journal_code,
            e.reference,
            COALESCE(NULLIF(l.label, ''), e.description, '') AS label,
            COALESCE(l.debit_xof, 0)::bigint AS debit_xof,
            COALESCE(l.credit_xof, 0)::bigint AS credit_xof
        FROM journal_entry_lines l
        INNER JOIN journal_entries e
            ON e.id = l.entry_id
        WHERE e.fiscal_period_id = :fiscal_period_id
          AND e.status = 'POSTED'
          AND l.account_code = :account_code
          AND (:date_from IS NULL OR e.entry_date >= :date_from)
          AND (:date_to IS NULL OR e.entry_date <= :date_to)
        ORDER BY e.entry_date ASC, e.id ASC
    """

    rows = db.execute(
        text(sql),
        {
            "fiscal_period_id": fiscal_period_id,
            "account_code": code,
            "date_from": date_from,
            "date_to": date_to,
        },
    ).mappings().all()

    running = opening_balance
    total_debit = 0
    total_credit = 0
    movements: list[LedgerMovement] = []

    for r in rows:
        debit = int(r["debit_xof"])
        credit = int(r["credit_xof"])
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
                journal_code=str(r["journal_code"]),
                reference=r["reference"],
                label=str(r["label"]),
                debit_xof=debit,
                credit_xof=credit,
                running_balance_xof=running,
                running_side=side,
            )
        )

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
        closing_balance_xof=running,
        closing_side=closing_side,
        movements=movements,
    )




def _resolve_db_dep():
    if 'lambda: None':
        try:
            dep = eval('lambda: None', globals())
            if callable(dep):
                return dep
        except Exception:
            pass
    for mod_name in ("app.database", "app.db", "app.dependencies", "app.deps", "app.main"):
        try:
            mod = __import__(mod_name, fromlist=["get_db"])
            dep = getattr(mod, "get_db", None)
            if callable(dep):
                return dep
        except Exception:
            continue
    def _fallback():
        yield None
    return _fallback

_DB_DEP = _resolve_db_dep()


def _query_trial_balance(db, fiscal_period_id: int, class_filter: int | None = None, account_prefix: str | None = None):
    from sqlalchemy import text
    if db is None:
        return []
    sql = """
        SELECT
            a.code AS account_code,
            COALESCE(a.name, '') AS account_label,
            COALESCE(SUM(jl.debit_xof), 0) AS total_debit,
            COALESCE(SUM(jl.credit_xof), 0) AS total_credit
        FROM journal_lines jl
        JOIN journal_entries je ON je.id = jl.entry_id
        JOIN accounts a ON a.id = jl.account_id
        WHERE je.fiscal_period_id = :period_id
          AND je.status = 'POSTED'
    """
    params = {"period_id": fiscal_period_id}
    if class_filter is not None:
        sql += " AND a.account_class = :cls"
        params["cls"] = int(class_filter)
    if account_prefix and account_prefix.strip():
        sql += " AND a.code LIKE :prefix"
        params["prefix"] = account_prefix.strip() + "%"
    sql += " GROUP BY a.code, a.name ORDER BY a.code"
    rows = db.execute(text(sql), params).mappings().all()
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


@router.get("/trial-balance")
def get_trial_balance(
    fiscal_period_id: int,
    class_filter: int | None = None,
    account_prefix: str | None = None,
    db: Session = Depends(_DB_DEP),
    _user=Depends(require_accounting_reader),
):
    items = _query_trial_balance(db, fiscal_period_id, class_filter, account_prefix)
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
    db: Session = Depends(_DB_DEP),
    _user=Depends(require_accounting_reader),
):
    import csv, io
    from fastapi.responses import Response
    items = _query_trial_balance(db, fiscal_period_id, class_filter, account_prefix)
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
    db: Session = Depends(_DB_DEP),
    _user=Depends(require_accounting_reader),
):
    import csv, io
    from sqlalchemy import text
    from fastapi.responses import Response
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["date_ecriture", "compte", "libelle", "debit_fcfa", "credit_fcfa"])
    if db is not None:
        sql = """
            SELECT je.entry_date, a.code AS account_code, COALESCE(jl.label, je.description, '') AS label, jl.debit_xof, jl.credit_xof
            FROM journal_lines jl
            JOIN journal_entries je ON je.id = jl.entry_id
            JOIN accounts a ON a.id = jl.account_id
            WHERE je.fiscal_period_id = :period_id
              AND je.status = 'POSTED'
              AND a.code LIKE :code
        """
        params = {"period_id": fiscal_period_id, "code": account_code.strip() + "%"}
        if date_from:
            sql += " AND je.entry_date >= :date_from"
            params["date_from"] = date_from
        if date_to:
            sql += " AND je.entry_date <= :date_to"
            params["date_to"] = date_to
        sql += " ORDER BY je.entry_date, jl.id"
        for r in db.execute(text(sql), params).mappings().all():
            writer.writerow([r["entry_date"], r["account_code"], r["label"], r["debit_xof"], r["credit_xof"]])
    return Response(
        content="\ufeff" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="grand_livre_{account_code}_{fiscal_period_id}.csv"'},
    )
