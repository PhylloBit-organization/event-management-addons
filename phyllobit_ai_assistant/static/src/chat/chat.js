import { Component, useEffect, useRef, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { useService } from "@web/core/utils/hooks";
import { Rating } from "../assistant/rating";
import { blocks, pieces } from "../core/guide";
import { prefersReducedMotion } from "../engine/dom";
import { TOUR } from "../engine/tour";
import { GuideItem, tourItem } from "../panel/guide_item";

// From here on a text is worth taking somewhere else.
const WORTH_COPYING = 160;
const COPIED = 2000;

const without = (object, name) =>
    Object.fromEntries(Object.entries(object).filter(([key]) => key !== name));

/** An answer about the data: one figure, a table, two periods or some records. */
export class Card extends Component {
    static template = "phyllobit_ai_assistant.Card";
    static props = {
        // What the server gives (models/ai_data_query.py), with everything written
        card: Object,
        // (action) => …
        onOpen: Function,
    };

    /** The records behind a row of the table, or the record itself. */
    openRow({ label, domain, res_id: resId }) {
        const { action } = this.props.card;
        const context = without(action.context, "group_by");
        if (resId) {
            const views = action.views.filter(([, kind]) => kind === "form");
            this.props.onOpen({ ...without(action, "domain"), context, views, res_id: resId });
        } else {
            const name = `${action.name}: ${label}`;
            this.props.onOpen({ ...action, context, domain, name });
        }
    }

    widthOf(share) {
        return `width: ${Math.round(100 * (share || 0))}%`;
    }
}

/** What has been written in a form: it is not saved, and the user reviews it. */
export class Filled extends Component {
    static template = "phyllobit_ai_assistant.Filled";
    static props = {
        // What the filler has done (engine/form_filler.js)
        filled: Object,
        // The name of the record, once the user has saved it here
        kept: String,
        // Only the last one can still be saved
        isLast: Boolean,
        onSave: Function,
        onReview: Function,
    };

    get isEmpty() {
        const { fields, lines } = this.props.filled;
        return !fields.length && !lines.length;
    }

    get missing() {
        return this.props.filled.missing.join(", ");
    }
}

/** What has been said, and what the frog offers in each answer. */
export class Conversation extends Component {
    static template = "phyllobit_ai_assistant.Conversation";
    static components = { Card, Filled, GuideItem, Rating };
    static props = {};

    setup() {
        this.assistant = useService("phyllobit_assistant");
        this.chat = this.assistant.chat;
        this.state = useState(this.chat.state);
        this.view = useState({ chosen: "", copied: 0 });
        // What is rated now goes on being seen: it may ask what was missing.
        this.rated = new Set(this.state.messages.filter((m) => m.rating).map(({ id }) => id));
        this.listRef = useRef("list");
        useEffect(
            () => this.showLast(),
            () => [this.state.messages.length, this.state.waiting]
        );
    }

    /** The last question goes up as far as it can: its answer is read from the start. */
    showLast() {
        // In the next frame: the panel gets its size after what it has inside.
        const frame = browser.requestAnimationFrame(() => {
            const list = this.listRef.el;
            const [last] = [...list.querySelectorAll(".o_pai_asked")].slice(-1);
            const body = list.parentElement;
            // When it is opened again it is already there; then, each question moves it.
            const isStill = !this.isOpened || prefersReducedMotion();
            this.isOpened = true;
            body.scrollTo({
                top: last ? last.offsetTop - 6 : body.scrollHeight,
                behavior: isStill ? "instant" : "smooth",
            });
        });
        return () => browser.cancelAnimationFrame(frame);
    }

    pieces(text) {
        return pieces(text);
    }

    blocks(text) {
        return blocks(text);
    }

    /** A text that somebody has asked for, to use it in another place. */
    canCopy({ route, text }) {
        return route === "ai" && (text || "").length > WORTH_COPYING;
    }

    async copy({ id, text }) {
        await browser.navigator.clipboard.writeText(text.replaceAll("**", ""));
        this.view.copied = id;
        browser.setTimeout(() => (this.view.copied = 0), COPIED);
    }

    get lastFilled() {
        return this.state.messages.findLast(({ filled }) => filled)?.id;
    }

    /** What the AI offers to go on with; only in its last answer. */
    nextOf(message) {
        const isLast = this.state.messages.at(-1)?.id === message.id;
        return isLast && !this.state.waiting ? message.next || [] : [];
    }

    /** The guides and the menus of an answer. */
    offered({ guides = [], places = [] }) {
        const found = guides.map((code) =>
            code === TOUR ? tourItem() : this.assistant.byCode.get(code)
        );
        return [...found, ...places.map((code) => this.assistant.placeOf(code))].filter(Boolean);
    }

    /** What an answer offers: first what looks most like the question. */
    listsOf(message) {
        const { figures = [], isFigure } = message;
        const quick = figures.map((code) => this.assistant.figureOf(code)).filter(Boolean);
        const lists = [
            { kind: "guides", items: this.offered(message) },
            { kind: "figures", items: quick },
        ].filter(({ items }) => items.length);
        return isFigure ? lists.reverse() : lists;
    }

    canRate(message) {
        return this.chat.canRate(message) && !this.rated.has(message.id);
    }

    isOpen(message, item) {
        return this.offered(message).length === 1 || this.view.chosen === `${message.id}:${item.code}`;
    }

    toggle(message, item) {
        const key = `${message.id}:${item.code}`;
        this.view.chosen = this.view.chosen === key ? "" : key;
    }

    openCard(action) {
        this.chat.go({ kind: "action", action });
    }
}
