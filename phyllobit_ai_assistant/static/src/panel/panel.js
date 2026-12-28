import {
    Component,
    onMounted,
    onWillUnmount,
    useEffect,
    useExternalListener,
    useRef,
    useState,
} from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { Conversation } from "../chat/chat";
import { smallTalk } from "../core/small_talk";
import { TOUR } from "../engine/tour";
import { Frog } from "../frog/frog";
import { GuideItem, whereIs } from "./guide_item";

const MAX_CHIPS = 4;
const MAX_HINTS = 3;
// The figures are asked when the panel has finished opening.
const PEEK_AFTER = 260;
const MAX_LINES = 112;

/** What the frog offers: the guides and the figures of this screen, and its chat. */
export class Panel extends Component {
    static template = "phyllobit_ai_assistant.Panel";
    static components = { Conversation, Frog, GuideItem };
    static props = {
        // Where it goes: {panel: {x, y, width, height}}
        place: Function,
    };

    setup() {
        this.assistant = useService("phyllobit_assistant");
        this.chat = this.assistant.chat;
        this.state = useState(this.assistant.state);
        this.talk = useState(this.chat.state);
        this.ui = useState(useService("ui"));
        this.view = useState({ text: "", chosen: "", open: "" });
        this.rootRef = useRef("root");
        this.bodyRef = useRef("body");
        this.inputRef = useRef("input");
        onMounted(() => {
            this.locate();
            if (!this.ui.isSmall) {
                // On a phone the keyboard would cover the guides.
                this.inputRef.el?.focus();
            }
        });
        useEffect(
            (isHome) => {
                if (isHome) {
                    this.timer = browser.setTimeout(() => this.peek(), PEEK_AFTER);
                    return () => browser.clearTimeout(this.timer);
                }
            },
            () => [this.state.ready && !this.talk.open && !this.isWriting, this.state.screen]
        );
        useEffect(
            () => this.grow(),
            () => [this.view.text]
        );
        useEffect(
            () => {
                // Every list is read from its beginning; the conversation goes to its end.
                if (!this.talk.open && this.bodyRef.el) {
                    this.bodyRef.el.scrollTop = 0;
                }
            },
            () => [this.talk.open, this.view.text]
        );
        onWillUnmount(() => this.chat.cancel());
        useExternalListener(window, "resize", () => this.locate());
    }

    locate() {
        const { x, y, width, height } = this.props.place().panel;
        Object.assign(this.rootRef.el.style, {
            left: `${x}px`,
            top: `${y}px`,
            width: `${width}px`,
            height: `${height}px`,
        });
    }

    /** The box grows with the question, up to some lines. */
    grow() {
        const { el } = this.inputRef;
        if (el) {
            el.style.height = "auto";
            el.style.height = `${Math.min(el.scrollHeight + 2, MAX_LINES)}px`;
        }
    }

    peek() {
        for (const { code } of this.assistant.figuresHere()) {
            this.chat.peek(code);
        }
    }

    // -------------------------------------------------------------------- lists

    get isWriting() {
        return Boolean(this.view.text.trim());
    }

    get chips() {
        return this.assistant.guidesHere().slice(0, MAX_CHIPS);
    }

    /** The quick figures of this app, with what they say now. */
    get tiles() {
        return this.assistant
            .figuresHere()
            .map(({ code, name }) => ({ code, name, text: this.talk.figures[code]?.text || "" }));
    }

    get groups() {
        return this.assistant.guidesByApp();
    }

    get recents() {
        return this.state.recent.map((code) => this.assistant.byCode.get(code)).filter(Boolean);
    }

    /** The last question, to go back to it from the home. */
    get lastQuestion() {
        const asked = this.talk.messages.filter(({ from }) => from === "user");
        return asked.length ? asked[asked.length - 1].text : "";
    }

    /** «What is your name»: there is nothing to look for, and the frog answers it. */
    get isTalk() {
        return Boolean(smallTalk(this.view.text));
    }

    /** What a search finds: first the block with the best answer. */
    get found() {
        if (this.isTalk) {
            return [];
        }
        const { guides, figures, places } = this.assistant.search(this.view.text, true);
        const blocks = [
            { kind: "guides", title: _t("Guides"), items: guides },
            { kind: "figures", title: _t("Figures"), items: figures },
            { kind: "places", title: _t("In the menus"), items: places },
        ].filter(({ items }) => items.length);
        blocks.sort((a, b) => b.items[0].score - a.items[0].score);
        if (blocks[0]?.kind === "guides") {
            // What is expected needs no title.
            blocks[0].title = "";
        }
        return blocks;
    }

    /** The same, in few lines over the box where the user is writing. */
    get hints() {
        const items = this.found.flatMap((block) => block.items);
        items.sort((a, b) => b.score - a.score);
        return items.slice(0, MAX_HINTS).map((item) => ({ ...item, where: whereIs(item) }));
    }

    iconOf({ kind }) {
        return { query: "fa-bar-chart", place: "fa-folder-open-o" }[kind] || "fa-map-signs";
    }

    isOpen(group) {
        // Only the first one is open at first: the app of the screen, if it has guides.
        const open = this.view.open || this.groups[0].xmlid;
        return open === group.xmlid;
    }

    toggleGroup(group) {
        this.view.open = this.isOpen(group) ? "-" : group.xmlid;
    }

    /** One guide open at a time: its description and how to do it. */
    choose(guide, place) {
        const key = `${place}:${guide.code}`;
        this.view.chosen = this.view.chosen === key ? "" : key;
    }

    isChosen(guide, place) {
        return this.view.chosen === `${place}:${guide.code}`;
    }

    // ------------------------------------------------------------------- events

    showScreen() {
        this.assistant.play(TOUR);
    }

    goHome() {
        this.chat.cancel();
        this.talk.open = false;
    }

    /** What is chosen in the hints: a figure is answered here, the rest is a guide. */
    use(item) {
        this.write("");
        if (item.kind === "query") {
            this.chat.figure(item.code);
        } else {
            this.assistant.play(item.code);
        }
    }

    write(text) {
        this.view.text = text;
        this.view.chosen = "";
        if (this.inputRef.el) {
            this.inputRef.el.value = text;
        }
    }

    onKeydown(ev) {
        if (ev.key === "Escape") {
            ev.stopPropagation();
            this.assistant.close();
        }
    }

    onInput(ev) {
        this.view.text = ev.target.value;
        this.view.chosen = "";
    }

    onInputKeydown(ev) {
        if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) {
            ev.preventDefault();
            this.send();
        } else if (ev.key === "ArrowUp" && !this.view.text && this.lastQuestion) {
            ev.preventDefault();
            this.write(this.lastQuestion);
        }
    }

    send() {
        if (this.talk.waiting) {
            this.chat.stop();
        } else if (this.isWriting) {
            const { text } = this.view;
            this.write("");
            this.chat.ask(text);
        }
    }
}
