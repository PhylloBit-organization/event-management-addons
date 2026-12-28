import { Component, onWillUpdateProps, useEffect, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

const OTHER = "…";

/** One thing of a list, by its name. If it is not there, some of them can be written. */
export class Choice extends Component {
    static template = "phyllobit_ai_assistant.Choice";
    static props = {
        value: String,
        // [[value, label], …]
        options: Array,
        onChange: Function,
        id: { type: String, optional: true },
        // What it says with nothing chosen; without it, something always is
        empty: { type: String, optional: true },
        canWrite: { type: Boolean, optional: true },
    };

    setup() {
        this.OTHER = OTHER;
        this.state = useState({ isWriting: false });
        this.input = useRef("input");
        onWillUpdateProps(({ value }) => {
            if (value !== this.props.value) {
                this.state.isWriting = false;
            }
        });
        useEffect(
            (el) => {
                if (el && this.state.isWriting) {
                    el.focus();
                }
            },
            () => [this.input.el]
        );
    }

    get isKnown() {
        const { value, options } = this.props;
        return !value || options.some(([key]) => key === value);
    }

    get isWritten() {
        return Boolean(this.props.canWrite) && (this.state.isWriting || !this.isKnown);
    }

    /** What is no longer offered is not lost: it is seen as it is kept. */
    get options() {
        const { value, options } = this.props;
        return this.isKnown ? options : [...options, [value, value]];
    }

    get hint() {
        return _t("2026-11, or 2026-11-01..2026-11-15");
    }

    onSelect({ target }) {
        const { value } = target;
        // What it shows is always what the record says.
        target.value = this.props.value;
        if (value === OTHER) {
            this.state.isWriting = true;
        } else {
            this.props.onChange(value);
        }
    }

    onWrite({ target }) {
        const value = target.value.trim();
        this.state.isWriting = Boolean(value);
        this.props.onChange(value);
    }

    /** Without writing anything, what was chosen stays. */
    onLeave({ target }) {
        if (!target.value.trim()) {
            this.state.isWriting = false;
        }
    }

    backToTheList() {
        this.state.isWriting = false;
        if (!this.isKnown) {
            this.props.onChange("");
        }
    }
}
