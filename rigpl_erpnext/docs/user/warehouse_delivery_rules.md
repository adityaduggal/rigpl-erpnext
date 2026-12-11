# How to set the Delivery Rules of a Warehouse

## 1. What the Delivery Rule does

The Delivery Rule of a Warehouse tells which items a document can ship from it. The system checks the rule when you **submit**:

- a Delivery Note;
- a Sales Invoice with **Update Stock** ticked;
- a Pick List for **Delivery**.

A row that ships from a Warehouse that does not allow the item stops the submit. The message lists each row and the reason.

## 2. The 3 Delivery Rules

| Delivery Rule | Meaning |
|---|---|
| Always | Any item can ship from this Warehouse. |
| Item Rule | Only the items that pass the **Delivery Rules** table (or the made to order check) can ship. |
| Never | No item can ship from this Warehouse. |

- A blank Delivery Rule takes **Always** for the Warehouse Types Finished Stock and Dead Stock, and **Never** for all other types. The save of the Warehouse writes the value.
- A disabled Warehouse and a group Warehouse never ship.

## 3. Rules table (Item Rule)

The table is the same table as the rules of a BOM Template (Item Variant Restrictions). It checks the attributes of the item.

- **Item Number** is the number of the rule. Leave it blank for rule 1.
- **Rows of the same Item Number work together**:
  - Rows of the same attribute are OR.
  - Rows of different attributes are AND.
- **Different Item Numbers are OR.** The item ships when it passes any 1 rule.
- Enter the attribute and the Allowed Values. To allow more than 1 value, enter 1 value on each line.
- A numeric rule, Value Source and Rename Field are not allowed here. The save stops them.

### Example: RM-BGH

The Warehouse ships raw material only.

| Item Number | Attribute | Allowed Values |
|---|---|---|
| 1 | Is RM | Yes |

### Example: FG-BGH

The Warehouse ships Carbide Round Tool Bits, and the items that are made to order.

| Item Number | Attribute | Allowed Values |
|---|---|---|
| 1 | Base Material | Carbide |
| 1 | Tool Type | Round Tool Bits |

Tick **Deliver Made to Order Items** for the items that are made to order, for example CSP items that stay in FG-BGH after a Process Sheet.

The Carbide Round Tool Bit passes rule 1. A made to order item passes the tick. Any other item is refused.

## 4. Deliver Made to Order Items

- It is an Item field (**Made to Order**), not an attribute, so it is a tick on the Warehouse and not a row.
- The tick only opens the Warehouse. A made to order item still needs a submitted Process Sheet and completed Job Cards for the Delivery Note row.

## 5. Bypass

**Bypass Made to Order Check** on a Delivery Note (permission level 2) skips the Delivery Rule. The stock check stays: the system does not allow negative stock, so a Delivery Note ships only the stock that the Warehouse has.

## 6. Checklist before you save

- [ ] The Warehouse Type is correct.
- [ ] Delivery Rule is Always, Item Rule or Never as you need.
- [ ] Item Rule has at least 1 row, or the made to order tick.
- [ ] Each attribute value is spelled as in the item (for example `Round Tool Bits`).
- [ ] A Delivery Note for 1 item of each kind that must ship submits. An item that must not ship is refused.
