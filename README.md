# AI-071-PS-024

GST Invoicing, E-Invoice Validation and GSTR-2B Input Tax Credit Reconciliation

**Language:** Python 3.10+ (command-file driven, no UI)

## Team and ownership

| Part | Member | Modules | Business rules |
|---|---|---|---|
| A: Sales | Ashle Ann Joseph | `gst/sales/` (masters, tax, IRN, numbering, credit/debit notes, outward register, e-way bill) | BR-01 to BR-05 |
| B: Purchases | Athul Paul Benny | `gst/purchases/` and `gst/fileio/` (command/CSV/JSON reading, purchase register, RCM, GSTR-2B matching, reconciliation report) | BR-06 to BR-08 |
| C: Credit and payment | Aron Mathew | `gst/itc/` (ITC eligibility, 180-day & exempt reversals, set-off, interest, late fee, liability & variance summaries) | BR-09 to BR-11 |
| Shared | All three | `gst/domain/`, `gst/pipeline.py`, `gst/main.py`, `docs/design.md` | BR-12 |

## Documents

- [Design document](docs/design.md)
- [Decision log](docs/decision_log.md)

## Project structure

```text
gst/
  domain/      Shared dataclasses (`models.py`) and Decimal rounding helpers (`money.py`)
  sales/       Part A: Masters, tax & POS, IRN, FY numbering, notes, register, report, e-way bill
  purchases/   Part B: Purchase register, RCM detection, GSTR-2B matching, reconciliation report
  fileio/      Part B: CSV, JSON, and command-file parsers
  itc/         Part C: ITC eligibility, 180-day & exempt reversals, set-off, interest/late fee, reports
  pipeline.py  BR-12 multi-period orchestration engine (`GstEngine`)
  main.py      CLI entry point (`python -m gst <command_file>`)
sample_data/   Sample masters, 3-period GSTR-2B files, purchases, and `commands.txt`
tests/         Unit, edge-case, stretch-goal, and end-to-end integration tests
docs/          Design document and decision log
```

## How to run

Run the end-to-end sample command file:

```bash
python -m gst sample_data/commands.txt
```

Run the full test suite:

```bash
pytest -v
```
