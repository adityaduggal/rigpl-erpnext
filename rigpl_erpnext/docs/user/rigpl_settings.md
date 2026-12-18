# RIGPL Settings Guide

**RIGPL Settings** has the values that control RIGPL checks and scheduled jobs. This guide is for a System Manager. Click a section to open it. There is one section for each section of the form, and one for each field in it.

## Manufacturing Settings

### Raw Material check on Job Cards: when a bypass is needed

When a Job Card that consumes Raw Material (RM) is submitted, the system checks each RM row.

- **Made** = Total Completed Qty + Total Rejected Qty.
- **Difference** = the RM Qty minus the Calculated Qty, over or under.
- **Rate** = the Valuation Rate of the RM Item.
- **Value limit** = the higher of **Min RM Excess Value** and **RM Excess %** of (Calculated Qty x Rate), but not more than **RM Max Difference Value**.

A row needs **Bypass Qty Check** in these cases:

| Case | Bypass |
|---|---|
| Nothing made, RM Qty 0 | No |
| Nothing made, RM Qty above 0 | Yes |
| Something made, RM Qty 0 | Yes |
| Calculated Qty 0, RM Qty above 0 | Yes |
| Difference above **RM Max Qty Difference %** of the Calculated Qty | Yes |
| Difference x Rate above the value limit | Yes |
| All other rows | No |

An RM with Rate 0 has no value limit. The other cases apply to it.

A Job Card that consumes RM, made something, and has no RM row cannot be submitted.

Each row needs its own tick. Only a System Manager can tick **Bypass Qty Check**. With the tick, the system shows a warning and submits the Job Card. Use it, for example, when the RM was consumed with a separate Stock Entry.

#### Examples

These examples use the limits 3,000, 5%, 20% and 25,000, and a Rate of 1,000.

| Calculated Qty | RM Qty | Difference value | Value limit | Result |
|---|---|---|---|---|
| 10 | 0 | 10,000 | 3,000 | Bypass: no RM |
| 10 | 8 | 2,000 | 3,000 | Allowed |
| 10 | 7 | 3,000 | 3,000 | Bypass: 30% |
| 100 | 95 | 5,000 | 5,000 | Allowed |
| 100 | 94 | 6,000 | 5,000 | Bypass: value |
| 100 | 106 | 6,000 | 5,000 | Bypass: value |
| 1000 | 975 | 25,000 | 25,000 | Allowed |
| 1000 | 970 | 30,000 | 25,000 | Bypass: value |

With a Rate of 100 and a Calculated Qty of 10, an RM Qty of 8 or 12 is allowed. An RM Qty of 39 needs a bypass, although its difference value is only 2,900.

The report **RM Wastage Analysis** applies the same check to submitted Job Cards. It uses the real cost of the RM from the Stock Ledger, and the limits of today.

### Future Time Mins

How many minutes in the future the **To Time** of a Job Card time log can be. The system uses it only when the overlap check applies. With `0` or empty, a To Time after the present time is not allowed.

### Check Overlap for Machines

When ticked, the time log checks apply to the Job Cards of all operations. When not ticked, they apply only to operations that have their own **Check Overlap for Machines** tick.

The checks need an Employee, a Workstation, From Time and To Time. Time logs must not overlap, and a row cannot have a Completed Qty of 0. A Job Card with **Bypass Time Logs**, and a subcontracting operation, skip these checks.

### RM Stock Age Step (Days)

A Process Sheet ranks its RM options by cost. Old stock gets a lower rate, so that it is used first. The rate gets the discount of **RM Rate Discount per Age Step** for each full step of this number of days in Average Stock Age. Empty or `0` means 100.

Example: with 100 days, stock of an average age of 250 days gets 2 discounts.

### RM Rate Discount per Age Step

The discount on the RM Valuation Rate for each age step, only to rank the RM. It does not change any stock value. The default is 5%.

Example: with 5%, 2 steps lower a rate of 1,000 to 900.

### Min RM Excess Value

The RM difference value that is always allowed by the value limit, over or under the Calculated Qty. The default is 3,000. The **RM Max Qty Difference %** still applies below this value.

### RM Excess %

The allowed RM difference value as a percent of the calculated RM value (Calculated Qty x Rate). The system uses it when it is higher than **Min RM Excess Value**. The default is 5%.

Example: a calculated value of 2,00,000 gives a value limit of 10,000.

### RM Max Qty Difference %

The largest allowed difference between the RM Qty and the Calculated Qty, as a percent of the Calculated Qty. It applies to all values. The default is 20%. It must be above 0 and not more than 100.

There is no rounding exception. With a Calculated Qty of 1, an RM Qty of 2 needs a bypass.

### RM Max Difference Value

The largest value limit. A difference value above it always needs a bypass, also on a large Job Card. The default is 25,000. It cannot be less than **Min RM Excess Value**.

Example: a calculated value of 10,00,000 with a difference of 30,000 (3%) needs a bypass.

### Auto Process Sheet Value

The scheduled job makes a Process Sheet when the Suggested Qty to Manufacture x Valuation Rate is this value or more. Below it, the job makes a Process Sheet only if the open Sales Orders need more than the stock and the production in progress. Empty means 10,000.

### Max Value Over Max Qty Allowed

A Process Sheet can be above its maximum quantity only up to this value (excess quantity x Valuation Rate). Above it, the Process Sheet needs **Bypass all Qty Checks**. The check does not apply to items with a Valuation Rate of 1 or less.

## Lead Time and Re Order Level

### How these settings work together

The guide **Lead Time and Re Order Level** explains the method. The report **Calculate ROL** shows each step for one item, with the setting that changed it. The settings act in this order:

| Step | Settings |
|---|---|
| 1. Lead time | Default Lead Time Days, Lead Time Template Weight, Max Days for a Lot in Lead Time, Max Days for a Purchase Lot, Lead Time Min % of Template, Lead Time Max % over Template |
| 2. Calculated ROL | Lead Time Spread Max %, ROL Service Levels, Big Order Limit (Deviations), ROL Customer Divisors, and the **Safety Stock** of the Item |
| 3. Calculated ROL with Settings Limits | ROL Value Percentages, ROL Qty Percentages, Max ROL Fluctuation, Minimum ROL Value |
| 4. Applied ROL | ROL Dead Band % |
| 5. Re Order Qty | ROQ Months of Demand, Minimum ROL Value, and the **Min Order Qty** of the Item |

A change of a setting changes the ROL of many items at the next quarterly run. Check the result first with the review workbook (guide **Lead Time and Re Order Level**, section Check and apply a change).

### Default Lead Time Days

**Default** 30. **Range** 1 to 365. **Suggested** the usual lead time of a new item.

The lead time of a variant whose template has Lead Time Days 0, and of an item without a template. Empty or `0` means 30.

**Effect**: only items without a template minimum use it. A higher value gives these items a higher ROL.

**Example**: a template with Lead Time Days 0 and no measured variants gives each variant 30 days.

### Lead Time Template Weight

**Default** 5. **Range** 1 to 20. **Suggested** 3 to 10.

The weight k of the template in the lead time of an item with n lots: (n x measured + k x template prior) / (n + k). Empty or `0` means 5.

- 3: for templates whose variants have very different lead times. 3 lots weigh as much as the template.
- 5: a balance.
- 10: the items stay close to the template until they have many lots.

**Effect**: a higher value pulls items with few lots closer to the template. A lower value trusts the few lots more.

**Example**: an item has 2 lots of 60 days, and the template prior is 30 days. With 5, its lead time is (2 x 60 + 5 x 30) / 7 = 39 days. With 3, it is 42 days.

### Max Days for a Lot in Lead Time

**Default** 60. **Range** 30 to 120. **Suggested** 2 x the longest normal production time.

A part of a manufactured lot counts in the lead time for at most this many days. A longer wait is a lot that waited for planning or was moved to other items. Empty or `0` means 60.

**Effect**: a lower value cuts more slow lots. A higher value keeps them and gives a higher lead time.

### Max Days for a Purchase Lot

**Default** 180. **Range** 60 to 365. **Suggested** a little more than the slowest normal supplier.

A receipt of a Purchase Order line counts in the lead time for at most this many days. Empty or `0` means 180.

**Effect**: a lower value cuts late balance receipts. A value below the real supplier time makes the lead time too short.

**Example**: a supplier delivers in 110 days. With 60, all its receipts count as 60 days and the lead time is wrong. With 180, they count as 110 days.

### Lead Time Min % of Template

**Default** 80. **Range** 50 to 100. **Suggested** 80.

No variant gets a lead time below this percentage of the Lead Time Days of its template. Empty or `0` means 80.

**Effect**: a higher value keeps the fast variants closer to the template minimum.

**Example**: a template with Lead Time Days 20 gives a minimum of 16 days.

### Lead Time Max % over Template

**Default** 50. **Range** 20 to 200. **Suggested** 50.

A manufactured variant gets a lead time of at most the Lead Time Days of its template plus this percentage. Purchased items have no maximum, because the cycle of the supplier differs from item to item. Empty or `0` means 50.

**Effect**: a lower value keeps manufactured variants close to the template.

**Example**: a template with Lead Time Days 30 allows up to 45 days.

### Lead Time Spread Max %

**Default** 50. **Range** 20 to 100. **Suggested** 50.

The ROL covers the demand of a window of the lead time L plus z x its variation sL. The extra days (z x sL) are at most this percentage of L. Empty or `0` means 50.

**Effect**: a lower value gives a shorter window and a lower ROL for items with a few very late lots. A higher value protects more against late lots.

**Example**: L is 26 days, sL is 30 days and z is 1.645. Without the limit the window is 26 + 49 = 75 days. With 50%, the window is 26 + 13 = 39 days.

### ROL Calculation

**Default** `12,18,24,30,36`. Periods in months, separated by commas.

The ROL does not use them. The website sales rank uses the shortest period.

### Minimum ROL Value

**Default** 10,000. **Range** 1,000 to 50,000. **Suggested** the value below which you make or buy only to order.

A ROL whose value (ROL x Valuation Rate) is not above this amount becomes 0, for items with a Valuation Rate. It also sets the smallest ROQ: this value / Valuation Rate. **ROL Value Percentages** must have a pair with this value.

**Effect**: a higher value removes the ROL of more cheap or slow items.

**Example**: with 5,000, an item of rate 100 needs a ROL above 50.

### Max ROL Fluctuation

**Default** 1,00,000. **Range** 50,000 to 5,00,000.

The largest change in the value of a ROL in one quarterly run. No pair of **ROL Value Percentages** can give a larger change at its own value.

**Effect**: a lower value makes big ROLs move more slowly.

**Example**: an existing ROL worth 8,00,000 may change by 10% (80,000). With a Max ROL Fluctuation of 50,000, it may change by only 6.25%.

### ROL Value Percentages

**Default** `500000:10, 100000:20, 50000:30, 25000:50, 10000:75, 5000:100`. Pairs of `value:percent`. **Range** of each percent 0 to 100.

The ROL of an item with a Valuation Rate can change in one run by the percent of the pair with the largest value that is not above its existing ROL value. Below all values, the change is 100%.

**Effect**: lower percents make the ROL move more slowly. Expensive ROLs move slowest.

**Example**: ROL 480 at rate 1,700 has a value of 8,16,000. The pair 500000:10 applies, so the new ROL must be from 432 to 528, even if the calculated ROL is 2,875. It moves by up to 10% in each quarter.

### ROL Qty Percentages

**Default** `1000:10, 500:20, 100:30, 50:50, 25:75, 1:100, 0:10`. Pairs of `quantity:percent`.

The same limit as **ROL Value Percentages**, by quantity, for items without a Valuation Rate. Pairs for the quantities `0` and `1` are needed. For an existing ROL of 0, the percent of the pair `0` is the largest new ROL.

### ROL Service Levels

**Default** `AX:97, AY:95, AZ:93, BX:95, BY:93, BZ:90, CX:92, CY:90, CZ:85`. **Range** of each value 80 to 99.5.

The chance, in %, that the stock covers the demand until a new lot arrives. Each pair is an ABC class (value of the demand) and an XYZ class (pattern: X smooth, Y erratic or intermittent, Z lumpy). A missing pair uses 90%.

An Item with a **Safety Stock** does not use its service level: its ROL is the demand in the lead time plus that Safety Stock.

**Effect**: the safety stock grows fast near 100%. The factor z is 1.28 at 90%, 1.64 at 95%, 1.88 at 97% and 2.33 at 99%.

**Example**: from 95% to 97%, the safety stock of a smooth item grows by 14%.

### Big Order Limit (Deviations)

**Default** 3. **Range** 2 to 5. **Suggested** 3.

An order or consumption line above the median plus this many robust deviations (1.4826 x MAD) counts only up to that limit. Empty or `0` means 3.

**Effect**: a lower value cuts more big lines and gives a lower ROL. A higher value keeps more of the big lines.

**Example**: lines of 10, 12, 8, 10, 11, 9 and 500 have the median 10 and MAD 1. With 3, the limit is 10 + 3 x 1.48 = 14.4, so the line of 500 counts as 14.4.

### ROL Dead Band %

**Default** 10. **Range** 0 to 30.

The ROL does not change when the new ROL is within this percentage of the existing ROL. Empty or `0` means 10.

**Effect**: a higher value gives fewer small changes each quarter.

**Example**: with 10, an existing ROL of 50 stays when the new ROL is from 46 to 54.

### ROL Customer Divisors

**Default** `1:0, 2:2, 3:1.5`. Pairs of `customers:divisor`. **Range** of a divisor: 0, or 1 and more.

The order demand of a sales item with this number of customers in 12 months is divided by the divisor, so that the stock does not go dead when a customer stops buying. `0` leaves the orders out: the item gets a ROL only from its consumption. An item with more customers uses all its orders.

**Effect**: a higher divisor gives a lower ROL to items with few customers.

**Example**: an item with 26 orders from 2 customers and 55,000 pieces counts 27,500 pieces.

### ROQ Months of Demand

**Default** `A:1, B:2, C:4`. Pairs of `ABC class:months`. **Range** 0.5 to 12.

The Re Order Qty (ROQ) of an item is its demand of this number of months. A missing class uses its default.

**Effect**: a lower number gives smaller and more frequent lots, with less money in stock. A higher number gives fewer setups and orders.

**Example**: an A item with a demand of 974 a month gets the ROQ 1,000. With `A:2`, it gets 2,000.

## Priority Settings

These settings set the priority of Process Sheets and Job Cards (#323). A low number is more urgent. The levels and their colors are in the Re Order Level guide > Priority levels.

### Priority Level Limits

**Default** `41:0.25, 46:0.5, 51:0.75, 56:1`. Pairs of `priority:share`.

A Process Sheet whose stock position is below share x ROL gets this first priority. The next 4 numbers go by value, so the most valuable sheet in the level is first.

**Effect**: a higher share puts more items in an urgent level.

**Example**: with the default, an item below 0.25 x ROL gets a priority from 41 to 45 (`2 Critical`). An item below 0.5 x ROL gets 46 to 50 (`3 Urgent`).

### SO Priority Age Days

**Default** `30`.

Sales Orders older than this number of days rank by value from 1 to the SO Priority Age Cap. Newer Sales Orders rank from 1 to 20.

**Effect**: a lower number moves old orders up sooner.

### SO Priority Age Cap

**Default** `6`. **Range** 1 to 20.

The lowest priority that an old Sales Order can get (see SO Priority Age Days).

**Example**: with the default, a Sales Order older than 30 days always gets a priority from 1 to 6, even when its value is small.

## Customer Rating Settings

### Years to Consider

The number of past years of sales that the Customer Rating uses. If empty, the rating job uses 5 years, and the sales rating for payment terms uses 2 years.

### Minimum First Order

The Age Factor of a customer starts at the first submitted Sales Order with a Net Total above this value. Empty means 10,000.

### Minimum Orders Per Month

When above `0`, one tenth of this number is subtracted from the rating points of a customer. A customer with no Sales Order in the period always gets 0 points.

### Rating Divisor

The Customer Rating is the total rating points divided by this number, with a maximum of 100. Empty or `0` means 1.

### Default Payment Terms for Zero Sales Rating

The Payment Terms Template for:

- a customer with a sales rating of 0 and no payment terms, on save;
- the credit check of a customer with no payment terms;
- the scheduled job that moves customers with a Customer Rating of 0 to these terms.

### Base Annual Sales

The annual sales that give a customer the full Sales Factor. The system does not use it when **Base Annual Sales from Company Sales** is ticked. Empty means 1,00,000.

### Base Annual Sales from Company Sales

When ticked, the base annual sales come from the company sales: the Net Total of the submitted Sales Invoices of the period, for one year, multiplied by **Base Annual Sales % of Company Sales**.

### Base Annual Sales % of Company Sales

The percent of the annual company sales that a customer must buy to get the full Sales Factor. It is needed when **Base Annual Sales from Company Sales** is ticked.

### Sales Weightage

The weight of the Sales Factor in the rating points. The Sales Factor is the annual sales of the customer as a percent of the base annual sales, with a maximum of 100. The 3 weightages must total 100.

### Payment Weightage

The weight of the Payment Factor in the rating points. The Payment Factor comes from the average number of days that the customer takes to pay.

### Age Weightage

The weight of the Age Factor in the rating points. The Age Factor is the time since the first order (see **Minimum First Order**) as a percent of the rating period, with a maximum of 100.

## Website Settings

### Website Stock Cap

A stock quantity above this number shows as the **Website Stock Cap Label**. The website never shows the real quantity above the cap. Stock shows only when **E Commerce Settings > Show Stock Availability** is on. Empty means 100.

### Website Route Max Length

The maximum number of characters in a website route. The system cuts a template name to fit. A change applies on the next save of an Item Group. Empty means 75.

### Website Stock Cap Label

The text for stock above the cap. `{cap}` is replaced with the cap. Empty means `{cap}+`.

### Website Zero Stock Label

The text for an item with no stock. Empty means `On request`.

### Website Route Max Depth

The maximum number of Item Groups in a category route. **Item Group > Include in URL** selects the groups. Empty means 2.

### Website Route Max Item Code Length

The number of characters of the longest variant item code. A template name in a route is cut, so that the routes of its variants also fit. A change applies on the next save of an Item Group. Empty or `0` means 12.

### Website Route Min Template Slug

A category route must leave at least this number of characters for a template name. A save of an Item Group with a longer route stops. Empty or `0` means 30.

### Website Sales Rank Months

The website sales rank uses the shortest period of **ROL Calculation**. When that field has no number, it uses this number of months. Empty or `0` means 12.

### Website Max Category Weightage

The largest **Weightage** that the sales rank writes on an Item Group. The category with the most revenue shows first. Empty or `0` means 1000.

### Website Usage Purposes

The Stock Entry purposes that count as usage, one on each line. Usage orders the products that have the same revenue. Empty means `Material Issue`, `Repack`, `Manufacture` and `Material Consumption for Manufacture`.

### Turnstile Site Key

The public key of Cloudflare Turnstile. The contact form on `/contact-us` shows the Turnstile check when this field and **Turnstile Secret Key** both have a value. Empty means the form has no check and only the hidden field and the limit of 5 forms from one address in each hour keep bots out. Set up Turnstile as follows:

1. Sign in to the Cloudflare dashboard (a free account is enough, and the website does not need to be on Cloudflare). Open **Turnstile** and click **Add widget**.
2. Enter a name, for example `rigpl contact form`. Under **Hostname Management** add `www.rigpl.com`. To test on the dev site, add its host name too (for example `dev.rigpl.com` or `localhost`).
3. Select the widget mode **Managed** and click **Create**.
4. Copy the **Site Key** into this field and the **Secret Key** into **Turnstile Secret Key**. Save RIGPL Settings.
5. Open `/contact-us` in a private window. The Turnstile check shows above the **Save** button. Submit the form. A new Lead appears in the Lead list and the page goes to the catalog after 3 seconds.

To test without a real widget, use the test keys of Cloudflare. The site key `1x00000000000000000000AA` with the secret key `1x0000000000000000000000000000000AA` always passes. The site key `2x00000000000000000000AB` with the secret key `2x0000000000000000000000000000000AA` always fails, and the form shows "Please confirm that you are not a robot." Put the real keys back before you go live.

If Cloudflare cannot be reached, the form still saves the Lead and writes an **Error Log** with the title `Contact Form Turnstile`.

### Turnstile Secret Key

The private key of the same widget. The server sends it to Cloudflare with the token of each form. The field is a password field: the page shows it as stars and the database keeps it encrypted. Do not send it by email or write it in an issue. To change the keys, make a new widget in Cloudflare and replace both fields.

### The contact form on /contact-us

`/contact-us` is the only contact page. `/contact` goes to it. The form asks for the name, organization, email, mobile number, country, city, designation and the requirement. The system does the rest:

- The territory is `India` for India, the Territory with the name of the country when there is one, and `Exports` for any other country. The sales team sets the region later.
- A designation that is not in the Designation list is not added to it. The text goes to the end of the requirement, as `Designation: ...`.
- A visitor whose email is already on a Customer Contact or a Lead does not make a second Lead. The message is added to the timeline of that Customer or Lead as an **Automated Message**.
- The mobile number is checked for the country that the visitor selects. The visitor sees a plain message for a wrong email or number.
- A Lead that cannot be saved writes an **Error Log** with the title `Contact Form Lead` and the form data. The visitor sees the sales email address.
- When you make a Lead field mandatory (**Customize Form** or a Custom Field), the desk warns if the contact form does not ask for it. Add a value for the field to `WEB_LEAD_DEFAULTS` in `website_rigpl/contact_lead.py`, or the test `test_every_mandatory_lead_field_has_a_value` fails.

### Variant Sort Order

This is not a field of RIGPL Settings. The variant table of a template product sorts by each column that differs between variants, in the order of the **Variant Attributes** table of the template Item. Move a row up to sort by that attribute first. Numbers sort by value, and empty values are last. A visitor can click a column heading to sort in the other direction.

## Shipping

### Unpublish Days After Delivery

A tracking page is unpublished this number of days after delivery. Empty means 7.

### Published Ctrack Days

A tracking page is unpublished this number of days after its creation, also when the shipment is not delivered. Empty means 90.

### Auto Close Days

An open tracking older than this is polled one more time, then closed as **Closed - No Update**. Empty means 150.

### Max Track Days (API)

Trackings of carriers with an API, older than this, are not polled. Empty means 150.

### Max Track Days (Shipway)

Shipway trackings older than this are not polled. Empty means 60.

### Poll Every (Hours)

The system polls an open tracking when its last update is older than this. Empty means 6.

### Poll Every With Webhooks (Hours)

The same, for accounts with webhooks. Empty means 24.

### Shipway Push Max Days

The system sends an AWB to Shipway only in this number of days. Empty means 20.

### Sales Invoice Table for Carriers

The Sales Invoice table that carriers get as the customs lines: **Item Synopsis** or **Items**. Empty means Item Synopsis.

## HR Settings

### Loan Deduction Component

The Salary Component of a new loan (an Employee Advance that is repaid from the salary). Empty means **Loan Deduction**.

### Department Approvers

On save of a Department, the system copies the Leave Approvers to the other approver tables that the option makes the same. Empty means **Leave, Expense and Shift Same**.
