"""Readers for CSV/JSON data files and GST command files."""
import csv
from datetime import date, datetime
import json
from pathlib import Path
import shlex

from gst.domain.models import Gstr2bLine, Tax, ZERO
from gst.domain.money import D


def parse_period(text: str) -> tuple[int, int]:
    """Parse 'YYYY-MM' into (year, month)."""
    parts = text.strip().split("-")
    if len(parts) != 2:
        raise ValueError(f"invalid period '{text}', expected YYYY-MM")
    year, month = int(parts[0]), int(parts[1])
    if not 1 <= month <= 12:
        raise ValueError(f"invalid month in period '{text}'")
    return year, month


def parse_dt(text: str) -> datetime:
    """Parse ISO datetime or date (defaults time to 00:00:00)."""
    s = text.strip()
    if len(s) == 10:
        return datetime.fromisoformat(f"{s}T00:00:00")
    return datetime.fromisoformat(s)


def _opt_none(val: str | None) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    if s == "" or s.upper() in {"NONE", "NULL", "NA", "-"}:
        return None
    return s


def _to_bool(val) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in {"1", "true", "yes", "y"}


def load_items_csv(path: str | Path, masters) -> None:
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            masters.add_item(
                code=row["code"].strip(),
                hsn=row["hsn"].strip(),
                rate=row["rate"].strip(),
                cess_rate=row.get("cess_rate", "0").strip() or "0",
                is_service=_to_bool(row.get("is_service", "false")),
            )


def load_customers_csv(path: str | Path, masters) -> None:
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            masters.add_customer(
                code=row["code"].strip(),
                state=_opt_none(row.get("state")),
                gstin=_opt_none(row.get("gstin")),
            )


def load_suppliers_csv(path: str | Path, masters) -> None:
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            masters.add_supplier(
                code=row["code"].strip(),
                state=row["state"].strip(),
                gstin=_opt_none(row.get("gstin")),
                name=row.get("name", "").strip(),
            )


def load_purchases_csv(path: str | Path, purchase_register) -> None:
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            period_str = _opt_none(row.get("period"))
            period = parse_period(period_str) if period_str else None
            rcm_raw = _opt_none(row.get("rcm"))
            rate_raw = _opt_none(row.get("rate"))
            purchase_register.add_line(
                supplier_code=row["supplier_code"].strip(),
                number=row["invoice_no"].strip(),
                invoice_date=date.fromisoformat(row["invoice_date"].strip()),
                taxable=row["taxable"].strip(),
                igst=row.get("igst", "0").strip() or "0",
                cgst=row.get("cgst", "0").strip() or "0",
                sgst=row.get("sgst", "0").strip() or "0",
                cess=row.get("cess", "0").strip() or "0",
                category=row.get("category", "general").strip() or "general",
                is_service=_to_bool(row.get("is_service", "false")),
                common_input=_to_bool(row.get("common_input", "false")),
                paid_on=_opt_none(row.get("paid_on")),
                rcm=_to_bool(rcm_raw) if rcm_raw is not None else None,
                rate=rate_raw,
                cess_rate=row.get("cess_rate", "0").strip() or "0",
                period=period,
            )


def load_gstr2b_file(path: str | Path, period: tuple[int, int] | None = None) -> list[Gstr2bLine]:
    """Load a GSTR-2B file in CSV or JSON format."""
    p = Path(path)
    if p.suffix.lower() == ".json":
        return load_gstr2b_json(p, period=period)
    return load_gstr2b_csv(p, period=period)


def load_gstr2b_csv(path: str | Path, period: tuple[int, int] | None = None) -> list[Gstr2bLine]:
    lines: list[Gstr2bLine] = []
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            per = period or parse_period(row["period"])
            lines.append(
                Gstr2bLine(
                    supplier_gstin=row["supplier_gstin"].strip().upper(),
                    number=row["invoice_no"].strip(),
                    invoice_date=date.fromisoformat(row["invoice_date"].strip()),
                    taxable=D(row.get("taxable", "0").strip() or "0"),
                    tax=Tax(
                        igst=D(row.get("igst", "0").strip() or "0"),
                        cgst=D(row.get("cgst", "0").strip() or "0"),
                        sgst=D(row.get("sgst", "0").strip() or "0"),
                        cess=D(row.get("cess", "0").strip() or "0"),
                    ),
                    period=per,
                )
            )
    return lines


def load_gstr2b_json(path: str | Path, period: tuple[int, int] | None = None) -> list[Gstr2bLine]:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        if period is None and "rtnprd" in data:
            # Standard GSTR-2B MMYYYY or YYYY-MM
            rp = str(data["rtnprd"]).strip()
            period = parse_period(rp) if "-" in rp else (int(rp[2:]), int(rp[:2]))
        records = data.get("invoices", data.get("b2b", []))
    else:
        records = data

    lines: list[Gstr2bLine] = []
    for rec in records:
        per = period or parse_period(rec["period"])
        lines.append(
            Gstr2bLine(
                supplier_gstin=rec["supplier_gstin"].strip().upper(),
                number=rec["invoice_no"].strip(),
                invoice_date=date.fromisoformat(rec["invoice_date"].strip()),
                taxable=D(rec.get("taxable", ZERO)),
                tax=Tax(
                    igst=D(rec.get("igst", ZERO)),
                    cgst=D(rec.get("cgst", ZERO)),
                    sgst=D(rec.get("sgst", ZERO)),
                    cess=D(rec.get("cess", ZERO)),
                ),
                period=per,
            )
        )
    return lines


def parse_items_spec(spec: str) -> list[tuple[str, str, str]]:
    """Parse 'ITEM1:qty:price,ITEM2:qty:price' into list of (code, qty, price)."""
    items = []
    for chunk in spec.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = chunk.split(":")
        if len(parts) != 3:
            raise ValueError(f"invalid item spec '{chunk}', expected CODE:QTY:PRICE")
        items.append((parts[0].strip(), parts[1].strip(), parts[2].strip()))
    return items


def parse_command_lines(lines: list[str], base_dir: Path | None = None) -> list[dict]:
    """Parse command-file lines into structured command dicts."""
    commands: list[dict] = []
    for lineno, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens = shlex.split(stripped)
        cmd = tokens[0].upper()
        pos: list[str] = []
        kw: dict[str, str] = {}
        for tok in tokens[1:]:
            if "=" in tok and not tok.startswith("="):
                k, v = tok.split("=", 1)
                kw[k.strip().lower()] = v.strip()
            else:
                pos.append(tok)
        commands.append({
            "lineno": lineno,
            "cmd": cmd,
            "args": pos,
            "kwargs": kw,
            "base_dir": base_dir,
        })
    return commands


def load_command_file(path: str | Path) -> list[dict]:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    return parse_command_lines(text.splitlines(), base_dir=p.parent)
