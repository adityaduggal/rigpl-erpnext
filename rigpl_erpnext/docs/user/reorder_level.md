# Lead Time and Re Order Level

The **Lead Time Days** of an item is the time to make or buy a new lot. The **Re Order Level (ROL)** is the stock level at which the system asks to make or buy more. The ROL of a sales item uses its lead time, so the system calculates the lead time first.

Two jobs set these values. Both run every quarter, on 1 January, April, July and October at 3:15 AM:

- `auto_calculate_lead_times` sets the Lead Time Days.
- `auto_reorder` sets the ROL.

The reports below show the same calculation. Open this guide from each of them with **Lead Time and ROL Help**:

- **Item Lead Times**: the lead time of each item and each step of its calculation.
- **Calculate ROL**: the ROL of one item.
- **Calculate ROL Multiple Items**: the ROL of many items.
- **Items For Production**, **Raw Material Needed**, **Pending Purchase Orders** and **Item Report RIGPL**: they use the ROL and the lead time.

## Check and apply a change

A change of a rule can change the lead time or the ROL of thousands of items. Check the result in one workbook before it is saved:

1. Run the dry run. It saves nothing. It writes `lead_time_rol_review.xlsx` in the site folder.

   ```
   bench --site <site> execute rigpl_erpnext.rigpl_erpnext.scheduled_tasks.auto_reorder.execute --kwargs '{"dry_run": 1}'
   ```

2. Open the workbook. Read the sheet **Instructions**.
3. In the sheet **Items**, delete the row of each item whose change you do not approve. Keep the file name and the place.
4. Apply the remaining rows:

   ```
   bench --site <site> execute rigpl_erpnext.rigpl_erpnext.scheduled_tasks.auto_reorder.execute --kwargs '{"apply_preview": 1}'
   ```

The sheet **Items** has all items, the highest existing ROL value (ROL x valuation rate) first. Its main columns are:

- **Existing Lead Time**, **Existing ROL** and **Existing ROQ**: the values of the item now.
- **Calculated Lead Time**: the lead time that the apply step saves.
- **Calculated ROL** and **Calculated ROQ**: the result of the method below, without any limit of RIGPL Settings. They use the Calculated Lead Time.
- **Applied ROL** and **Applied ROQ**: the values that the apply step saves, after the limits of RIGPL Settings (see Limits on a change).
- **ROL Basis** and the lead time columns: the steps of the calculation.

The apply step saves the lead times first, then the ROL and ROQ. It changes only the values that differ from the existing ones. It skips an item whose value changed after the dry run, and prints the skipped items.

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

Each Purchase Order line is a lot. Its days run from the creation of the first version of the Purchase Order to the date of the Purchase Receipt that brings the received qty to 90%. The lead time is the mean of the lots. A lot counts for at most **Max Days for a Lot in Lead Time**.

The **Item Lead Times** report with **Detail** shows each Purchase Order line.

### Months of data

The system uses the last 12 months when the item has 5 or more lots in them: 5 job cards of the first and of the last operation, or 5 Purchase Order lines. Else it uses the last 24 months. There is no fixed number of transactions, because items differ.

### Template range and shrinkage

The **Lead Time Days** of a template is the minimum lead time of its variants. When it is 0, the **Default Lead Time Days** of RIGPL Settings (30 if empty) is used.

The system calculates a **template prior** and a **template max** from the variants of the template that have a real flow time:

1. It sorts them by ROL value (ROL x valuation rate), the most used first.
2. It takes the top 20%, and at least 5 items.
3. The prior is the median lead time of these items. The max is their 90th percentile.

A template with fewer than 5 such variants has no max. Its prior is its minimum.

The lead time of an item is its measured lead time pulled toward the prior:

> lead time = (n x measured + k x prior) / (n + k)

- n is the number of lots of the item.
- k is the **Lead Time Template Weight** of RIGPL Settings (5 if empty).

An item with many lots keeps nearly its own value. An item with 1 or 2 lots stays near the prior, so one slow lot does not give it a long lead time. This is shrinkage, as in empirical Bayes estimation.

Then two limits apply:

- No item goes below 90% of the template minimum. For a minimum of 10 days, an item can go down to 9 days.
- No item goes above the template max.

An item without data gets the prior. The **Source** column of the report shows which rule gave the value: Measured, Template, Bulk Entry, Raised to Minimum or Cut to Template Max.

### Lead time variation

The ROL also uses the variation of the lead time. It is (P90 - P50) / 1.28 of the flow times of the item, which is the standard deviation for normal data. An item without real data uses the median variation of the top variants of its template.

## Re Order Level of sales items

ROL is a **quantity**: the stock that covers the demand until a new lot arrives, at the service level of the item.

### Order class and months of data

The system counts the submitted Sales Orders and the customers of the last 12 months:

| Class | Orders in 12 months | Months of data |
|---|---|---|
| Fast | 53 or more | 6 |
| Regular | 13 or more | 12 |
| Occasional | 4 or more | 24 |
| Rare | all other items | none |

An item with orders from 1 or 2 customers needs at least 13 orders in 12 months to be in a class.

A Rare item gets ROL 0 at once. You make or buy it when a customer orders it. A Rare item keeps a ROL only when it is converted into other items regularly (next section).

### Demand: orders and conversions

The demand is the Sales Order lines in the months of data.

Conversions are added. A conversion is a **Repack** Stock Entry line that takes the item out of a Finished Stock or Work In Progress warehouse without a target warehouse, for example to make a coated item from it. This is dependent demand: the sales of the other item cause it. Material Issue, Dead Stock and Recoverable Stock lines are not demand.

Conversions count when the item has more than 3 conversion Stock Entries in the last 6 months, or more than 6 in the last 12 months. They come from the last 12 months.

The orders and the conversions form one demand series. The system calculates one demand and one safety stock from it. Two separate safety stocks would add up to more than the variation of the total demand.

### Big orders

One very big order must not raise the ROL. The system calculates a limit for the order lines and a separate limit for the conversion lines, because a conversion lot is often much bigger than an order. A line above its limit counts only up to it:

> limit = median + m x 1.4826 x MAD

- MAD is the median absolute deviation of the line qtys from their median. 1.4826 x MAD is a robust standard deviation, which one big line does not change.
- m is the **Big Order Limit (Deviations)** of RIGPL Settings (3 if empty).
- When the MAD is 0, 1.2533 x the mean absolute deviation is used (Iglewicz and Hoaglin).

This is called winsorizing.

### Demand pattern

The system adds the demand of each week. Two numbers give the pattern:

- **ADI**: the number of weeks divided by the number of weeks with demand.
- **CV²**: the squared coefficient of variation of the weeks with demand.

| Pattern | ADI | CV² | Class |
|---|---|---|---|
| Smooth | below 1.32 | below 0.49 | X |
| Erratic | below 1.32 | 0.49 or more | Y |
| Intermittent | 1.32 or more | below 0.49 | Y |
| Lumpy | 1.32 or more | 0.49 or more | Z |

The cut-off values come from Syntetos, Boylan and Croston (2005).

### Service level

The service level is the share of lead times without a stock-out. It depends on two classes:

- **ABC**: the value of the demand of the item in 12 months (Sales Orders plus conversions, at the valuation rate). The items with the top 80% of the value of all sales items are A, the next 15% are B and the rest are C.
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

The **Basis** column of the reports shows each step, for example: `Fast (148 Orders from 46 Customers in 12 months) + Conversion, Erratic AY 95%, Normal, LT 26 days, 6 months Data`.

### Limits on a change

The new ROL is not saved as it is:

- **ROL Dead Band %** (10 if empty): a change smaller than this percentage keeps the existing ROL. Small changes each quarter do not help.
- **ROL Qty Percentages**, **ROL Value Percentages** and **Max ROL Fluctuation**: the largest change allowed in one run, by the existing qty and value. A big change takes more than one quarter.
- **Minimum ROL Value**: when ROL x valuation rate is below this value, the ROL is 0.

A Rare item goes to ROL 0 at once. These limits do not apply to it.

## Items that are not sold

Items that are not sales items get their ROL from their purchases or consumption in the periods of **ROL Calculation** in RIGPL Settings. This method did not change.

## Further reading

- Little's law: <https://en.wikipedia.org/wiki/Little%27s_law>
- Cumulative flow diagram: <https://en.wikipedia.org/wiki/Cumulative_flow_diagram>
- Shrinkage: <https://en.wikipedia.org/wiki/Shrinkage_(statistics)>
- Empirical Bayes method: <https://en.wikipedia.org/wiki/Empirical_Bayes_method>
- Censored data and the Kaplan-Meier estimator (lots not finished at the end of the months of data): <https://en.wikipedia.org/wiki/Kaplan%E2%80%93Meier_estimator>
- Percentile: <https://en.wikipedia.org/wiki/Percentile>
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
