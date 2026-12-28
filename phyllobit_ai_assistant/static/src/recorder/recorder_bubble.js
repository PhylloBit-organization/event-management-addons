import { Component, useEffect, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { pieces } from "../core/guide";
import { stepsDone } from "../core/recording";

// The last steps that are in sight.
const MAX_LINES = 3;

/** What the frog writes down while the administrator does a task (engine/recorder.js). */
export class RecorderBubble extends Component {
    static template = "phyllobit_ai_assistant.RecorderBubble";
    static props = {};

    setup() {
        this.assistant = useService("phyllobit_assistant");
        this.recorder = this.assistant.recorder;
        this.rec = useState(this.recorder.state);
        this.view = useState({ name: "", words: "", isSaving: false });
        this.inputRef = useRef("input");
        useEffect(
            (mode) => {
                this.view.words = "";
                this.inputRef.el?.focus();
                // The pointer of the page says it too: a click only chooses.
                document.body.classList.toggle("o_pai_pointing", mode === "point");
                return () => document.body.classList.remove("o_pai_pointing");
            },
            () => [this.rec.mode]
        );
    }

    get count() {
        const { length } = this.rec.marks;
        return length === 1 ? _t("1 step") : _t("%s steps", length);
    }

    /** The steps that were done here: without any, there is nothing to finish. */
    get done() {
        return stepsDone(this.rec);
    }

    /** The last steps with their number, as the frog will say them. */
    get lines() {
        const { marks } = this.rec;
        const first = Math.max(0, marks.length - MAX_LINES);
        return marks.slice(first).map(({ label, step }, index) => ({
            number: first + index + 1,
            isLast: first + index + 1 === marks.length,
            pieces: pieces(step.text || _t("Open **%s**.", label)),
        }));
    }

    say() {
        this.recorder.say(this.view.words);
    }

    onKeydown(ev) {
        if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) {
            ev.preventDefault();
            this.say();
        }
    }

    async save() {
        if (!this.view.name.trim() || this.view.isSaving) {
            return;
        }
        this.view.isSaving = true;
        try {
            await this.assistant.saveRecording(this.view.name);
        } finally {
            this.view.isSaving = false;
        }
    }
}
