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

## Weight in another unit

The report **Item Weight Check** has the filter **Weight in**. Choose a Mass UOM (Gram, Milligram,
Kg, Microgram, ...). The system converts the weights with the UOM Conversion Factor table. It also
converts through the hub of the category: Gram to Milligram needs no row, because Kg to Gram and
Kg to Milligram exist. A unit with no row to the others (for example Picogram) needs one row, for
example Kg to Picogram 1000000000000000. The error % does not change.

The variant dialog uses the same table for inch to mm.
