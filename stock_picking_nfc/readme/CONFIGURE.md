Nothing to configure in Odoo. What the phones need:

- Android with NFC, and Chrome 89 or later (Web NFC). iPhone and the
  computers cannot read or write NFC tags from a web page: there the
  dialog offers to type the reference instead.
- Odoo opened on its secure address (https://).
- The first time, Chrome asks for permission to use NFC; it must be
  allowed. If it was refused: the lock next to the address › Permissions ›
  NFC › Allow.
- Tags: NTAG213 (or similar NFC Forum type 2 tags), not locked.

Users need the **Inventory / User** group to scan and write tags.
