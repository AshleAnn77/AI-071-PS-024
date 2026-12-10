from decimal import Decimal

from .eligibility import HEADS, money, summarize_itc


def build_itc_report(period, decisions, liability_result, reversals=None):
    return {
        "period": period,
        "itc_summary": summarize_itc(decisions),
        "reversals": reversals or [],
        "liability": liability_result,
        "line_decisions": decisions,
    }


def format_liability_summary(summary) -> str:
    """Format PeriodSummary into a plain-text liability & set-off table."""
    yr, mo = summary.period
    out = [
        f"LIABILITY & ITC SUMMARY ({yr:04d}-{mo:02d})",
        f"Due date: {summary.due_date.isoformat()} | "
        f"Payment date: {summary.payment_date.isoformat() if summary.payment_date else 'N/A'} | "
        f"Days late: {summary.days_late} | Nil return: {'YES' if summary.is_nil_return else 'NO'}",
        f"Turnover (Exempt / Total): {summary.exempt_turnover:.2f} / {summary.total_turnover:.2f}",
        "",
        f"{'Head':<8}{'Output':>12}{'Open CF':>12}{'Eligible':>12}{'Reavail':>12}"
        f"{'Rev180':>12}{'RevExmpt':>12}{'Net ITC':>12}{'Cash':>12}{'CarryFwd':>12}",
    ]
    liab = summary.liability_result
    outward = summary.outward_tax.as_dict()
    itc_elig = summary.itc_summary["eligible"]
    for h in HEADS:
        out.append(
            f"{h.upper():<8}"
            f"{money(outward[h]):>12.2f}"
            f"{money(summary.opening_carry_forward[h]):>12.2f}"
            f"{money(itc_elig[h]):>12.2f}"
            f"{money(summary.reavailments_180[h]):>12.2f}"
            f"{money(summary.reversals_180[h]):>12.2f}"
            f"{money(summary.reversals_exempt[h]):>12.2f}"
            f"{money(liab['net_itc'][h]):>12.2f}"
            f"{money(liab['cash_payable'][h]):>12.2f}"
            f"{money(summary.carried_forward[h]):>12.2f}"
        )

    out.append("")
    out.append("ITC Pool Summary:")
    for bucket in ("eligible", "held", "blocked", "pending"):
        vals = summary.itc_summary.get(bucket, {})
        tot = sum(money(vals.get(h, 0)) for h in HEADS)
        out.append(
            f"  {bucket.upper():<10} IGST={money(vals.get('igst', 0)):.2f} "
            f"CGST={money(vals.get('cgst', 0)):.2f} SGST={money(vals.get('sgst', 0)):.2f} "
            f"Cess={money(vals.get('cess', 0)):.2f} Total={tot:.2f}"
        )

    out.append("")
    out.append("Set-off Allocations:")
    if liab["allocations"]:
        for a in liab["allocations"]:
            out.append(
                f"  {a['credit_head'].upper()} credit -> {a['liability_head'].upper()} liability: "
                f"{money(a['amount']):.2f}"
            )
    else:
        out.append("  (none)")

    out.append("")
    out.append(f"Outward Cash Payable  : {money(liab['total_cash_payable']):.2f}")
    out.append(f"RCM Cash Payable      : {money(liab['rcm_cash_payable']):.2f}")
    if liab.get("excess_reversal_payable", Decimal("0")) > 0:
        out.append(f"Excess Reversal Cash  : {money(liab['excess_reversal_payable']):.2f}")
    out.append(f"Total Cash Liability  : {money(liab['total_cash_payable_including_rcm']):.2f}")
    out.append(f"Late Payment Interest : {money(summary.interest):.2f}")
    out.append(f"180-Day Rev Interest  : {money(summary.reversal_interest):.2f}")
    out.append(f"Late Fee              : {money(summary.late_fee):.2f}")
    return "\n".join(out)


def format_variance_report(period, gstr1_tax, gstr3b_tax) -> str:
    """Stretch goal: Compare GSTR-1 (outward register) vs GSTR-3B outward tax."""
    yr, mo = period
    g1 = gstr1_tax.as_dict()
    g3 = gstr3b_tax.as_dict()
    lines = [
        f"GSTR-1 vs GSTR-3B VARIANCE REPORT ({yr:04d}-{mo:02d})",
        f"{'Head':<8}{'GSTR-1':>12}{'GSTR-3B':>12}{'Variance':>12}",
    ]
    for h in HEADS:
        v1, v3 = money(g1[h]), money(g3[h])
        lines.append(f"{h.upper():<8}{v1:>12.2f}{v3:>12.2f}{v1 - v3:>12.2f}")
    return "\n".join(lines)
