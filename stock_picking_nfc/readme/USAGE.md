Write the tags (once per piece of equipment):

1. Give the product an internal reference, e.g. `HIN-001`.
2. On the phone, open the product and tap **Write NFC tag** (on a phone it
   is in the actions menu of the form), then **Write**.
3. Hold the tag to the back of the phone until it vibrates. The dialog says
   what the tag said before; **Write another tag** writes the next piece.

Every tag written is listed in Inventory › Products › NFC tags (also from the
**NFC tags** button of the product): product, text, chip serial number, date
and author. All the tags of one product hold the same reference; the serial
number of the chip tells the pieces apart. A broken or lost tag is
**Retired** there: it no longer counts in transfers. Write a new tag for the
piece; writing a retired tag again from Odoo restores it.

Chairs, tables and anything that goes by the pile: set **Count with NFC** to
**In bulk** in the product. One tag is enough for the whole pile: each scan asks
how many, with what is missing already typed, and the same tag can be scanned
again to add more. A quantity can also be typed beside a reference written by
hand.

Inventory › Products › **NFC board** shows which equipment has its tag, which
one lacks it, what is counted in bulk and what has been scanned lately. A
product opens a side panel to write, retire or restore its tags.

Prepare a transfer:

1. Open the transfer on the phone and tap **Scan NFC**.
2. Hold the phone to the tag of each piece of equipment. Each one gives a
   banner, a vibration and a sound, and its line moves forward.
3. Answer the questions (product not in the order, more than ordered) in
   the dialog itself. The undo arrow of the last scans takes a scan back.
4. With everything scanned, tap **Validate**. With part of it, tap
   **Finish** and validate the transfer: Odoo offers the backorder for what
   was not scanned.

To test without a phone, open the dialog on a computer and type the
references; in debug mode a second field takes a chip serial number, to try
the duplicates.
