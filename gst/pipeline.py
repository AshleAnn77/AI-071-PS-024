"""End-to-end GST engine orchestrating Sales (Part A), Purchases/2B (Part B), and ITC/Liability (Part C)."""
import calendar
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from gst.domain.models import Gstr2bLine, PeriodSummary, Tax, ZERO
from gst.domain.money import D
from gst.fileio.reader import (
    load_command_file,
    load_customers_csv,
    load_gstr2b_file,
    load_items_csv,
    load_purchases_csv,
    load_suppliers_csv,
    parse_dt,
    parse_items_spec,
    parse_period,
)
from gst.itc.eligibility import HEADS, decide_itc, money, summarize_itc
from gst.itc.exempt_reversal import calculate_exempt_reversal
from gst.itc.liability import (
    calculate_late_fee,
    calculate_late_interest,
    calculate_liability,
    period_due_date,
)
from gst.itc.report import format_liability_summary, format_variance_report
from gst.itc.reversal import process_180_day_reversal
from gst.purchases.matching import reconcile_period
from gst.purchases.register import PurchaseRegister, normalize_invoice_no
from gst.purchases.report import format_reconciliation
from gst.sales.eway import generate_eway_bill
from gst.sales.masters import Masters
from gst.sales.register import SalesBook
from gst.sales.report import format_register


def _zero_map() -> dict[str, Decimal]:
    return {h: Decimal("0.00") for h in HEADS}


def _resolve_path(path_str: str, base_dir: Path | None) -> Path:
    p = Path(path_str)
    if not p.is_absolute() and base_dir is not None:
        return base_dir / p
    return p


class GstEngine:
    """Integrated command-file driven GST compliance engine following BR-12 precedence."""

    def __init__(self):
        self.masters = Masters()
        self.sales = SalesBook(self.masters)
        self.purchases = PurchaseRegister(self.masters)
        self.gstr2b_by_period: dict[tuple[int, int], list[Gstr2bLine]] = {}
        self.held_queue: list = []
        self.pending_items: list = []
        self._claimed_records: dict[tuple[str, str, date], dict] = {}
        self.carry_forward: dict[str, Decimal] = _zero_map()
        self.reconciliations: dict[tuple[int, int], dict] = {}
        self.period_summaries: dict[tuple[int, int], PeriodSummary] = {}
        self.eway_bills: dict[str, object] = {}

    def load_gstr2b(self, period: tuple[int, int], lines: list[Gstr2bLine]) -> None:
        self.gstr2b_by_period[period] = lines

    def reconcile(
        self,
        year: int,
        month: int,
        gstr2b_lines: list[Gstr2bLine] | None = None,
        payment_date: date | str | None = None,
        nil_return: bool | None = None,
    ) -> PeriodSummary:
        """Run full BR-12 pipeline for one monthly period."""
        period = (year, month)
        last_day = calendar.monthrange(year, month)[1]
        period_end = date(year, month, last_day)
        as_of_dt = datetime(year, month, last_day, 23, 59, 59)

        if isinstance(payment_date, str):
            payment_date = date.fromisoformat(payment_date)

        # 1 & 2. Sales invoice validity (IRN) & outward tax computation
        self.sales.expire_pending(as_of_dt)
        outward_tax = self.sales.totals(year, month)
        exempt_turnover, total_turnover = self.sales.turnover_summary(year, month)

        # 3 & 4. GSTR-2B matching, RCM, and blocked credit check
        period_purchases = self.purchases.for_period(year, month)
        lines_2b = (
            gstr2b_lines
            if gstr2b_lines is not None
            else self.gstr2b_by_period.get(period, [])
        )
        match_results, self.held_queue, newly_pending = reconcile_period(
            period_purchases, lines_2b, self.held_queue, period
        )
        self.pending_items.extend(newly_pending)

        decisions: list[dict] = []
        rcm_cash = _zero_map()
        newly_claimed_keys: list[tuple[str, str, date]] = []

        for mr in match_results:
            if mr.purchase is not None:
                p = mr.purchase
                line_dict = {
                    "invoice_no": p.number,
                    "match_status": mr.status,
                    "category": p.category,
                    "rcm": p.rcm,
                    "books_tax": p.tax.as_dict(),
                    "two_b_tax": (
                        mr.gstr2b.tax.as_dict()
                        if mr.gstr2b is not None
                        else p.tax.as_dict()
                    ),
                }
            else:
                line_dict = {
                    "invoice_no": mr.gstr2b.number,
                    "match_status": "MISSING_IN_BOOKS",
                    "books_tax": {},
                    "two_b_tax": mr.gstr2b.tax.as_dict(),
                }

            dec = decide_itc(line_dict, periods_missing=mr.periods_missing)
            decisions.append(dec)

            if mr.purchase is not None and mr.purchase.rcm:
                p_tax = mr.purchase.tax.as_dict()
                for h in HEADS:
                    rcm_cash[h] += money(p_tax[h])

            if (
                dec["decision"] == "ELIGIBLE"
                and mr.purchase is not None
                and not mr.purchase.rcm
            ):
                p = mr.purchase
                key = (p.supplier.code, normalize_invoice_no(p.number), p.invoice_date)
                self._claimed_records[key] = {
                    "purchase": p,
                    "claimed_itc": dec["eligible_itc"],
                    "claim_date": period_end,
                    "reversed": False,
                    "reavailed": False,
                }
                newly_claimed_keys.append(key)

        # Refresh payment dates on all claimed records from purchase register
        latest_by_key = {
            (p.supplier.code, normalize_invoice_no(p.number), p.invoice_date): p.paid_on
            for p in self.purchases.invoices()
        }
        for key, rec in self._claimed_records.items():
            if key in latest_by_key and latest_by_key[key] is not None:
                rec["purchase"].paid_on = latest_by_key[key]

        # 5. 180-day reversal and re-availment
        reversals_180 = _zero_map()
        reavailments_180 = _zero_map()
        reversal_interest = Decimal("0.00")

        for key, rec in self._claimed_records.items():
            if rec["reavailed"]:
                continue
            p = rec["purchase"]
            inv_dict = {
                "invoice_no": p.number,
                "invoice_date": p.invoice_date,
                **rec["claimed_itc"],
            }
            rev_res = process_180_day_reversal(
                inv_dict,
                payment_date=p.paid_on,
                claim_date=rec["claim_date"],
                as_of_date=period_end,
                already_reversed=rec["reversed"],
            )
            if rev_res["reversal_required"] and not rec["reversed"]:
                for h in HEADS:
                    reversals_180[h] += rev_res["reversed_itc"][h]
                reversal_interest += rev_res["interest"]
                rec["reversed"] = True
            elif rec["reversed"] and any(
                v > Decimal("0") for v in rev_res["reavailed_itc"].values()
            ):
                for h in HEADS:
                    reavailments_180[h] += rev_res["reavailed_itc"][h]
                rec["reavailed"] = True

        # 6. Proportionate reversal of common inputs
        common_itc = _zero_map()
        for key in newly_claimed_keys:
            rec = self._claimed_records[key]
            if rec["purchase"].common_input and not rec["reversed"]:
                for h in HEADS:
                    common_itc[h] += rec["claimed_itc"][h]

        exempt_res = calculate_exempt_reversal(
            common_itc, exempt_turnover, total_turnover
        )
        reversals_exempt = exempt_res["reversed_itc"]

        # 7. ITC set-off, carry-forward, late interest & late fee
        itc_summary = summarize_itc(decisions)
        opening_cf = self.carry_forward.copy()
        gross_credit = {
            h: opening_cf[h] + itc_summary["eligible"][h] + reavailments_180[h]
            for h in HEADS
        }
        total_reversals = {
            h: reversals_180[h] + reversals_exempt[h]
            for h in HEADS
        }
        liability_res = calculate_liability(
            outward_tax.as_dict(),
            gross_credit,
            reversal_itc=total_reversals,
            rcm_cash=rcm_cash,
        )
        carried_forward = liability_res["unused_itc"].copy()
        self.carry_forward = carried_forward.copy()

        due_dt = period_due_date(year, month)
        is_nil = (
            (
                outward_tax.total() == ZERO
                and total_turnover == ZERO
                and sum(rcm_cash.values()) == ZERO
            )
            if nil_return is None
            else bool(nil_return)
        )
        if payment_date is not None and payment_date > due_dt:
            late_int = calculate_late_interest(
                liability_res["total_cash_payable_including_rcm"],
                due_dt,
                payment_date,
            )
            days_late = late_int["days_late"]
            interest = late_int["interest"]
            late_fee = calculate_late_fee(days_late, nil_return=is_nil)
        else:
            days_late = 0
            interest = Decimal("0.00")
            late_fee = Decimal("0.00")

        self.reconciliations[period] = {
            "match_results": match_results,
            "decisions": decisions,
            "pending_items": list(newly_pending),
        }
        summary = PeriodSummary(
            period=period,
            outward_tax=outward_tax,
            exempt_turnover=exempt_turnover,
            total_turnover=total_turnover,
            itc_summary=itc_summary,
            reversals_180=reversals_180,
            reavailments_180=reavailments_180,
            reversals_exempt=reversals_exempt,
            reversal_interest=reversal_interest,
            rcm_cash=rcm_cash,
            opening_carry_forward=opening_cf,
            liability_result=liability_res,
            carried_forward=carried_forward,
            due_date=due_dt,
            payment_date=payment_date,
            days_late=days_late,
            interest=interest,
            late_fee=late_fee,
            is_nil_return=is_nil,
        )
        self.period_summaries[period] = summary
        return summary

    def format_outward_register(self, year: int, month: int, as_of: datetime | None = None) -> str:
        if as_of is None:
            last_day = calendar.monthrange(year, month)[1]
            as_of = datetime(year, month, last_day, 23, 59, 59)
        return format_register(self.sales, year, month, as_of)

    def format_reconciliation(self, year: int, month: int) -> str:
        period = (year, month)
        if period not in self.reconciliations:
            raise ValueError(f"period {year:04d}-{month:02d} has not been reconciled")
        rec = self.reconciliations[period]
        return format_reconciliation(
            period,
            rec["match_results"],
            rec["decisions"],
            rec["pending_items"],
        )

    def format_liability(self, year: int, month: int) -> str:
        period = (year, month)
        if period not in self.period_summaries:
            raise ValueError(f"period {year:04d}-{month:02d} has not been reconciled")
        return format_liability_summary(self.period_summaries[period])

    def format_variance(self, year: int, month: int) -> str:
        period = (year, month)
        if period not in self.period_summaries:
            raise ValueError(f"period {year:04d}-{month:02d} has not been reconciled")
        gstr1_tax = self.sales.totals(year, month)
        gstr3b_tax = self.period_summaries[period].outward_tax
        return format_variance_report(period, gstr1_tax, gstr3b_tax)

    def run_command_file(self, path: str | Path) -> list[str]:
        """Execute all commands in a command file and return printed report outputs."""
        commands = load_command_file(path)
        return self.execute_commands(commands)

    def execute_commands(self, commands: list[dict]) -> list[str]:
        outputs: list[str] = []
        for entry in commands:
            cmd = entry["cmd"]
            args = entry["args"]
            kw = entry["kwargs"]
            base_dir = entry.get("base_dir")

            if cmd == "TAXPAYER":
                self.masters.register_taxpayer(args[0], args[1], args[2])
            elif cmd == "CUSTOMER":
                state = None if len(args) < 2 or args[1].upper() == "NONE" else args[1]
                gstin = None if len(args) < 3 or args[2].upper() == "NONE" else args[2]
                self.masters.add_customer(args[0], state=state, gstin=gstin)
            elif cmd == "SUPPLIER":
                gstin = None if len(args) < 3 or args[2].upper() == "NONE" else args[2]
                name = args[3] if len(args) >= 4 else kw.get("name", "")
                self.masters.add_supplier(args[0], args[1], gstin=gstin, name=name)
            elif cmd == "ITEM":
                cess_rate = kw.get("cess_rate", args[3] if len(args) >= 4 else "0")
                is_service = kw.get(
                    "is_service", args[4] if len(args) >= 5 else "false"
                ).lower() in {"true", "1", "yes"}
                self.masters.add_item(
                    args[0], args[1], args[2], cess_rate=cess_rate, is_service=is_service
                )
            elif cmd == "LOAD_ITEMS":
                load_items_csv(_resolve_path(args[0], base_dir), self.masters)
            elif cmd == "LOAD_CUSTOMERS":
                load_customers_csv(_resolve_path(args[0], base_dir), self.masters)
            elif cmd == "LOAD_SUPPLIERS":
                load_suppliers_csv(_resolve_path(args[0], base_dir), self.masters)
            elif cmd == "LOAD_PURCHASES":
                load_purchases_csv(_resolve_path(args[0], base_dir), self.purchases)
            elif cmd == "LOAD_GSTR2B":
                period = parse_period(args[0])
                lines = load_gstr2b_file(_resolve_path(args[1], base_dir), period=period)
                self.load_gstr2b(period, lines)
            elif cmd == "INVOICE":
                lines = [
                    self.sales.line(code, qty, price)
                    for code, qty, price in parse_items_spec(args[2])
                ]
                doc = self.sales.invoice(
                    args[0],
                    lines,
                    parse_dt(args[1]),
                    delivery_state=kw.get("delivery_state"),
                )
                if "irn_at" in kw:
                    self.sales.generate_irn(doc.number, parse_dt(kw["irn_at"]))
                if "distance_km" in kw:
                    self.eway_bills[doc.number] = generate_eway_bill(
                        doc, int(kw["distance_km"])
                    )
            elif cmd == "IRN":
                self.sales.generate_irn(args[0], parse_dt(args[1]))
            elif cmd == "REGENERATE":
                irn_at = parse_dt(kw["irn_at"]) if "irn_at" in kw else None
                self.sales.regenerate(args[0], parse_dt(args[1]), irn_at=irn_at)
            elif cmd == "CREDIT_NOTE":
                lines = [
                    self.sales.line(code, qty, price)
                    for code, qty, price in parse_items_spec(args[2])
                ]
                self.sales.credit_note(args[0], lines, parse_dt(args[1]))
            elif cmd == "DEBIT_NOTE":
                lines = [
                    self.sales.line(code, qty, price)
                    for code, qty, price in parse_items_spec(args[2])
                ]
                self.sales.debit_note(args[0], lines, parse_dt(args[1]))
            elif cmd == "CANCEL":
                self.sales.cancel(args[0], parse_dt(args[1]))
            elif cmd == "PURCHASE":
                paid_on = kw.get("paid_on")
                if paid_on and paid_on.upper() == "NONE":
                    paid_on = None
                period = parse_period(kw["period"]) if "period" in kw else None
                rcm_val = (
                    kw["rcm"].lower() in {"true", "1", "yes"}
                    if "rcm" in kw
                    else None
                )
                self.purchases.add_line(
                    supplier_code=args[0],
                    number=args[1],
                    invoice_date=args[2],
                    taxable=args[3],
                    igst=args[4] if len(args) > 4 else kw.get("igst", "0"),
                    cgst=args[5] if len(args) > 5 else kw.get("cgst", "0"),
                    sgst=args[6] if len(args) > 6 else kw.get("sgst", "0"),
                    cess=args[7] if len(args) > 7 else kw.get("cess", "0"),
                    category=kw.get("category", "general"),
                    is_service=kw.get("is_service", "false"),
                    common_input=kw.get("common_input", "false"),
                    paid_on=paid_on,
                    rcm=rcm_val,
                    rate=kw.get("rate"),
                    cess_rate=kw.get("cess_rate", "0"),
                    period=period,
                )
            elif cmd == "PAY_PURCHASE":
                self.purchases.record_payment(args[0], args[1], args[2])
            elif cmd == "RECONCILE":
                yr, mo = parse_period(args[0])
                pay_dt = kw.get("payment_date")
                nil_opt = kw.get("nil_return")
                nil_flag = (
                    None
                    if nil_opt is None or nil_opt.lower() == "auto"
                    else nil_opt.lower() in {"true", "1", "yes"}
                )
                self.reconcile(yr, mo, payment_date=pay_dt, nil_return=nil_flag)
            elif cmd == "PRINT_REGISTER":
                yr, mo = parse_period(args[0])
                as_of = parse_dt(kw["as_of"]) if "as_of" in kw else None
                outputs.append(self.format_outward_register(yr, mo, as_of=as_of))
            elif cmd == "PRINT_RECONCILIATION":
                yr, mo = parse_period(args[0])
                outputs.append(self.format_reconciliation(yr, mo))
            elif cmd == "PRINT_LIABILITY":
                yr, mo = parse_period(args[0])
                outputs.append(self.format_liability(yr, mo))
            elif cmd == "PRINT_VARIANCE":
                yr, mo = parse_period(args[0])
                outputs.append(self.format_variance(yr, mo))
            elif cmd == "EWAY":
                doc = self.sales.find(args[0])
                eb = generate_eway_bill(doc, int(args[1]))
                self.eway_bills[doc.number] = eb
                outputs.append(
                    f"EWAY {eb.document_number}: required={eb.required} "
                    f"value={eb.consignment_value:.2f} distance={eb.distance_km}km "
                    f"valid_until={eb.valid_until.isoformat()}"
                )
            else:
                raise ValueError(f"unknown command '{cmd}' on line {entry['lineno']}")

        return outputs
