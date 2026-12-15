# Lead Time and Re Order Level

The **Lead Time Days** of an item is the time to make or buy a new lot. The **Re Order Level (ROL)** is the stock level at which the system asks to make or buy more. The ROL uses the lead time, so the system calculates the lead time first.

The job `auto_reorder` runs every quarter, on 1 January, April, July and October at 3:15 AM. For each item it saves the new Lead Time Days first, then the new ROL. The ROL changes stay within the limits of RIGPL Settings (see Limits on a change), so a big change takes more than one quarter. To make a big change at once, use the review workbook (next section).

An item can be a sales item, a purchase item and a manufactured item at the same time:

- Its lead time comes from its Process Job Cards or its Purchase Orders. An item that is both manufactured and purchased uses the source that brought in more qty per month.
- Its ROL comes from its Sales Orders plus its consumption when **Is Sales Item** is on. Else it comes from its consumption or its receipts, never both (see Re Order Level of items that are not sold).

The reports below show the same calculation. Open this guide from each of them with **Lead Time and ROL Help**:

- **Item Lead Times**: the lead time of each item and each step of its calculation.
- **Calculate ROL**: the ROL of one item, with each step of its calculation and the setting that changed it: lead time, demand, pattern and service level, formula, settings limits and ROQ.
- **Calculate ROL Multiple Items**: the ROL of many items.
- **Items For Production**, **Raw Material Needed**, **Pending Purchase Orders** and **Item Report RIGPL**: they use the ROL and the ROQ (see When to order and how much).

## Check and apply a change

A change of a rule can change the lead time or the ROL of thousands of items. Use the workbook to check the result before it is saved, or to make a bigger change than the quarterly job allows:

1. Run the dry run. It saves nothing. It writes `lead_time_rol_review.xlsx` in the site folder.

   ```
   bench --site <site> execute rigpl_erpnext.rigpl_erpnext.scheduled_tasks.auto_reorder.execute --kwargs '{"dry_run": 1}'
   ```

2. Open the workbook. Read the sheet **Instructions**.
3. In the sheet **Items**, delete the row of each item whose change you do not approve.
4. For a bigger change than the limits allow, type the value you want in **Applied ROL**, for example the **Calculated ROL**. You can also type a lead time in **Calculated Lead Time**. Keep the file name and the place.
5. Apply the remaining rows:

   ```
   bench --site <site> execute rigpl_erpnext.rigpl_erpnext.scheduled_tasks.auto_reorder.execute --kwargs '{"apply_preview": 1}'
   ```

The sheet **Items** has all items, the highest existing ROL value (ROL x valuation rate) first. Its main columns are:

- **Existing Lead Time**, **Existing ROL** and **Existing ROQ**: the values of the item now.
- **Calculated Lead Time**: the lead time that the apply step saves.
- **Calculated ROL** and **Calculated ROQ**: the result of the method below, without any limit of RIGPL Settings. The ROL uses the Calculated Lead Time.
- **Calculated ROL with Settings Limits**: the Calculated ROL after the change limits and the Minimum ROL Value of RIGPL Settings (see Limits on a change).
- **Applied ROL** and **Applied ROQ**: the values that the apply step saves. The Applied ROL is the Calculated ROL with Settings Limits, or the Existing ROL when the change is within the ROL Dead Band %.
- **ROL Basis** and the lead time columns: the steps of the calculation.

The apply step saves the lead times first, then the Applied ROL and the Applied ROQ as they are in the workbook. It changes only the values that differ from the existing ones. It skips an item whose value changed after the dry run, and prints the skipped items.

## Lead time

### Manufactured items: flow time

The lead time of a manufactured item is its **flow time**: the time a piece takes from the start of production to the end.

- The start is the first operation of the latest Process Sheet of the item, for example Bandsaw Cutting. The Process Sheet date is not the start, because a Process Sheet can wait for weeks before work starts.
- The end is the last operation that counts in the lead time, for example Finished Grinding. An operation with **Don't Consider in Lead Time** (Operation or BOM Template) does not count. Marking and Hardness Testing have it.

The system reads the Process Job Cards of the item for both operations. It adds the qty of each operation by date, which gives two cumulative curves. It then finds the date when each curve reaches 1%, 2% and so on up to 100% of its own total. The days between the two dates at the same percentage are the flow time of that part of the qty. The lead time is the mean of the 100 values. This is the horizontal distance between the curves of a cumulative flow diagram. By Little's law it is the average time in production.

The system compares percentages, not quantities. Some pieces leave production for other items (for example coating or EC500), or are rejected. They make the end curve lower, but its percentages still match the start curve.

A part of the qty counts for at most **Max Days for a Lot in Lead Time** (60 by default). A longer wait is a lot that waited for planning.

The time from the last counted operation to the last operation (for example Marking) is the **gap**. Each item uses the median gap of its template, because pieces that leave for other items before Marking make the gap of one item wrong.

**Bulk entry**: when the flow time of an item is 2 days or less, its job cards were entered together. The flow time is not real, and the item gets the lead time of its template.

The **Item Lead Times** report with **Detail** shows the start and end dates at each 10% of the qty.

### Purchased items

Each Purchase Order line is a lot. Each Purchase Receipt of the line counts with its own days and qty: the days run from the creation of the first version of the Purchase Order to the receipt. A line received in 3 Purchase Receipts gives 3 values. The lead time is the mean of all values, weighted by the qty received: a sample of 1 piece received in 2 days does not pull down the lead time of a lot of 400 pieces. A receipt counts for at most **Max Days for a Purchase Lot** (180 by default).

### Items that are both manufactured and purchased

The system measures both the Process Job Cards and the Purchase Orders of the item. It uses the one with more qty per month in its months of data: the way most of the stock comes in. The **Lead Time Based On** column shows which one.

The **Item Lead Times** report with **Detail** shows each Purchase Order line.

### Months of data

The system uses the last 12 months when the item has 5 or more lots in them: 5 job cards of the first and of the last operation, or 5 Purchase Order lines. Else it uses the last 24 months. There is no fixed number of transactions, because items differ.

### Template range and shrinkage

The **Lead Time Days** of a template is the minimum lead time of its variants. When it is 0, the **Default Lead Time Days** of RIGPL Settings (30 if empty) is used.

The system calculates a **template prior** from the variants of the template that have a real flow time:

1. It sorts them by ROL value (ROL x valuation rate), the most used first.
2. It takes the top 20%, and at least 5 items.
3. The prior is the median lead time of these items.

A template with fewer than 5 such variants has its minimum as its prior.

The lead time of an item is its measured lead time pulled toward the prior:

> lead time = (n x measured + k x prior) / (n + k)

- n is the number of lots of the item.
- k is the **Lead Time Template Weight** of RIGPL Settings (5 if empty).

An item with many lots keeps nearly its own value. An item with 1 or 2 lots stays near the prior, so one slow lot does not give it a long lead time. This is shrinkage, as in empirical Bayes estimation.

Then two limits apply:

- No item goes below **Lead Time Min % of Template** (80 by default) of the template minimum. For a minimum of 10 days, an item can go down to 8 days.
- No manufactured item goes above the template minimum plus **Lead Time Max % over Template** (50 by default). For a minimum of 30 days, an item can go up to 45 days. This is the **template max**.
- A purchased item has no template max. The production cycle of the supplier differs from item to item in the same template.

An item without data gets the prior. The **Source** column of the report shows which rule gave the value: Measured, Template, Bulk Entry, Raised to Minimum or Cut to Template Max.

### Lead time variation

The ROL also uses the variation of the lead time. It is (P90 - P50) / 1.28 of the flow times of the item, which is the standard deviation for normal data. An item without real data uses the median variation of the top variants of its template.

A few very late lots give a big variation. So the extra days of the ROL window (z x variation) are at most **Lead Time Spread Max %** (50 by default) of the lead time. For a lead time of 26 days, the window is at most 39 days.

## Re Order Level

ROL is a **quantity**: the stock that covers the demand until a new lot arrives, at the service level of the item.

### Order class and months of data

The system counts the submitted Sales Orders, their customers and the consumption entries of the last 12 months. The demand is the Sales Order, not the Delivery Note or the Sales Invoice: a delivery waits for stock, so it shows when the stock was there, not when the customer asked.

| Class | Orders, or consumption entries, in 12 months | Months of data |
|---|---|---|
| Fast | 53 or more | 6 |
| Regular | 13 or more | 12 |
| Occasional | 4 or more | 24 |
| Rare | all other items | none |

An item with orders from 1 or 2 customers needs at least 13 orders in 12 months to be in a class. When the consumption entries give a more frequent class than the orders, the item uses that class.

Few customers are a risk: when one customer stops buying, the stock goes dead. So the order demand of an item with few customers in 12 months is divided by the **ROL Customer Divisors** of RIGPL Settings. The default `1:0, 2:2, 3:1.5` means:

- 1 customer: the orders are not used. The item gets a ROL only from its consumption.
- 2 customers: the order demand is divided by 2.
- 3 customers: the order demand is divided by 1.5.
- 4 or more customers: all the order demand is used.

A Rare item gets ROL 0 at once. You make or buy it when a customer orders it.

### Demand: orders and consumption

The demand is the Sales Order lines in the months of data, plus the **consumption** of the item.

Consumption is each Stock Entry line that takes the item out of a warehouse without a target warehouse, of any purpose (Repack or Material Issue). For example, a 4x100 round 1X is used to make a 3x100 punch 1X. This is dependent demand: the sales of the other item cause it. Lines out of a Dead Stock or Recoverable Stock warehouse are scrap or rejects, and are not demand.

The orders and the consumption form one demand series. The system calculates one demand and one safety stock from it. Two separate safety stocks would add up to more than the variation of the total demand.

### Big orders

One very big order must not raise the ROL. The system calculates a limit for the order lines and a separate limit for the consumption lines, because a consumption lot is often much bigger than an order. A line above its limit counts only up to it:

> limit = median + m x 1.4826 x MAD

- MAD is the median absolute deviation of the line qtys from their median. 1.4826 x MAD is a robust standard deviation, which one big line does not change.
- m is the **Big Order Limit (Deviations)** of RIGPL Settings (3 if empty).
- When the MAD is 0, 1.2533 x the mean absolute deviation is used (Iglewicz and Hoaglin).

This is called winsorizing.

### Demand pattern

The pattern comes from one source only, the one that gives the class of the item:

| Item | Source of the pattern |
|---|---|
| Sold | the Sales Orders, or the consumption when it gives a more frequent class |
| Not sold | the consumption, or the receipts when there are more of them |

For example, an item has steady orders each week and a few big consumption lots. Its pattern comes from the orders, so it is Smooth. The quantity of the ROL still uses the orders and the consumption together.

The system adds the demand of each bucket of days. Two numbers give the pattern:

- **ADI**: the number of buckets divided by the number of buckets with demand.
- **CV²**: the squared coefficient of variation of the buckets with demand.

A bucket is as long as the lead time of the item, but at least 7 days and at most a sixth of the days of data (at least 6 buckets). The ROL covers one lead time, so the pattern is judged on the same period. An item with a lead time of 100 days and 12 months of data has buckets of 60 days. With an equal bulk issue each month, every bucket has demand: it is Smooth, not Intermittent. With weekly buckets it would show demand in only 1 week of 4.

| Pattern | ADI | CV² | Class |
|---|---|---|---|
| Smooth | below 1.32 | below 0.49 | X |
| Erratic | below 1.32 | 0.49 or more | Y |
| Intermittent | 1.32 or more | below 0.49 | Y |
| Lumpy | 1.32 or more | 0.49 or more | Z |

The cut-off values come from Syntetos, Boylan and Croston (2005).

### Service level

The service level is the share of lead times without a stock-out. It depends on two classes:

- **ABC**: the value of the demand of the item in 12 months (Sales Orders plus consumption, at the valuation rate). The items with the top 80% of the value of all sales items are A, the next 15% are B and the rest are C.
- **XYZ**: the demand pattern.

**ROL Service Levels** of RIGPL Settings gives the % for each pair. The default is `AX:97, AY:95, AZ:93, BX:95, BY:93, BZ:90, CX:92, CY:90, CZ:85`. A missing pair uses 90%.

### ROL formula

L is the Lead Time Days of the item, d is the average daily demand, sd is the standard deviation of the daily demand and sL is the lead time variation. z is the normal quantile of the service level, for example 1.65 for 95%.

**Smooth demand** uses the normal formula. It adds the variation of the demand and of the lead time:

> ROL = d x L + z x √(L x sd² + d² x sL²)

**Erratic, intermittent and lumpy demand** is not normal, so the system uses the real demand:

1. It sets a window of L + z x sL days.
2. It adds the demand of every window of that length in the months of data, one window for each start day.
3. The ROL is the service level quantile of these sums. For 95%, 95% of the windows had less demand.

When the months of data are shorter than 2 windows, the normal formula is used.

**Lumpy demand has a floor.** A few big orders give most of the demand, so most windows have little or none. The quantile of the windows can then be below the average demand in the lead time, and the safety part would be negative. For lumpy demand the ROL is never below d x L. For example, an item sells 1,476 in 12 days on average, but 55% of its windows have 100 or less. Its ROL of the formula is 1,476, and the safety part is 0.

**Safety Stock of the Item**: the ROL is the demand in the lead time plus a safety part. The formulas above calculate the safety part. When the Item has a **Safety Stock**, the system uses it as the safety part instead:

> ROL = d x L + Safety Stock

For example, an item sells 10 a day with a lead time of 20 days. With a Safety Stock of 80, its ROL is 200 + 80 = 280, whatever its pattern and service level. An Item without a Safety Stock uses the formula. The basis then shows `Item Safety Stock 80` in place of the method.

**Suggested Safety Stock**: the orders of a sales item can be steady while its orders and consumption together are not. The Calculate ROL report then shows a Safety Stock in bold, with its value. It is the safety part for the pattern of all the demand, at the default service levels (not the ones of RIGPL Settings, which can be too low for a safety part). Nothing is saved: enter it on the Item if you agree. An Item that has a Safety Stock gets no suggestion.

The **Basis** column of the reports shows each step, for example: `Fast (148 Orders from 46 Customers, 30 Consumptions in 12 months), Erratic AY 95%, Normal, LT 26 days, 6 months Data`.


### Limits on a change

The new ROL is not saved as it is:

- **ROL Dead Band %** (10 if empty): a change smaller than this percentage keeps the existing ROL. Small changes each quarter do not help.
- **ROL Qty Percentages**, **ROL Value Percentages** and **Max ROL Fluctuation**: the largest change allowed in one run, by the existing qty and value. A big change takes more than one quarter.
- **Minimum ROL Value**: when ROL x valuation rate is below this value, the ROL is 0.

A Rare item goes to ROL 0 at once. These limits do not apply to it.

### Re Order Qty

The ROL says when to order. The **Re Order Qty (ROQ)** says how much. The ROQ does not use the lead time, which is in the ROL already:

1. **Demand**: demand per day x 30 x **ROQ Months of Demand** of the ABC class (RIGPL Settings, A 1, B 2 and C 4 months). Order costly items often, so that less money is in stock.
2. **Smallest value**: the ROQ is worth at least the **Minimum ROL Value**.
3. **Rounded up**: to 200 above 1,000, to 100 above 500, to 50 above 100, else to 10.
4. **Min Order Qty** of the Item: rounded up to a multiple of it. For a Min Order Qty of 400 and 1,000 after step 3, the ROQ is 1,200.

For example, an A item sells 32.5 a day, so 975 a month. Its ROQ is 1,000, also when its ROL is 3,400 because of a lead time of 107 days. More than 1 Purchase Order is then open at a time.

An item without a ROL has no ROQ. An item with a ROL but without demand (a ROL set by hand) uses its ROL in step 1. The quarterly job saves the ROQ with the ROL, also when only the ROQ changes. When you save an Item, its ROQ becomes a multiple of the Min Order Qty.

### When to order and how much

All reports and the Process Sheet use one rule:

> position = stock (finished, dead, WIP, raw material) + PO + indent + planned - Sales Orders - reserved for production

When the position is below the ROL, the suggested quantity is the larger of the ROQ and ROL - position. At or above the ROL, it is 0.

For example, the ROL is 3,400 and the ROQ is 1,000. At a position of 3,500, order nothing. At 3,300, order 1,000. At 2,000, order 1,400.

An item without a ROL is made or bought only for its orders.

- **Process Sheet**: the **Minimum Qty** brings the position up to the ROL. The **Suggested Qty** is the quantity above. The **Maximum Qty** brings the position up to ROL + ROQ.

### Priority levels

One helper (`rigpl_erpnext/utils/priority_utils.py`, #323) gives the level of an item and the priority of each Process Sheet and Job Card. A low number is more urgent.

| Level | Position | Priority | Shade in reports |
|---|---|---|---|
| `1 Order for SO` | below 0, with open Sales Orders | 1-20 | red, deep to light |
| `1 For Production` | below 0, no open Sales Order (another Process Sheet needs the item) | 21-40 | purple |
| `2 Critical` | below 0.25 x ROL | 41-45 | yellow, deepest |
| `3 Urgent` | below 0.5 x ROL | 46-50 | yellow |
| `4 Order Now` | below 0.75 x ROL | 51-55 | yellow, light |
| `5 Order` | below the ROL | 56-60 | yellow, lightest |
| `6 Plan` | below ROL + ROQ / 2 | 70 | white |
| `7 OK` | up to ROL + ROQ | 80 | white |
| `8 Over Stocked` | above ROL + ROQ | 85 | white |
| (blank) | no ROL and no order | 91 | white |
| `Dead Stock` | the item has dead stock | 91 | white |

The limits of levels 2 to 5 are in **RIGPL Settings > Priority Settings > Priority Level Limits**. The shades come from the same helper (`get_priority_color`, #331), so every report uses the same colors.

#### Process Sheets and Job Cards

The Process Sheets of an item make one queue. The oldest supply covers the most urgent need first:

1. Ready stock, PO and indent.
2. WIP of submitted Process Sheets, oldest first.
3. The planned qty of submitted Process Sheets, oldest first.
4. Draft Process Sheets, oldest first.

Each Process Sheet gets the level of the position before it. Inside a level, the priority comes from the value, by percentile against the other open sheets in the same level:

- Sales Orders: the value of the Sales Order qty that the sheet covers x the days since the Sales Order date. A Sales Order older than **SO Priority Age Days** ranks inside 1 to **SO Priority Age Cap**.
- Other levels: the value of the qty that the sheet adds up to the end of its level (qty x valuation rate).

A Job Card gets the priority of its Process Sheet. A made to order Process Sheet without an open Sales Order line keeps 999: the Job Card job checks it again.

The hourly job deletes a Draft Process Sheet when its qty is 0, when the position before it is at or above ROL + ROQ, or when the item has dead stock. It never deletes a submitted Process Sheet.

Example: an item has a Sales Order of 6, no stock, a ROL of 42 and a ROQ of 40. Process Sheet 1 (35, submitted) starts at -6: it covers the Sales Order and gets 1-20. Process Sheet 2 (40, Draft) starts at 35 - 6 = 29, which is 0.69 x ROL: it gets `4 Order Now`, 51-55. At rod cutting, the planned qty of sheet 1 goes to WIP. The position stays the same, so the priorities do not change.

#### Reports

**Items For Production** and **Raw Material Needed** show 2 levels for each item:

- **Make or Buy** uses the position with the submitted Process Sheets. A Draft Process Sheet is not in PLAN and does not count. Only this column asks to make or buy more. Its qty is the suggested quantity.
- **Push** uses only the ready stock: finished and dead stock, and raw material stock for a Raw Material item. It shows only for levels 1 to 5, when open WIP, Process Sheets, PO or indents exist. Its qty is not more than that open supply: finish the WIP or chase the PO.

**Pending Purchase Orders**: the urgency is the level of the ready stock, without the open orders, so it says which PO to chase. Min Qty brings the stock up to the ROL.

Only levels with priority 1 to 60 get a shade. Other rows stay white. In **Items For Production** the whole row has the shade of Make Pri and the Push cell has the shade of Push Pri. Below the data the report has a collapsible explanation of each column and of the settings that change it.

#### Industry standard (DDMRP)

The levels follow Demand Driven MRP (DDMRP):

| DDMRP | This app |
|---|---|
| Net flow position = on-hand + on-order - qualified Sales Order demand | Position |
| Top of yellow (red + yellow zone) | ROL (lead time demand + safety stock) |
| Green zone | ROQ |
| Top of green | ROL + ROQ |
| Planning priority (net flow as % of top of green) | Make or Buy, Process Sheet priority |
| Execution priority (on-hand against the red zone) | Push |

In DDMRP, blue is over stock. Thus this app uses purple, not blue, for `1 For Production`.

### Re Order Level of items that are not sold

An item that is not a sales item, for example a raw material, uses the same method with a different demand:

1. The demand is its **consumption**, as for a sales item.
2. An item with more receipts (Purchase Receipts or Invoices) than consumption entries in 12 months uses its **receipts** instead. These are items issued without Stock Entries. Receipts and consumption are never added: they are the same stock coming in and going out. For example, an item with 1 Purchase Order of 500 kg and 12 consumption entries of 1,000 kg in all uses the consumption.
3. The number of these entries in 12 months gives the class, as the number of orders does for a sales item: Fast 53 or more, Regular 13 or more, Occasional 4 or more. An item with fewer is Rare and gets no ROL. One entry never gives a ROL.
4. Big entries are capped as big orders are. The pattern, the service level and the formula are the same.

The basis shows the source, for example: `Regular (32 Consumptions in 12 months), Intermittent AY 95%, Empirical 126 days, LT 113 days, 12 months Data`.

## Further reading

- Little's law: <https://en.wikipedia.org/wiki/Little%27s_law>
- Cumulative flow diagram: <https://en.wikipedia.org/wiki/Cumulative_flow_diagram>
- Shrinkage: <https://en.wikipedia.org/wiki/Shrinkage_(statistics)>
- Empirical Bayes method: <https://en.wikipedia.org/wiki/Empirical_Bayes_method>
- Censored data and the Kaplan-Meier estimator (lots not finished at the end of the months of data): <https://en.wikipedia.org/wiki/Kaplan%E2%80%93Meier_estimator>
- Percentile: <https://en.wikipedia.org/wiki/Percentile>
- About DDMRP (IFS): <https://docs.ifs.com/ifsclouddocs/24r2/Planning/AboutDDMRP.htm>
- DDMRP planning (Microsoft): <https://learn.microsoft.com/en-us/dynamics365/supply-chain/master-planning/planning-optimization/ddmrp-planning>
- DDMRP buffer profile and levels (Microsoft): <https://learn.microsoft.com/en-us/dynamics365/supply-chain/master-planning/planning-optimization/ddmrp-buffer-profile-and-levels>
- Median absolute deviation: <https://en.wikipedia.org/wiki/Median_absolute_deviation>
- Winsorizing: <https://en.wikipedia.org/wiki/Winsorizing>
- Detection of outliers, Iglewicz and Hoaglin (NIST handbook): <https://www.itl.nist.gov/div898/handbook/eda/section3/eda35h.htm>
- Syntetos, Boylan and Croston (2005), On the categorization of demand patterns: <https://doi.org/10.1057/palgrave.jors.2601841>
- Croston (1972), Forecasting and stock control for intermittent demands: <https://doi.org/10.1057/jors.1972.50>
- Material requirements planning (dependent demand): <https://en.wikipedia.org/wiki/Material_requirements_planning>
- ABC analysis: <https://en.wikipedia.org/wiki/ABC_analysis>
- Service level: <https://en.wikipedia.org/wiki/Service_level>
- Reorder point: <https://en.wikipedia.org/wiki/Reorder_point>
- Safety stock: <https://en.wikipedia.org/wiki/Safety_stock>
- Empirical distribution function: <https://en.wikipedia.org/wiki/Empirical_distribution_function>
