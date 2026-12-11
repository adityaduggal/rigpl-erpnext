# How to use a Process Sheet

A Process Sheet is the production order for 1 item. It holds the operations, the raw material (RM) and the work in progress (WIP) items from a BOM Template. When you submit it, the system makes the Job Cards.

To make or change a BOM Template, see **Help > BOM Template Guide** on the BOM Template form.

## 1. Make a Process Sheet

1. Enter the **Production Item**.
   - For a variant item (made for stock), the Sales Order is optional.
   - For a made to order item (not a variant), enter the **Sales Order** and the Sales Order line. The item attributes come from the **Made to Order Item Attributes** of that line. If they are not submitted, the save stops and tells you to fill and submit them.
2. Save. The system:
   - selects the BOM Template (see section 2);
   - copies the operations and the warehouses of the template;
   - calculates the quantity (see section 3);
   - lists the RM and the WIP items (see sections 4 and 5).
3. Check the RM rows. Keep only the RM that you will use.
4. Submit.

Only 1 draft Process Sheet is allowed for each item (or for each item and Sales Order line).

## 2. BOM Template

- The system selects the first active template that matches the item. **Total Applicable BOM Templates** shows how many templates match.
- To use a different template, click **Select BOM Template Manually**. The list shows only the templates that match the item. You can search by the name, the title or the remarks.
- To see why a template does not match, click **Help > BOM Template Match** (or **Why not other templates?** in the Select dialog). It lists each template of the item's Base Material and Tool Type and the rule that it fails.
- If the selected template is disabled, the save selects the first active template and shows a message. You cannot submit with a disabled template.

## 3. Quantity

- **Without a Sales Order:** the quantity is the **Suggested Qty to Manufacture**. It is the Re Order Qty of the item when its stock and open documents are below the Re Order Level, else 0. **Minimum Qty to Manufacture** brings the stock up to the Re Order Level.
- **With a Sales Order:** the quantity is the pending quantity of the Sales Order line.
- To enter a different quantity, tick **Update Qty Manually**. The system shows the calculated quantity as a message.
- The quantity cannot be more than **Maximum Qty to Manufacture** (Re Order Level + Re Order Qty, less the stock and the open documents), unless the extra value is less than the limit in RIGPL Settings.
- An item with stock in Dead Stock cannot go into production.
- **Bypass all Qty Checks** stops these checks. Use it only with approval.

## 4. Select the RM

The RM table lists all RM items that pass the RM rules of the template.

- **Calculated Qty** is the RM quantity for the Process Sheet quantity, from the template formula. It is in the stock UOM of the RM: Nos for rods and pieces, Kg for RM by weight. It is rounded up to a whole number.
- **RM Cost** = Calculated Qty × Valuation Rate of the RM item.
- **Age Adjusted Rate** = Valuation Rate less a discount for old stock. For each full **100 days** of **Average Stock Age**, the rate is **5%** less. For example, a rate of 100 at 1000 days of age is 50. The rate is never less than 0. The 100 days and the 5% are in **RIGPL Settings > Manufacturing Settings** (RM Stock Age Step and RM Rate Discount per Age Step).
- **Adjusted RM Cost** = Calculated Qty × Age Adjusted Rate.
- The rows are sorted by Adjusted RM Cost. **Rank 1 is at the top.** RM with no valuation rate is at the bottom. Thus old stock moves up, but an old RM that costs much more stays lower.
- RM rows with the same Adjusted RM Cost are sorted by size, in the same order as on the website. For a Round tool, this is d1_mm, then l1_mm. RM with no valuation rate is also sorted by size.
- The table shows only the **available** RM: the free stock in the RM warehouse covers the whole Calculated Qty. Free stock is the Qty Available less the qty that submitted Process Sheets still have to consume. Tick **Show Unavailable RM** to see only the other RM: no stock, or stock for only a part of the Calculated Qty. The two lists are never mixed. When you tick or untick the box, the table is cleared and filled again at the next save.
- The RM table is filled at the first save of a new Process Sheet. The rows are ranked again each time you open a draft, because the stock age and the cost change each day.
- Click a row to see more: Valuation Rate, Age Adjusted Rate, Projected Qty, Current Projected Qty, **Oldest Stock Age** and **Average Stock Age** (in days) of the RM in the source warehouse.
- Delete the rows that you will not use. On submit, the number of rows must be the **No of RM Items** of the template (usually 1).

How to select:

1. Use the first row. It has enough stock for the Calculated Qty and the lowest Adjusted RM Cost.
2. You can use an RM lower in the list. The submit is not stopped. The system looks at the RM that have free stock (full or part of the qty) in **all** the BOM Templates that match the item. It shows the message **Best RM Not Selected** only when one of them costs less than your RM by more than **Min RM Excess Value** (RIGPL Settings, 3000 now). A part-stock RM can save only on the part that it covers. The message is a table with the BOM Template, the RM, the free stock, the Qty to Consume, the Adjusted RM Cost, the % of the qty it covers and the value difference. The system adds the same table as a comment. The Process Sheet keeps its template: the message only suggests. The section **RM Cost Audit** shows the **Best RM Item**, and **Best RM Bypassed** is ticked. These are kept for audit.
3. An RM that submitted Process Sheets already reserve is not a better RM, because its free stock is less.

## 5. WIP items

- The **Item Manufactured** table lists the WIP items that the template makes from the selected RM.
- The WIP items are sorted by size, in the same order as on the website (for a Round tool, d1_mm, then l1_mm).
- To get the WIP items again, clear the table and save.
- **Allow Zero ROL for WIP** also lists WIP items with no re-order level.

## 6. Submit and Job Cards

On submit:

- The system checks the RM rows (see section 4) and the quantity (it cannot be 0).
- It makes 1 Job Card for each open operation, if no open Job Card for the same item and operation exists. When a Job Card exists, the system updates its total quantity.

After submit:

- The status of the Process Sheet and of each operation changes when the Job Cards are completed: Submitted, In Progress, Completed, Short Closed.
- **Create New Job Card** on an operation row makes a Job Card for the pending quantity.
- **Stop Operation** on an operation row stops that operation and deletes its draft Job Cards.
- **Stop** stops the whole Process Sheet and deletes its draft Job Cards. **UnStop** starts it again and makes the missing Job Cards.
- Every 30 minutes, the manufacturing pipeline:
  1. makes the new Process Sheets;
  2. joins the transfer operations;
  3. cleans up the Job Cards;
  4. updates the Job Card status;
  5. updates the Process Sheet priority.

### RM check on the Job Card

- **Calculated Qty** of an RM row is the template formula for the completed + rejected qty, rounded up. The formula already counts the pieces of each RM, so a planned cut-off (120 mm pieces from a 150 mm rod) is not waste.
- **RM Excess Qty** and **RM Excess Value**: the RM used above the Calculated Qty, and its value.
- **Allowed RM Excess** = the higher of **Min RM Excess Value** (default 5,000) and **RM Excess %** (default 5%) of the value of the RM used. Both are in RIGPL Settings > Manufacturing Settings. Examples: RM worth 20,000 → 5,000; worth 1,000,000 → 50,000.
- The submit stops only when the excess value is more than the allowed excess. Then a manager ticks **Bypass Qty Check** on the RM row. Using less RM than calculated does not stop the submit.
- Reports:
  - **RM Wastage Analysis**: the excess of each Job Card, or by BOM Template, FG item or RM item, with the real RM cost. Use it to find where RM is lost and to set the 2 limits.
  - **RM Cost of Items Made**: the real RM cost per piece of the items made in 2 periods, grouped by FG attributes (for example HSS Punches in 2025 against 2026).
- On submit of a Process Sheet, a message (not an error) shows when 2 or more matched BOM Templates do the same work, with the merged rule. When the templates differ only by an operation (for example Coating), the message gives the Operation Condition to add, for example "Coating: only when Special Treatment Not In None". Give it to the person who maintains the templates.

## 7. Troubleshooting

| Message | What to do |
|---|---|
| No BOM Template Found | No active template matches the item. Check the item attributes, or ask for a template (BOM Template Guide). |
| ... seems like a Special Item hence Sales Order is Mandatory | Enter the Sales Order and the Sales Order line. |
| Special Item Attributes not Submitted | Open the Made to Order Item Attributes in the message, fill them and submit. Then save again. |
| NO Raw Material Found | The draft is saved with a blank RM table. To get the RM, change the Show Unavailable RM box, change the RM warehouse, or select another template. Then save again. |
| There are N Qty in Dead Stock | Use the dead stock first, or ask for Bypass all Qty Checks. |
| Max Qty Allowed to Manufacture = N | Reduce the quantity, or ask for Bypass all Qty Checks. |
| No of Allowed RM Items = N but Selected RM = M | Delete the RM rows that you will not use. Keep N rows. |
| Raw Material Consumption is Required | The template uses RM. Keep the RM rows. If the RM is not in stock, check Show Unavailable RM, save, keep the RM, submit and order it. |
| Not Allowed to Submit Quantity Equal to ZERO | Enter a quantity, or do not submit. |
| Another Process Sheet with Same Item in Draft | Open the draft in the message and use it, or delete it. |
| RM used above the Calculated Qty | The excess value is more than the allowed excess. Check the RM qty. If the use is right, ask a manager to tick Bypass Qty Check. |
| These BOM Templates Can Merge | Not an error. Tell the person who maintains the BOM Templates. |
| BOM Template ... is disabled | The save selected another template. Check the new RM and WIP rows and save again. |
| Best RM Not Selected | Not an error. The submitted RM costs more than rank 1. If this was a mistake, cancel and amend the Process Sheet, and keep the rank 1 RM. |
