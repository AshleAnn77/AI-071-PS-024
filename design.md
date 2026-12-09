# Design Document: AI-071-PS-024

## 1. Glossary

| Term | Meaning |
|---|---|
| ITC (input tax credit) | GST paid on purchases that can be used to reduce GST payable on sales |
| GSTR-2B | Government-generated monthly statement of purchases, built from what suppliers reported |
| Eligible ITC | Credit we are allowed to claim in the period after all checks |
| Held ITC | Credit on a purchase missing in 2B, kept aside and re-checked for up to 2 periods |
| Pending report | Where a held line goes after 2 periods with no match |
| Blocked credit | Credit never allowed: motor vehicles, food, club membership |
| ITC reversal | Giving back credit already claimed (180-day rule, exempt use) |
| Re-availed | Reversed credit taken again once the supplier is paid |
| Common input | Purchase used for both taxable and exempt supplies |
| RCM (reverse charge) | Buyer pays the tax directly in cash, then claims it as ITC in the same period |
| Set-off | Using credit to pay liability, in the fixed order of BR-11 |
| Carry-forward | Credit left unused after set-off, available next period |
| Cash payable | Liability still left after set-off |
| Nil return | Return for a period with no tax liability |
| Late fee | Fixed daily fee for filing late (Rs 50 per day, Rs 20 for nil return, cap Rs 10,000) |

_Parts A and B: add your own terms to this table._

## 2. Class diagram

### Part A: Sales

_Owner A fills this in._

### Part B: Purchases

_Owner B fills this in._

### Part C: Credit and payment

```mermaid
classDiagram
    class PurchaseLine {
        supplier_gstin
        invoice_no
        invoice_date
        status
        books: IGST CGST SGST
        gstr2b: IGST CGST SGST
        category
        paid_date
        common_input
        rcm
    }
    class LineDecision {
        eligible: per head
        held: per head
        blocked: per head
        reversed_180: per head
        reversed_proportionate: per head
        reavailed
        reason
    }
    class SetoffResult {
        cash: per head
        carry_forward: per head
        ledger
    }
    PurchaseLine --> LineDecision : decide_line()
    LineDecision --> SetoffResult : totals feed credit pool
```

Modules: `itc/eligibility.py` (BR-09), `itc/reversal.py` (BR-10), `liability/setoff.py`, `liability/interest.py`, `liability/summary.py` (BR-11).

Inputs received: from Part B, each purchase line with its status and tax amounts per head. From Part A, output tax per head per period, net of credit and debit notes.
Outputs handed over: cash payable per head, carry-forward, interest, late fee, per period.
All money is `Decimal`, rounded half-up to the rupee.

## 3. State diagram (Invoice)

_Owner A fills this in._

### 3b. State diagram (ITC on a purchase line), Part C

```mermaid
stateDiagram-v2
    [*] --> Received
    Received --> Held : MISSING_IN_2B
    Held --> Eligible : appears in 2B within 2 periods
    Held --> Pending : still missing after 2 periods
    Received --> Eligible : MATCHED or MISMATCH_AMOUNT (lower amount)
    Received --> Blocked : blocked category
    Eligible --> Reversed : unpaid after 180 days
    Reversed --> Eligible : supplier paid (re-availed)
    Eligible --> PartlyReversed : common input, exempt share removed
    Eligible --> UsedInSetoff
    PartlyReversed --> UsedInSetoff
    UsedInSetoff --> [*]
    Blocked --> [*]
    Pending --> [*]
```

## 4. Business rules

| ID | Rule | Owner |
|---|---|---|
| BR-01 | | A |
| BR-02 | | A |
| BR-03 | | A |
| BR-04 | | A |
| BR-05 | | A |
| BR-06 | | B |
| BR-07 | | B |
| BR-08 | | B |
| BR-09 | **ITC eligibility.** Only MATCHED and MISMATCH_AMOUNT lines give credit; a mismatch claims the lower amount per tax head. MISSING_IN_2B lines are held (not rejected, because the supplier may file late) and re-checked for 2 periods, then go to the pending report. MISSING_IN_BOOKS gives nothing. Blocked categories (motor vehicles, food, club membership) are INELIGIBLE regardless of match. Reverse-charge tax is paid in cash and claimed as ITC in the same period. | C |
| BR-10 | **ITC reversal.** If the supplier is not paid within 180 days of invoice date, reverse the ITC with 18% interest; day 180 is allowed, day 181 is reversed; re-avail when paid. Common inputs used partly for exempt supplies are reversed in proportion exempt turnover / total turnover. | C |
| BR-11 | **Set-off, interest and late fee.** IGST credit pays IGST, then CGST, then SGST. CGST credit pays CGST, then IGST. SGST credit pays SGST, then IGST. CGST and SGST never cross. IGST credit is used first. The remainder is cash; unused credit carries forward; reverse-charge tax is always cash. Tax is due on the 20th of the next month. Interest is 18% p.a. daily on net cash liability. Late fee is Rs 50 per day (Rs 20 for nil return), capped at Rs 10,000. | C |
| BR-12 | **Precedence.** Invoice validity (IRN, numbering) then tax computation then 2B matching then blocked list then 180-day reversal then proportionate reversal then set-off. | All |

## 5. Module ownership

| Module | Owner |
|---|---|
| Sales | A |
| Purchases and file reading | B |
| ITC and liability | C (`gst/itc/`, `gst/liability/`) |
| Data classes and pipeline | All |

## 6. Assumptions and open questions

| Question | Assumption | Answer from support |
|---|---|---|
| Until what date does reversal interest run: reversal date or payment date? | End date is a parameter; default to the period end | |
| Is interest per day on 365 days or the actual days in the year? | 365 days | |
| Is the Rs 50 per day late fee total for CGST and SGST together? | Yes, Rs 50 total | |
| Does a MATCHED line (within Rs 1) claim the books amount or the lower amount? | Books amount | |
| Is a payment on day 180 inside the limit? | Yes, within 180 days means up to and including day 180 | |
| Does the order between CGST and SGST for IGST spill-over follow the brief exactly? | Yes: CGST first, then SGST | |
