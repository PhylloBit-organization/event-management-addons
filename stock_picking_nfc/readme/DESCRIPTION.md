Count the equipment of a transfer by holding an Android phone to the NFC
tag stuck on each piece, and write those tags from Odoo.

**Scan NFC** (transfer form, and a big button at the bottom on phones):

- Transfer from an order (or with any source document): each tag counts one
  unit as picked, up to the demand. More units than ordered, or a product
  that is not in the order, are only added after a question.
- Transfer made by hand: each tag adds its product, or one more unit of it.
- Each scan gives a coloured banner, a vibration and a sound; the dialog
  shows every line with its progress, the last scans with an undo button,
  and **Validate** once everything is scanned.
- The same tag (same chip serial number) is not counted twice in a
  transfer. Done and cancelled transfers cannot be scanned.
- The tag is looked up by internal reference first, then by the serial
  number of a tag written from Odoo, then by the exact product name
  (without minding case, accents or double spaces), so the tags already
  written by hand with the product name keep working.
- A damaged tag can be replaced by typing the reference in the dialog.

**Write NFC tag** (product form): writes the internal reference of the
product on the tag, shows what the tag said before, and remembers the chip,
so the tag still finds the product if its reference changes later.

Every scan is recorded (who, when, what was read and what it changed) and
can be seen from the **NFC scans** button of the transfer.
