from .eligibility import summarize_itc

def build_itc_report(period, decisions, liability_result, reversals=None):
    return {"period": period, "itc_summary": summarize_itc(decisions),
            "reversals": reversals or [], "liability": liability_result,
            "line_decisions": decisions}
