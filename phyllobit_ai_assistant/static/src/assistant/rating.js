import { Component, useState } from "@odoo/owl";
import { useAutofocus } from "@web/core/utils/hooks";

/** «Was this useful?», for a guide or for an answer. A «no» asks what was missing. */
export class Rating extends Component {
    static template = "phyllobit_ai_assistant.Rating";
    static props = {
        onRate: Function,
        // Only the two thumbs, in the answers of the chat
        isShort: { type: Boolean, optional: true },
    };

    setup() {
        this.state = useState({ answer: "", comment: "", sent: false });
        useAutofocus({ refName: "comment" });
    }

    rate(answer) {
        this.state.answer = answer;
        this.props.onRate(answer, "");
    }

    send() {
        const comment = this.state.comment.trim();
        if (comment) {
            this.props.onRate(this.state.answer, comment);
        }
        this.state.sent = true;
    }
}
