# A sheet: the 10-year project model (**BL-2063, next train**)

`project-model.json` is a **10-year project model of 3 000 formula cells** — capex, opex and financing for 40 assets — and a scripted
what-if session on it: a growing draft typed one keystroke at a time, a low and a high case side by side, a stored draft, a Keep of which one
override has gone stale, and a live case watched by a subscriber. Each step comes with what the database must answer. Aouda's raw-HTTP and
TypeScript SDK acceptance tests drive this exact file against a real server, and its C# SDK test drives the model the file is written from
(byte for byte the same file in each repository, SHA-256 `4ef896e4a9467e55c2d7770691dc4f2527f754d89739f5fc383c2707d3299c96`). It is the worked example behind
[Build a live financial model, step 10](../../guides/financial-model.md#step-10-what-if-cases--scenarios-not-a-scenario-column) and
[Formulas: scenarios](../../guides/formulas.md#scenarios-a-draft-the-database-keeps).

## The model

| Table | Key | What it holds |
|---|---|---|
| `assumptions` | `Name` | plain: `TaxRate`, `InterestRate`, `DebtShare`, `RepayRate`, `DepRate`, `OpeningCash` (`Decimal(18,4)`) |
| `market` | `Year` | plain: `Price`, `UnitCost` (`Decimal(18,2)`), `Discount` (`Decimal(18,4)`), one row a year, 2027–2036 |
| `asset_plan` | `Asset, Line, Year` | inputs `Capex`, `Volume`, `FixedOpex`; formula rows `Revenue`, `VariableOpex`, `Opex`, `Ebitda`, `CumCapex`, `Depreciation`, `Ebit` — 2 800 cells |
| `project` | `Line, Year` | `Revenue`, `Opex`, `Ebitda`, `Capex`, `Depreciation` (each the sum of 40 assets), `DebtDraw`, `DebtRepayment`, `DebtClosing`, `Interest`, `Ebt`, `Tax`, `NetIncome`, `CashFlow`, `CashBalance`, `Dscr` — 150 cells |
| `asset_kpi` | `Asset` | `LifetimeEbitda` — 40 cells |
| `kpi` | `Name` | `Npv`, `TotalRevenue`, `TotalCapex`, `TotalTax`, `TotalNetIncome`, `EndCash`, `MinCash`, `PeakDebt`, `MinDscr`, `BestAssetEbitda` — 10 cells |
| `drafts` | the scenario shape | a stored scenario table (`"scenarios": true`) |
| `shared`, `sharedvalues` | the scenario and values shapes | a live scenario table and its values table |

**Every running total is written in closed form.** A formula chain is at most 16 cells long, so a balance carried year to year under a P&L
(`Cash(2036) = Cash(2035) + …`) would pass the bound around year six. The model writes the cash balance as `OpeningCash + Σ CashFlow` of the
years so far, the debt as `Σ draws − Σ repayments`, and so on; its longest chain is 11 cells. Do the same in a sheet of your own.

**The file stores formula templates, not 3 000 formulas.** A formula whose key parts are all relative (`cellHere("Amount", { Line: "Volume" })`
reads the same row's asset and year) is the same JSON in every row, so each entry of `templates` is one formula, its fixed key parts and the
dimensions (`each`: `Asset`, `Year`) it is written to. Write each template out over `assets` × `years` and insert the rows; `asset_plan`'s
inputs are in `assetInputs` (for each line, each asset's ten years in order), the plain tables' rows in `rows`.

## What each step must answer

Every expected answer is a **count** and a **digest** of its cells, so a test can check every cell exactly without the file listing them:
the SHA-256 (lower hex) of the UTF-8 lines `id=value\n`, sorted by id (byte order), where `id` is the table, then each key part in key order,
joined by `/`, then `.` and the column (`asset_plan/A01/Revenue/2027.Amount`), and `value` the decimal at scale 2 (`1.50`, `-2.00`) or `null`. A
value with a digit past the scale is not rounded: it can only disagree. Beside each digest, `summary` lists the cells of the
`project`, `asset_kpi` and `kpi` tables in plain text.

| Member | The step | What it holds |
|---|---|---|
| `baseline` | build the model and read it settled | every formula cell |
| `keystrokes` | 200 evaluations of a growing draft (a keystroke on a cell already in the draft replaces its value) | each evaluation's `changed` |
| `cases.low`, `cases.high` | one evaluation with two sets — low: every year's price 8 % lower and a 25 % tax rate; high: every year's price 8 % higher and every asset's 2028 volume 10 % higher — then the two stored in `drafts` and evaluated by name | each set's `changed` |
| `cases.keep` | set `plan`, let another writer move one target (`otherWriter`), then Keep | each override's `outcome` and `formulaRemoved`; the model after it (`after`) |
| `cases.live` | set `board` in the live table, then move a base input (`baseMove`) | the values table's rows of `board`, before and after the move |

For the low and high cases a real server answers, against the model as built: 1 327 formula cells change in the low case and 1 409 in the high
one; `kpi Npv` goes from 147 783 272.12 to 109 370 973.48 (low) and 184 703 420.23 (high), `MinDscr` from 3.46 to 2.66 and 4.26.

**Keep is not atomic.** In `cases.keep` eleven overrides are kept and one — the capex another writer moved after the draft was set — is
answered `stale`, written nowhere, and left in the scenario; a second Keep answers it `stale` again and writes nothing twice. The model after
the Keep (`after`) is the base, the other writer's value and the eleven kept overrides.
