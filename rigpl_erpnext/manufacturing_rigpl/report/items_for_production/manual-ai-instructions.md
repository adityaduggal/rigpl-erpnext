# Items For Production: manual AI instructions

Written by the user. The agent reads this file before it changes this report, and follows it over any other note. The agent does not edit it.

## Purpose of the report
Shows what production and purchase must act on. On load it lists only items where a Sales Order
needs a Process Sheet (or PO) that does not exist yet, so the user can submit it at once.

## Rows on load (no Base Material filter)
An item is listed when its open Sales Order qty is more than its supply:
supply = stock + WIP + planned qty of SUBMITTED Process Sheets
         + qty of open SUBMITTED Purchase Orders + qty of open SUBMITTED indents (Material Requests).
Only submitted documents count. A Draft Process Sheet, Purchase Order or indent is not supply.
An item with open PO or indent qty that covers the SO is safe: it is not listed on load.
Example: SO 1000, stock + WIP 900, no sheet, no PO -> listed.
         SO 1000, stock + WIP 900, submitted sheet of 1000 -> not listed.
         SO 1000, stock 0, submitted PO of 1000 -> not listed.
         SO 4000, finished stock 9337 (HR1XRE007Z4) -> not listed.
Never listed on load: an item with no open Sales Order, or an item whose supply covers the SO.

## Rows with a Base Material filter
All items of that Base Material. The on-load items of that material come first.

## Sort order
1. The on-load items (rule above), inside the filter.
2. Then the other items. Both groups use the standard sort: item attributes (Base Material,
   Brand, Quality, Special Treatment ...) in the order of the templates.

## Do not
Do not count a Draft Process Sheet as supply. Do not list covered Sales Order items on load.
