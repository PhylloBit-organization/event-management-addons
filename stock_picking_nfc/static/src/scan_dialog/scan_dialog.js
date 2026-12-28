/** @odoo-module **/
// Copyright 2026 Guiovany Abril
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import {
    Component,
    onMounted,
    onWillStart,
    onWillUnmount,
    useEffect,
    useRef,
    useState,
} from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import {
    feedback,
    keepScreenOn,
    NfcListener,
    nfcErrorText,
    nfcPermission,
    nfcSupported,
} from "../nfc";
import { NfcIcon } from "../nfc_icon/nfc_icon";

// Only the last result: the history is in «Last scans», and the dialog keeps
// its height on a laptop.
const FEED_SIZE = 1;
// The same tag still near the phone is read again: ignore it for a moment.
const SAME_TAG_MS = 2500;
const KIND = { ok: "ok", undone: "info", duplicate: "warn", error: "error" };

/**
 * «Scan NFC» on a transfer: listens to the tags of the equipment and counts
 * each one on the server, which answers with the new state of the transfer.
 * Questions (product not in the order, more than ordered) are answered in
 * the dialog itself, and once everything is scanned it validates.
 */
export class NfcScanDialog extends Component {
    static template = "stock_picking_nfc.ScanDialog";
    static components = { Dialog, NfcIcon };
    static props = {
        pickingId: Number,
        reload: { type: Function, optional: true },
        close: Function,
    };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.supported = nfcSupported();
        this.state = useState({
            picking: null,
            mode: this.supported ? "starting" : "off",
            error: "",
            feed: [],
            pending: null,
            busy: false,
            validating: false,
            manualOpen: !this.supported,
            manualText: "",
            manualSerial: "",
            manualQuantity: "",
            quantity: "",
            flash: 0,
            pulse: 0,
        });
        this.linesRef = useRef("lines");
        this.manualRef = useRef("manualInput");
        this.quantityRef = useRef("quantityInput");
        this.queue = Promise.resolve();
        this.feedId = 0;
        this.lastTag = { serial: "", at: 0 };
        this.wakeLock = null;
        this.listener = new NfcListener({
            onRead: (tag) => this.onRead(tag),
            onUnreadable: () => {
                feedback("error");
                this.push(
                    "error",
                    _t("Tag not readable"),
                    _t("It is not an NFC Forum tag or it moved away too soon. Try again.")
                );
            },
        });
        this.onVisibility = () => {
            if (document.visibilityState === "visible" && this.state.mode === "listening") {
                this.lockScreen();
            }
        };

        onWillStart(async () => {
            this.state.picking = await this.orm.call("stock.picking", "nfc_get_state", [
                [this.props.pickingId],
            ]);
        });
        onMounted(() => {
            document.addEventListener("visibilitychange", this.onVisibility);
            if (this.supported && !this.picking.closed) {
                this.start();
            }
        });
        onWillUnmount(() => {
            document.removeEventListener("visibilitychange", this.onVisibility);
            this.stop();
        });
        useEffect(
            () => {
                const line = this.linesRef.el?.querySelector(".o_nfc_flash_a, .o_nfc_flash_b");
                line?.scrollIntoView({ block: "nearest", behavior: "smooth" });
            },
            () => [this.state.pulse]
        );
        useEffect(
            (isAsking) => {
                if (isAsking) {
                    this.quantityRef.el?.focus();
                    this.quantityRef.el?.select();
                }
            },
            () => [this.isAskingQuantity]
        );
    }

    /** The transfer as the server last described it (lines, progress, last scans). */
    get picking() {
        return this.state.picking;
    }

    get linesLabel() {
        const count = this.picking.lines.length;
        return count === 1 ? _t("1 line") : _t("%s lines", count);
    }

    get title() {
        return _t("Scan NFC · %s", this.picking?.name || "");
    }

    // Listening ---------------------------------------------------------

    async start() {
        this.state.mode = "starting";
        this.state.error = "";
        try {
            await this.listener.start();
            this.state.mode = "listening";
            this.lockScreen();
        } catch (error) {
            if (error?.name === "NotAllowedError" && (await nfcPermission()) !== "denied") {
                // The first time Chrome asks for permission only after a tap.
                this.state.mode = "tap";
            } else {
                this.state.mode = "error";
                this.state.error = nfcErrorText(error);
            }
        }
    }

    stop() {
        this.listener.stop();
        this.wakeLock?.release?.().catch(() => {});
        this.wakeLock = null;
    }

    async lockScreen() {
        this.wakeLock = await keepScreenOn();
    }

    get headline() {
        if (this.picking.closed) {
            return _t("This transfer is closed");
        }
        return {
            starting: _t("Starting NFC…"),
            listening: _t("Hold the phone to the tag of the equipment"),
            tap: _t("Tap to start scanning"),
            off: _t("This device cannot read NFC tags"),
            error: _t("NFC is not listening"),
        }[this.state.mode];
    }

    get hint() {
        if (this.picking.closed) {
            return _t("It is done or cancelled: it can no longer be scanned.");
        }
        if (this.state.mode === "off" && !window.isSecureContext) {
            return _t("NFC only works on the secure address of Odoo (https://).");
        }
        return {
            starting: "",
            listening: _t("Listening… scan one tag after another."),
            tap: _t("Chrome asks for permission to use NFC the first time."),
            off: _t("Use Chrome on an Android phone with NFC turned on. Meanwhile, type the reference below."),
            error: this.state.error,
        }[this.state.mode];
    }

    // Counting ------------------------------------------------------------

    onRead({ text, serial }) {
        const now = Date.now();
        if (serial && serial === this.lastTag.serial && now - this.lastTag.at < SAME_TAG_MS) {
            this.lastTag.at = now;
            return;
        }
        this.lastTag = { serial, at: now };
        if (this.state.pending && serial && serial === this.state.pending.serial) {
            // The tag of the pile is still by the phone while its quantity is typed.
            return;
        }
        if (this.state.pending) {
            feedback("warn");
            this.push("warn", _t("Answer the question first"), _t("Then scan the tag again."));
            return;
        }
        if (this.state.validating) {
            return;
        }
        this.enqueue({ text, serial });
    }

    enqueue(read) {
        this.queue = this.queue.then(() => this.send(read)).catch(() => {});
        return this.queue;
    }

    async send({ text = "", serial = "", confirm = "", quantity = 0 }) {
        this.state.busy = true;
        try {
            const result = await this.orm.call(
                "stock.picking",
                "nfc_scan",
                [[this.props.pickingId]],
                { text, serial, confirm, quantity }
            );
            this.apply(result, { text, serial, quantity });
        } catch (error) {
            feedback("error");
            this.push(
                "error",
                _t("The scan was not saved"),
                error?.data?.message || error?.message || ""
            );
        } finally {
            this.state.busy = false;
        }
    }

    apply(result, read) {
        const wasComplete = this.picking.complete;
        this.state.picking = result.state;
        if (result.state.closed) {
            this.stop();
        }
        if (result.status === "quantity") {
            feedback("ok");
            this.state.quantity = result.suggested ? String(result.suggested) : "";
            this.state.pending = {
                ...read,
                isQuantity: true,
                suggested: result.suggested,
                unit: result.unit,
                title: result.title,
                message: result.message,
            };
            return;
        }
        if (result.status === "confirm") {
            feedback("warn");
            this.state.pending = {
                ...read,
                confirm: result.code,
                title: result.title,
                message: result.message,
            };
            return;
        }
        const kind = KIND[result.status] || "info";
        this.push(kind, result.title, result.message);
        if (result.move_id) {
            this.state.flash = result.move_id;
            this.state.pulse++;
        }
        if (!wasComplete && result.state.complete) {
            feedback("done");
        } else {
            feedback(kind === "info" ? "ok" : kind);
        }
    }

    push(kind, title, message) {
        const item = { id: ++this.feedId, kind, title, message };
        this.state.feed = [item, ...this.state.feed].slice(0, FEED_SIZE);
    }

    get isAskingQuantity() {
        return Boolean(this.state.pending?.isQuantity);
    }

    /** What is typed, or 0 when it is not a quantity yet. */
    get typedQuantity() {
        const value = Number(String(this.state.quantity).replace(",", "."));
        return Number.isFinite(value) && value > 0 ? value : 0;
    }

    /** − and + beside the quantity: a thumb is enough. */
    step(change) {
        this.state.quantity = String(Math.max(this.typedQuantity + change, 0) || "");
    }

    acceptQuantity() {
        const { pending } = this.state;
        const quantity = this.typedQuantity;
        if (!quantity) {
            return;
        }
        this.state.pending = null;
        this.enqueue({ ...pending, quantity }).then(() => this.focusManual());
    }

    accept() {
        const pending = this.state.pending;
        this.state.pending = null;
        this.enqueue(pending).then(() => this.focusManual());
    }

    reject() {
        const pending = this.state.pending;
        this.state.pending = null;
        this.push("info", _t("Not added"), pending?.title || "");
        this.focusManual();
    }

    undo(scan) {
        this.queue = this.queue
            .then(async () => {
                const result = await this.orm.call("stock.picking", "nfc_undo", [
                    [this.props.pickingId],
                    scan.id,
                ]);
                this.apply(result, {});
                this.focusManual();
            })
            .catch(() => {});
    }

    openManual() {
        this.state.manualOpen = true;
    }

    /**
     * Back to the reference box after a button (undo, a question), so the next
     * reference can be typed at once. Only where references are typed: on a
     * phone that reads tags it would open the keyboard for nothing.
     */
    focusManual() {
        if (this.supported || !this.state.manualOpen || this.picking.closed) {
            return;
        }
        requestAnimationFrame(() => this.manualRef.el?.focus());
    }

    submitManual() {
        const text = this.state.manualText.trim();
        if (!text || this.state.pending) {
            return;
        }
        const serial = this.state.manualSerial.trim();
        const typed = Number(String(this.state.manualQuantity).replace(",", "."));
        const quantity = typed > 0 ? typed : 0;
        this.state.manualText = "";
        this.state.manualSerial = "";
        this.state.manualQuantity = "";
        this.enqueue({ text, serial, quantity });
    }

    lineClass(line) {
        const flash = line.move_id === this.state.flash;
        return {
            [`o_nfc_line_${line.progress}`]: true,
            o_nfc_line_added: line.added,
            o_nfc_flash_a: flash && this.state.pulse % 2 === 1,
            o_nfc_flash_b: flash && this.state.pulse % 2 === 0,
        };
    }

    // Closing -------------------------------------------------------------

    /** Everything is scanned: validate the transfer as its «Validate» button does. */
    async validate() {
        if (this.state.validating) {
            return;
        }
        this.state.validating = true;
        this.stop();
        await this.queue;
        try {
            const action = await this.orm.call("stock.picking", "button_validate", [
                [this.props.pickingId],
            ]);
            if (action && typeof action === "object") {
                // A step of Odoo before validating (e.g. a backorder or an SMS).
                await this.action.doAction(action, {
                    onClose: () => this.props.reload?.(),
                });
            }
            this.props.close();
        } catch (error) {
            this.state.validating = false;
            if (this.supported && !this.picking.closed) {
                this.start();
            }
            throw error;
        }
    }
}
