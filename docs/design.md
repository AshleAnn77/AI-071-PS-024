# Design Document: AI-071-PS-024

## 1. Glossary

| Term | Meaning |
|---|---|
| | |

## 2. Class diagram

### Part A: Sales
```mermaid
classDiagram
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
### Part B: Purchases

### Part C: Credit and payment

## 3. State diagram (Invoice)
```mermaid
stateDiagram-v2
    [*] --> PENDING_IRN : IRN required
    [*] --> VALID : IRN not required
    PENDING_IRN --> VALID : IRN within 24 hours
    PENDING_IRN --> INVALID_IRN : after 24 hours
    VALID --> CANCELLED : within 24 hours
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
| BR-09 | | C |
| BR-10 | | C |
| BR-11 | | C |
| BR-12 | | All |

## 5. Module ownership

| Module | Owner |
|---|---|
| Sales | A |
| Purchases and file reading | B |
| ITC and liability | C |
| Data classes and pipeline | All |

## 6. Assumptions and open questions

| Question | Assumption | Answer from support |
|---|---|---|
| | | |
