/** @odoo-module **/
// Copyright 2026 Guiovany Abril
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { primeFeedback } from "../nfc";
import { NfcIcon } from "../nfc_icon/nfc_icon";
import { NfcWriteDialog } from "../write_dialog/write_dialog";

/** «Write NFC tag» button of the product form (template or variant). */
export class NfcWriteButton extends Component {
    static template = "stock_picking_nfc.WriteButton";
    static components = { NfcIcon };
    static props = { ...standardWidgetProps };

    setup() {
        this.dialog = useService("dialog");
    }

    async open() {
        primeFeedback();
        const record = this.props.record;
        if (!(await record.save())) {
            return;
        }
        this.dialog.add(
            NfcWriteDialog,
            { resModel: record.resModel, resId: record.resId },
            { onClose: () => record.load() }
        );
    }
}

export const nfcWriteButton = { component: NfcWriteButton };

registry.category("view_widgets").add("nfc_write_button", nfcWriteButton);
