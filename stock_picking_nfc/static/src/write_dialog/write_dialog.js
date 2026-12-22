/** @odoo-module **/
// Copyright 2026 Guiovany Abril
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, onWillStart, onWillUnmount, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { feedback, keepScreenOn, nfcSupported, nfcWriteErrorText, writeTag } from "../nfc";
import { NfcIcon } from "../nfc_icon/nfc_icon";

/**
 * «Write NFC tag» on a product: writes its internal reference on the tag, so
 * the tag is found without spelling mistakes, and remembers the chip.
 * Several tags can be written in a row (one per piece of equipment).
 */
export class NfcWriteDialog extends Component {
    static template = "stock_picking_nfc.WriteDialog";
    static components = { Dialog, NfcIcon };
    static props = {
        resModel: String,
        resId: Number,
        close: Function,
    };

    setup() {
        this.orm = useService("orm");
        this.supported = nfcSupported();
        this.controller = null;
        this.wakeLock = null;
        this.state = useState({
            info: null,
            phase: "idle", // idle, waiting, written, failed
            previous: "",
            error: "",
            written: 0,
            serial: "",
            count: 0,
        });
        onWillStart(async () => {
            this.state.info = await this.orm.call(this.props.resModel, "nfc_write_info", [
                [this.props.resId],
            ]);
        });
        onWillUnmount(() => {
            this.controller?.abort();
            this.wakeLock?.release?.().catch(() => {});
        });
    }

    get title() {
        return _t("Write NFC tag");
    }

    get info() {
        return this.state.info;
    }

    get canWrite() {
        return this.supported && this.info && !this.info.problem;
    }

    get previousText() {
        const previous = this.state.previous;
        if (!previous || previous === this.info.code) {
            return "";
        }
        return _t("Before it read “%s”.", previous);
    }

    get chipText() {
        const { serial, count } = this.state;
        if (!serial) {
            return "";
        }
        if (count === 1) {
            return _t("Its chip is %s: this is the first tag of this product.", serial);
        }
        return _t("Its chip is %s: this product now has %s tags.", serial, count);
    }

    async write() {
        if (!this.canWrite || this.state.phase === "waiting") {
            return;
        }
        const info = this.info;
        const controller = new AbortController();
        this.controller = controller;
        Object.assign(this.state, { phase: "waiting", error: "", previous: "", serial: "" });
        if (!this.wakeLock) {
            // Not awaited: NFC must start while the tap still counts as a tap.
            keepScreenOn().then((lock) => (this.wakeLock = lock));
        }
        try {
            const tag = await writeTag(info.code, controller.signal);
            const result = await this.orm.call("product.product", "nfc_register_tag", [
                [info.product_id],
                tag.serial,
                info.code,
                tag.previous,
            ]);
            info.summary = result.summary;
            this.state.serial = result.serial || "";
            this.state.count = result.count || 0;
            this.state.previous = tag.previous;
            this.state.written++;
            this.state.phase = "written";
            feedback("done");
        } catch (error) {
            const text = nfcWriteErrorText(error);
            if (!text) {
                // Stopped by the person.
                this.state.phase = "idle";
                return;
            }
            this.state.error = text;
            this.state.phase = "failed";
            feedback("error");
        } finally {
            controller.abort();
            if (this.controller === controller) {
                this.controller = null;
            }
        }
    }

    cancel() {
        this.controller?.abort();
    }
}
