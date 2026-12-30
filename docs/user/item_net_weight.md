[Docs index](../index.md) <!-- docs-index -->

# Item net weight

The scrap mass balance (#334) needs the net weight of each item. A template holds a formula. Each
variant gets a Calculated Weight from it. You enter the actual weight by hand on a few sample items
and tune the formula with the report.

## Fields

- **Template, Net Weight Formula**: the net weight of a variant in the Weight UOM of the template.
  The formula is optional.
- **Template, Weight UOM, Sales UOM, Purchase UOM**: required on each template.
- **Variant, Calculated Weight**: read only. The system sets it from the formula of the template.
- **Variant, Actual Weight** (the standard field Weight Per Unit): you enter it after you weigh a sample.

## Write a formula

Use the numeric attributes of the template as variables, and write the density in the formula.
Example, HSS Square Tool Bit, result in grams:

    d1_mm * l1_mm * 8 / 1000

For a tapered section use the angle functions. HSS Parting Tool Form E (DIN 4964, ISO 5421) has a
3 degree taper on each side. Thickness d1_mm, width w1_mm, length l1_mm, result in grams:

    round((d1_mm - w1_mm * tan(radians(3))) * w1_mm * l1_mm * 8.14 / 1000)

The functions are int, float, round, ceiling, min, max, abs, tan, sin, cos, radians (degrees to
radians), sqrt and the constant pi. Angles are in radians.

The system refuses a formula that uses a name which is not an attribute of the template.
A change of the formula or the Weight UOM updates all variants in the background.
Use the button **Actions > Recalculate Weights** to run it again.

## Items stocked in weight

An item that is stocked in a Mass UOM (Kg, Gram, ...) needs no weight, because its stock quantity is
its weight. Its Calculated Weight stays empty.

## Tune a formula

Open the report **Item Weight Check**. It shows the variants that have an Actual Weight, the
Calculated Weight and the error %. Change the constants of the formula until the error is small.

## UOM Category

Each UOM has a UOM Category (its dimension, as in UN/CEFACT Recommendation 20 and UCUM): Mass,
Length, Area, Volume, Time, Count and so on.

- A UOM that has no category takes the category of its rows in the UOM Conversion Factor table.
  The standard Mass rows (Kg to Gram, Kg to Milligram, ...) already carry the category.
- A UOM Conversion Factor needs a category, and both UOMs must belong to it. On the form, choose
  the category first: From UOM and To UOM then list only the UOMs of that category.
- A new Item, or a changed UOM field of an Item, needs UOMs that have a category.
- For counted units (Nos, Pair, Set) create the category Count.
- The button **Fill UOM Categories** on a UOM Conversion Factor gives all UOMs without a category the
  category of their conversion rows, for every category in one click. The button **Fill UOMs of this
  Category** on a UOM Category does the same for that category only. A message shows the UOM count of
  each category before and after, and the UOMs filled. It also lists the UOMs for you to set by hand:
  those with rows in several categories, and those with no conversion row. For those, set the
  category on the UOM, or add a conversion row with a category.

## Weight in another unit

The report **Item Weight Check** has the filter **Weight in**. Choose a Mass UOM (Gram, Milligram,
Kg, Microgram, ...). The system converts the weights with the UOM Conversion Factor table. It also
converts through the hub of the category: Gram to Milligram needs no row, because Kg to Gram and
Kg to Milligram exist. A unit with no row to the others (for example Picogram) needs one row, for
example Kg to Picogram 1000000000000000. The error % does not change.

The variant dialog uses the same table for inch to mm.


## Mandatory fields on the Item (#355)

Every save of an Item checks these. An old Item without the data cannot be saved until someone
fills it in. Crons and backend writes do not run the checks.

**Weight** (a stock item that is not stocked in a Mass UOM)
- A template needs the **Net Weight Formula**.
- An Item that is not a variant needs **Weight Per Unit** and **Weight UOM**. A variant takes its
  weight from the template.
- **Weight UOM** is mandatory when Weight Per Unit is above 0, and it is a Mass UOM.
- An Item of the item group **Scrap** is a stock item with the Stock UOM Kg.

**UOM**
- **Sales UOM** is mandatory when **Is Sales Item** is on. **Purchase UOM** is mandatory when
  **Is Purchase Item** is on.
- A Sales UOM or Purchase UOM that differs from the Stock UOM needs a conversion: a UOM Conversion
  Factor, or a row in the UOM Conversion Detail table of the Item (of its template for a variant).

**HSN**
- **Customs Tariff Number** is mandatory when Is Sales Item is on. It has 6 or more digits and it
  exists in the GST HSN Code master.
- **HSN/SAC** is read-only. The save sets it to the Customs Tariff Number. The daily job
  `check_wrong_variants` fills it on the existing Items and logs the tariffs that are not in the
  GST HSN Code master.
