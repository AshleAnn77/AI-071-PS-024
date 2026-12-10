# Design Document: AI-071-PS-024

GST Invoicing, E-Invoice Validation and GSTR-2B Input Tax Credit Reconciliation

**Language:** Python 3.10+. **Interface:** command-file driven, no UI.

## 1. Glossary

| Term | Meaning |
|---|---|
| GSTIN | 15-character GST registration number; starts with the state code |
| HSN | Code that classifies goods (services use SAC codes) |
| Place of supply | The state that decides which tax applies |
| CGST, SGST | Central and state tax on a supply within a state |
| IGST | Tax on a supply between states |
| Cess | Extra tax on certain items |
| B2B, B2C | Sale to a registered business; sale to an unregistered person |
| IRN | Invoice Reference Number for an e-invoice (simulated) |
| Credit note, debit note | Document that reduces or increases an earlier invoice |
| Outward register | List of sales documents for a period |
| Purchase register | List of purchases recorded in our books |
| GSTR-2B | Government statement of purchases reported by suppliers |
| ITC | Input tax credit: tax paid on purchases, used against tax on sales |
| RCM | Reverse charge: the buyer pays the tax instead of the supplier |
| Reversal, re-availment | Giving back claimed credit; claiming it again later |
| Set-off | Using credit to pay tax liability |
| Return period | One month |
| Financial year | 1 April to 31 March |

## 2. Processing flow

```mermaid
flowchart TD
    A[Command file and 2B files] --> B[Invoice validity: IRN and numbering]
    B --> C[Tax computation]
    C --> D[GSTR-2B matching]
    D --> E[Blocked credit list]
    E --> F[180-day reversal]
    F --> G[Proportionate reversal]
    G --> H[Set-off and cash payable]
    H --> I[Reports]
```

Interest and late fee for late payment are calculated after set-off.

## 3. Class diagram

### Sales

```mermaid
classDiagram
    class Taxpayer {
        gstin
        state
        turnover
    }
    class Customer {
        code
        gstin
        state
    }
    class Item {
        code
        hsn
        rate
        cess_rate
        is_service
    }
    class Line {
        qty
        price
    }
    class Tax {
        igst
        cgst
        sgst
        cess
    }
    class Document {
        kind
        number
        issued_at
        place_of_supply
        taxable
        status
        irn
        irn_at
        original
    }
    class SalesBook {
        invoice()
        credit_note()
        debit_note()
        cancel()
        outward_register()
        totals()
    }
    Masters --> Taxpayer
    Masters --> Customer
    Masters --> Item
    SalesBook --> Masters
    SalesBook --> Document
    Document --> Customer
    Document --> Tax
    Line --> Item
    SalesBook ..> Line : calculates from
```

### Purchases, credit and payment (planned)

```mermaid
classDiagram
    class Supplier {
        code
        gstin
        state
    }
    class PurchaseInvoice {
        number
        invoice_date
        taxable
        category
        common_input
        paid_on
    }
    class Gstr2bLine {
        supplier_gstin
        number
        invoice_date
        period
    }
    class MatchResult {
        status
        differences
    }
    class ItcEntry {
        decision
        claim_period
        periods_held
        reversed_on
    }
    class PeriodSummary {
        liability
        credit
        cash_payable
        carried_forward
        interest
        late_fee
    }
    PurchaseInvoice --> Supplier
    PurchaseInvoice --> Tax
    Gstr2bLine --> Tax
    MatchResult --> PurchaseInvoice
    MatchResult --> Gstr2bLine
    ItcEntry --> MatchResult
    PeriodSummary --> ItcEntry
```

## 4. State diagrams

### Sales invoice (main entity)

```mermaid
stateDiagram-v2
    [*] --> PENDING_IRN : IRN required
    [*] --> VALID : IRN not required
    PENDING_IRN --> VALID : IRN within 24 hours
    PENDING_IRN --> INVALID_IRN : after 24 hours
    VALID --> CANCELLED : within 24 hours
```

### Input tax credit on a purchase

```mermaid
stateDiagram-v2
    [*] --> ELIGIBLE : matched or amount mismatch
    [*] --> HELD : missing in 2B
    [*] --> INELIGIBLE : blocked category
    HELD --> ELIGIBLE : appears in a later 2B
    HELD --> PENDING_REPORT : still missing after 2 periods
    ELIGIBLE --> REVERSED : unpaid after 180 days
    REVERSED --> ELIGIBLE : paid
```

RCM purchases become ELIGIBLE without 2B matching.

## 5. Business rules

| ID | Rule | Owner |
|---|---|---|
| BR-01 | If supplier state equals place of supply, charge CGST and SGST at half the rate each; otherwise IGST. Goods use the delivery or customer state; services without an address use the supplier's state. | A |
| BR-02 | Apply the item rate (0, 5, 12, 18, 28%) and any cess per line; round each tax head to the rupee once per document. | A |
| BR-03 | B2B invoices need an IRN within 24 hours if turnover exceeds Rs 5 crore; otherwise they become INVALID_IRN, are left out of the register and must be raised again with a new number. | A |
| BR-04 | Numbers run in sequence per financial year with no gaps. Cancellation is allowed within 24 hours of the IRN, and the number is kept. | A |
| BR-05 | A credit note must refer to an invoice, total credit notes cannot exceed its taxable value, and the last date is 30 November of the next financial year. | A |
| BR-06 | Listed services (such as legal and goods transport) from unregistered suppliers attract RCM. The tax is paid in cash and may be claimed as ITC in the same period. | B |
| BR-07 | Match on supplier GSTIN, invoice number (ignoring case and leading zeros) and date, with Rs 1 tolerance per tax head. Status is MATCHED, MISMATCH_AMOUNT, MISSING_IN_2B or MISSING_IN_BOOKS. | B |
| BR-08 | Claim MATCHED lines, and MISMATCH_AMOUNT lines at the lower amount. Hold MISSING_IN_2B for up to 2 more periods, then report as pending. Blocked categories (motor vehicles, food, club membership) are INELIGIBLE. | B |
| BR-09 | Reverse ITC if the supplier is unpaid after 180 days, with 18% interest from the claim date; claim again when paid. Reverse the exempt share of common inputs (exempt turnover / total turnover). | C |
| BR-10 | Use IGST credit against IGST, then CGST, then SGST; CGST credit against CGST then IGST; SGST credit against SGST then IGST. CGST and SGST never set off each other. The rest is paid in cash. | C |
| BR-11 | Tax is due on the 20th of the next month. Late payment attracts 18% a year, daily, on net cash liability, and a late fee of Rs 50 a day (Rs 20 for a nil return), capped at Rs 10,000. | C |
| BR-12 | Apply in this order: invoice validity, tax, 2B matching, blocked list, 180-day reversal, proportionate reversal, set-off. | All |

## 6. Module ownership

| Module | Contents | Owner |
|---|---|---|
| `gst/sales/` | Masters, tax, numbering, IRN, notes, outward register, e-way bill | Ashle Ann Joseph (A) |
| `gst/purchases/` | Suppliers, purchase register, RCM, matching, held lines, reconciliation report | Athul Paul Benny (B) |
| `gst/fileio/` | Command and CSV/JSON data file reading | Athul Paul Benny (B) |
| `gst/itc/` | Eligibility totals, reversals, set-off, interest, late fee, liability & variance summaries | Aron Mathew (C) |
| `gst/domain/`, `gst/pipeline.py`, `gst/main.py` | Shared data classes, CLI, and BR-12 processing pipeline | All |

## 7. Assumptions and open questions

| Question | Assumption | Answer from support |
|---|---|---|
| Is the 24-hour IRN limit counted from a time or a date? | From the invoice time; exactly 24 hours is valid | |
| Goods billed to a Karnataka customer but delivered to Tamil Nadu: which state applies? | Delivery state, so IGST | |
| Can an invoice without an IRN be cancelled? | Yes, within 24 hours of the invoice time | |
| Do credit and debit notes need their own IRN? | Not in our system | |
| Are leading zeros stripped from the whole number or each number in it? | Each number; the prefix is kept, so INV-0012 matches inv-12 but not 0012 | |
| Are 2B and purchase files per invoice or per tax-rate line? | Add up by supplier, number and date before matching | |
| Which amount is claimed for a match within Rs 1? | The lower one | |
| When does reversal interest start? | Last day of the period in which ITC was claimed | |
| Do RCM purchases follow 2B matching and the 180-day rule? | No | |
| Does exempt turnover include 0% items, and how are common inputs marked? | Yes; a common_input flag on the purchase | |
| How are interest and late fee rounded? | Two decimals, half-up | |
