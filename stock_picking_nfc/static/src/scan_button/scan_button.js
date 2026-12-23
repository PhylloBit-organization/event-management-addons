/** @odoo-module **/
// Copyright 2026 Guiovany Abril
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { primeFeedback } from "../nfc";
import { NfcIcon } from "../nfc_icon/nfc_icon";
import { NfcScanDialog } from "../scan_dialog/scan_dialog";

/**
 * «Scan NFC» button of the transfer form. In the header on a computer; on a
 * phone the header buttons go into a menu, so a second copy of the widget
 * (mobile_bar="1") draws a big button that stays at the bottom of the screen.
 */
export class NfcScanButton extends Component {
    static template = "stock_picking_nfc.ScanButton";
    static components = { NfcIcon };
    static props = {
        ...standardWidgetProps,
        bar: { type: Boolean, optional: true },
    };

    setup() {
        this.dialog = useService("dialog");
    }

    async open() {
        // Sound needs a tap to start: this is the tap.
        primeFeedback();
        const record = this.props.record;
        if (!(await record.save())) {
            return;
        }
        const reload = () => record.load();
        this.dialog.add(NfcScanDialog, { pickingId: record.resId, reload }, { onClose: reload });
    }
}

export const nfcScanButton = {
    component: NfcScanButton,
    extractProps: ({ attrs }) => ({ bar: Boolean(attrs.mobile_bar) }),
};

registry.category("view_widgets").add("nfc_scan_button", nfcScanButton);
