=====================
NFC tags in transfers
=====================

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
  (without minding case, accents or double spaces).
- A damaged tag can be replaced by typing the reference in the dialog.

**Write NFC tag** (product form): writes the internal reference of the
product on the tag, shows what the tag said before, and remembers the chip.

**Table of contents**

.. contents::
   :local:

Configuration
=============

Nothing to configure in Odoo. What the phones need:

- Android with NFC, and Chrome 89 or later (Web NFC). iPhone and the
  computers cannot read or write NFC tags from a web page: there the
  dialog offers to type the reference instead.
- Odoo opened on its secure address (https://).
- The first time, Chrome asks for permission to use NFC; it must be allowed.
- Tags: NTAG213 (or similar NFC Forum type 2 tags), not locked.

Users need the **Inventory / User** group to scan and write tags.

Usage
=====

Write the tags (once per piece of equipment):

#. Give the product an internal reference, e.g. ``HIN-001``.
#. On the phone, open the product and tap **Write NFC tag**, then **Write**.
#. Hold the tag to the back of the phone until it vibrates.

Prepare a transfer:

#. Open the transfer on the phone and tap **Scan NFC**.
#. Hold the phone to the tag of each piece of equipment.
#. Answer the questions (product not in the order, more than ordered) in the
   dialog itself. The undo arrow of the last scans takes a scan back.
#. With everything scanned, tap **Validate**. With part of it, tap **Finish**
   and validate the transfer: Odoo offers the backorder.

Credits
=======

Authors
-------

- Guiovany Abril

Contributors
------------

- Guiovany Abril
