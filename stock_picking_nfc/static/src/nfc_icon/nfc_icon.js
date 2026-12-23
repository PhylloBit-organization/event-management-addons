/** @odoo-module **/
// Copyright 2026 Guiovany Abril
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component } from "@odoo/owl";

/** The contactless waves used on every NFC button and in the dialogs. */
export class NfcIcon extends Component {
    static template = "stock_picking_nfc.NfcIcon";
    static props = { cls: { type: String, optional: true } };
}
