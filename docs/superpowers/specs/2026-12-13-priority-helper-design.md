# One priority helper for Process Sheet, Job Card and stock reports

Issue: #323 (part of #165). Status: design approved in the conversation on 2026-12-13. Code: done except the final dev replay.

## Why

Process Sheet, Process Job Card and 3 reports calculate priority or urgency with their own rules. The rules do not agree.

Example: an item has 6 pcs on Sales Order, no stock and a ROL of 42.
- A submitted Process Sheet (PS1) makes 35 pcs. The cron makes PS2 for 40 pcs. This is correct: the position after PS1 is 35 - 6 = 29, which is less than the ROL.
- PS2 gets priority 10 (Sales Order level). `return_priority_psd` counts WIP and PO, but not the planned qty of PS1.
- At rod cutting, the planned qty of PS1 goes to 0 and the 35 pcs go to WIP. Thus the Sales Order branch sees the order covered, and PS2 changes to 37.

PS1 covers the Sales Order. PS2 must have a stock level from the start, and the level must not change at rod cutting.

## Goals

- One helper gives the priority to Process Sheets, Job Cards and the reports.
- The oldest supply covers the most urgent need first.
- The same item gets the same level in Items For Production and Raw Material Needed.
- The rules follow DDMRP, the industry standard, without new words for users.

## Non-goals

- No change to how the ROL and the ROQ are calculated.
- No change to when the cron makes a new Process Sheet (`get_qty_to_manufacture`).

## Anti-goals

- A priority that changes when stock moves from planned to WIP.
- Every row shaded in a report. Only urgent rows get a shade.
- Step values in rupees. Another currency must work without new settings.

## Approaches

| Approach | Trade-off | Decision |
|---|---|---|
| Subtract the qty of older Process Sheets in `return_priority_psd` | Small change. Fixes the example, but the Job Card keeps its own rule. | Rejected |
| One supply queue for each item, one number scheme for all | Larger change. Process Sheet, Job Card and reports agree. | Chosen |

## Design

### Supply queue for each item (stock items)

Position P = supply before a lot, less the Sales Order qty and the qty reserved for production.

Supply, in this order:
1. Ready stock: finished, raw material and dead stock warehouses. PO and indent.
2. WIP of submitted Process Sheets, oldest first. A Process Sheet gets WIP up to its `produced_qty`.
3. WIP that is left over (no open Process Sheet takes it).
4. The planned qty of submitted Process Sheets (`quantity - produced_qty`), oldest first.
5. Draft Process Sheets (`quantity`), oldest first.

Each lot gets the level of P before the lot: that is the most urgent need that it covers. A Process Sheet with WIP and a planned qty gets the more urgent of its 2 levels.

A Job Card gets the priority of its Process Sheet. Inside one priority, the later operation comes first, as the Production Planning report sorts now.

A made to order item uses its own Sales Order line: range 1-20 from its value and age. A made to order Process Sheet with no open Sales Order line keeps 999.

### Number scheme

The field `priority` stays Int on both DocTypes. 1 is the most urgent.

| Number | Meaning | When | Rank in the range | Shade |
|---|---|---|---|---|
| 1-20 | Sales Order | P < 0, Sales Order qty open | percentile of (Sales Order value covered x days old) | red, 1 deep to 20 light |
| 21-40 | For production | P < 0, no Sales Order qty open | percentile of the value of the short qty | purple, deep to light |
| 41-45 | 2 Critical | P < 0.25 x ROL | percentile of the value of the gap | yellow, deepest |
| 46-50 | 3 Urgent | P < 0.5 x ROL | same | yellow |
| 51-55 | 4 Order Now | P < 0.75 x ROL | same | yellow, light |
| 56-60 | 5 Order | P < ROL | same | yellow, lightest |
| 70 | 6 Plan | P < ROL + ROQ / 2 | - | white |
| 80 | 7 OK | P <= ROL + ROQ | - | white |
| 85 | 8 Over Stocked | P > ROL + ROQ (submitted) | - | white |
| 91 | No need | no ROL and P >= 0, or dead stock (submitted) | - | white |
| 999 | Job Card to check again | existing sentinel of `create_new_job_cards` | - | white |

- Percentile: on each cron run, the lots in one range are sorted by their value, highest first. The highest value gets the first number of the range. The steps do not use a currency.
- Age cap: Sales Order lots older than N days rank by percentile inside 1 to M, highest value first (RIGPL Settings). Newer Sales Order lots rank inside 1-20.
- The ratio "short qty / Process Sheet qty" of the old Sales Order score is removed: it made a large Process Sheet look less urgent.
- The hidden ROL multiplier for cheap items (old Items For Production and Raw Material Needed) is removed. The settings Minimum ROL Value and ROQ Months of Demand control the stock of cheap items.

### Draft Process Sheets that the cron deletes

The cron deletes a Draft Process Sheet (never a submitted one) when:
- its quantity is 0, or
- P before it is at or above ROL + ROQ (over stocked), or
- the item has dead stock.

### Reports

- Items For Production and Raw Material Needed use the same 2 columns:
  - Make/Buy: future position (stock, WIP, submitted Process Sheets (Drafts do not count, #329), PO, indent). This is the DDMRP planning priority. Only this column asks to make or buy more.
  - Push: ready stock only. It shows only when open WIP, Process Sheets or PO exist, and its qty is not more than that open qty. This is the DDMRP execution priority: finish the WIP or chase the PO.
- Pending Purchase Orders: the same level text from ready stock.
- Process Sheet Analysis, Production and Planning, Pending Orders: they show the stored priority. The shared formatter gives the shade.
- Only rows with priority 1-60 get a shade. Other rows stay white.

### Settings (RIGPL Settings)

| Field | Type | Default (in code) |
|---|---|---|
| `so_priority_age_days` | Int | 30 |
| `so_priority_age_cap` | Int | 6 |
| `priority_level_limits` | Data | `41:0.25, 46:0.5, 51:0.75, 56:1` |

Empty fields use the defaults in code, so no patch is necessary.

### DDMRP mapping (for `docs/user/reorder_level.md`)

| DDMRP | This app |
|---|---|
| Net flow position = on-hand + on-order - qualified Sales Order demand | Position P |
| Top of yellow (red + yellow zone) | ROL (lead time demand + safety stock) |
| Green zone | ROQ |
| Top of green | ROL + ROQ |
| Planning priority (net flow as % of top of green) | Make/Buy column, Process Sheet priority |
| Execution priority (on-hand against the red zone) | Push column |

Sources: IFS "About DDMRP"; Microsoft Dynamics 365 "DDMRP planning", "Buffer profile and levels", "DDMRP FAQs".

## Parts of the code

- New: `rigpl_erpnext/utils/priority_utils.py`. Pure functions for the queue, the levels and the percentile, plus batch wrappers that read the data.
- Replaced: `get_priority_for_so`, `prioritize_sales_order` (`utils/sales_utils.py`), `get_priority_for_stock_prd` (`manufacturing_rigpl/utils/manufacturing_utils.py`), `return_priority_psd` (`process_sheet.py`), `get_production_priority_for_item`, `get_qty_before_process` (`job_card_utils.py`).
- Callers: `scheduled_tasks/process_sheet_update.py` (`update_process_sheet_priority`), `scheduled_tasks/update_job_card_status.py`.
- Reports: `items_for_production`, `raw_material_needed`, `pending_purchase_orders`, and the JS of `process_sheet_analysis` and `production_and_planning_report_rigpl`.
- Shade: `public/js/report_formatter.js` (`PRIORITY_BANDS`).
- Docs: `docs/user/reorder_level.md`, new section "Priority levels".

## Tasks

- [x] `priority_utils.py`: queue, levels, percentile (pure functions) with tests.
- [x] Batch wrapper for Process Sheets; use it in `update_process_sheet_priority`.
- [x] Job Card takes the priority of its Process Sheet; use it in `update_job_card_status`.
- [x] Cron deletes the Draft Process Sheets of the list above.
- [x] Remove the old priority functions and their callers.
- [x] Settings fields in RIGPL Settings.
- [x] Reports: Items For Production, Raw Material Needed, Pending Purchase Orders.
- [x] Shades in `report_formatter.js` and the report JS files.
- [x] Docs: section "Priority levels" in `docs/user/reorder_level.md`.
- [ ] Dev replay: level counts and the example (PS1 in 1-20, PS2 in 51-55, no change at rod cutting).

## Left to the builder

- Names of the functions in `priority_utils.py`.
- How to read the WIP of each Process Sheet, if `produced_qty` is not enough.
