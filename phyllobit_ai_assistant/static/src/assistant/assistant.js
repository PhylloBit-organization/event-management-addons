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
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { useService } from "@web/core/utils/hooks";
import { clamp, MOUTH, placeCompanion, placePanel, restBeside, spotBox } from "../core/geometry";
import { pieces } from "../core/guide";
import { PLACE } from "../core/places";
import { boxOf, isVisible, openLists, prefersReducedMotion } from "../engine/dom";
import { REVIEW } from "../engine/tour";
import { Frog } from "../frog/frog";
import { Panel } from "../panel/panel";
import { RecorderBubble } from "../recorder/recorder_bubble";
import { FrogMover } from "./frog_mover";
import { Rating } from "./rating";

// Side of the frog in pixels: at work, at rest and sitting on the panel.
const SIZE = 104;
const WORK = { wide: 1, small: 78 / SIZE };
const REST = { wide: 74 / SIZE, small: 58 / SIZE };
const SEAT = { wide: 88 / SIZE, small: 74 / SIZE };
const PANEL = { width: 400, height: 640 };
const MARGIN = 10;
// Odoo opens the chats in the same corner.
const CHATS = ".o-mail-ChatWindow, .o-mail-ChatBubble";

const HELLO = 2100;
/** What is heard when its mood changes, if the user wants sounds. */
const SOUNDS = { celebrating: "done", confused: "lost" };
const DRAG_FROM = 6;

/** The frog on the screen: where it is, its light, its bubble and its panel. */
export class Assistant extends Component {
    static template = "phyllobit_ai_assistant.Assistant";
    static components = { Frog, Panel, Rating, RecorderBubble };
    static props = {};

    setup() {
        this.assistant = useService("phyllobit_assistant");
        this.engine = this.assistant.engine;
        this.state = useState(this.assistant.state);
        this.guide = useState(this.engine.state);
        this.talk = useState(this.assistant.chat.state);
        this.rec = useState(this.assistant.recorder.state);
        this.ui = useState(useService("ui"));
        this.view = useState({
            // In the air, the bubble can be seen, saying hello, being dragged
            moving: false,
            settled: false,
            hello: false,
            dragging: false,
            angle: 0,
            looksLeft: true,
            bubbleOnRight: false,
        });
        this.rootRef = useRef("root");
        this.frogRef = useRef("frog");
        this.bodyRef = useRef("body");
        this.bubbleRef = useRef("bubble");
        this.spotRef = useRef("spot");
        this.mover = new FrogMover();
        this.key = "";

        useHotkey("alt+shift+h", () => this.assistant.toggle(), {
            global: true,
            bypassEditableProtection: true,
        });
        const options = { capture: true };
        useExternalListener(window, "pointerdown", (ev) => this.onPress(ev), options);
        useExternalListener(window, "mousedown", (ev) => this.onPress(ev), options);
        useExternalListener(window, "resize", () => this.arrange());

        const chats = new MutationObserver(() => {
            this.frame ||= browser.requestAnimationFrame(() => {
                this.frame = null;
                this.leaveRoom();
            });
        });
        // A button or a line more in the bubble: it needs another place.
        const sizes = new ResizeObserver(() => this.arrange());
        onMounted(() => {
            this.mover.attach(this.frogRef.el, this.bodyRef.el);
            this.arrange();
            chats.observe(this.rootRef.el.parentElement, { childList: true, subtree: true });
        });
        onWillUnmount(() => {
            chats.disconnect();
            sizes.disconnect();
            browser.cancelAnimationFrame(this.frame);
            browser.clearTimeout(this.helloTimer);
        });
        useEffect(
            () => this.arrange(),
            () => [
                this.guide.running,
                this.guide.turn,
                this.guide.phase,
                this.guide.box,
                this.guide.lists,
                this.guide.note,
                this.guide.canNext,
                this.rec.on,
                this.rec.mode,
                this.rec.box,
                this.state.open,
                this.state.greeting,
                this.state.notice,
                this.state.inSystray,
                this.state.position,
                this.ui.isSmall,
            ]
        );
        useEffect(
            (bubble) => {
                if (bubble) {
                    sizes.observe(bubble);
                    return () => sizes.unobserve(bubble);
                }
            },
            () => [this.bubbleRef.el]
        );
        useEffect(
            (mood) => {
                if (SOUNDS[mood]) {
                    this.assistant.sound(SOUNDS[mood]);
                }
            },
            () => [this.mood]
        );
        useEffect(
            (hops) => {
                if (hops) {
                    this.sayHello();
                }
            },
            () => [this.state.hops]
        );
    }

    // --------------------------------------------------------------------- what

    get isWorking() {
        const { greeting, notice } = this.state;
        return this.guide.running || this.rec.on || greeting || Boolean(notice);
    }

    /** The bubble is not drawn while the frog looks for the next element. */
    get hasBubble() {
        const { running, phase } = this.guide;
        return running ? phase !== "moving" : this.isWorking;
    }

    get mood() {
        if (this.view.moving || this.view.dragging) {
            return "jumping";
        }
        if (this.guide.running) {
            return this.guide.mood;
        }
        if (this.rec.on) {
            return "talking";
        }
        if (this.view.hello || this.state.greeting) {
            return "hello";
        }
        if (this.state.notice) {
            return "talking";
        }
        if (this.state.open && this.talk.open) {
            return this.moodOfTalk;
        }
        return this.state.quiet && !this.state.open ? "sleeping" : "idle";
    }

    get moodOfTalk() {
        const { waiting, beat, isLost, gesture } = this.talk;
        if (waiting) {
            return "thinking";
        }
        if (!beat) {
            return "idle";
        }
        return isLost ? "confused" : gesture || "talking";
    }

    /** «Jump», and «jump» again: the same gesture is drawn from its start. */
    get take() {
        const { gesture, beat } = this.talk;
        return gesture && !this.guide.running ? beat : 0;
    }

    /** Its eyes follow the pointer, unless it is showing something. */
    get isCurious() {
        return !this.guide.running || ["aside", "away"].includes(this.guide.phase);
    }

    get letters() {
        const { running, text, hint } = this.guide;
        if (this.rec.on) {
            // Some words for each step that it writes down.
            return 0;
        }
        return running ? (text + hint).length : this.talk.letters;
    }

    /** It changes with everything that it has to say. */
    get beat() {
        if (this.rec.on) {
            return this.rec.turn;
        }
        return this.guide.running ? this.guide.turn : this.talk.beat;
    }

    get isHidden() {
        const { inSystray, open } = this.state;
        return inSystray && !open && !this.isWorking && !this.view.moving;
    }

    get progress() {
        const { position, total } = this.guide;
        return total ? Math.round((100 * position) / total) : 0;
    }

    /**
     * At the end of a guide. The greeting, a trial, the way to a menu and the review of
     * what is written (its answer has its own) are not asked.
     */
    get asksOpinion() {
        const { phase, code } = this.guide;
        const isWorthIt = !["welcome", REVIEW].includes(code) && !code.startsWith(PLACE);
        return phase === "end" && isWorthIt && !this.engine.data.isTrial;
    }

    rate(rating, comment) {
        this.assistant.usage.rate(this.engine.data, rating, comment);
    }

    pieces(text) {
        return pieces(text);
    }

    // -------------------------------------------------------------------- where

    get scale() {
        const kind = this.ui.isSmall ? "small" : "wide";
        if (this.isWorking && !this.rec.on) {
            return WORK[kind];
        }
        return this.state.open ? SEAT[kind] : REST[kind];
    }

    /** Where the panel goes, with the frog sitting on it. */
    seat() {
        return placePanel({
            home: this.home(REST[this.ui.isSmall ? "small" : "wide"]),
            viewport: this.viewport(),
            panel: PANEL,
            size: SIZE * SEAT[this.ui.isSmall ? "small" : "wide"],
            compact: this.ui.isSmall,
        });
    }

    viewport() {
        return { width: window.innerWidth, height: window.innerHeight };
    }

    /** The place of the frog at rest. */
    home(scale) {
        const size = SIZE * scale;
        const { width, height } = this.viewport();
        const systray = this.state.inSystray && document.querySelector(".o_pai_systray");
        if (systray) {
            const box = systray.getBoundingClientRect();
            return { x: box.x + box.width / 2 - size / 2, y: box.y, width: size, height: size };
        }
        const { side, x, y } = this.state.position;
        const left = side === "left" ? x : width - x - size;
        const box = {
            x: clamp(left, MARGIN, width - size - MARGIN),
            y: clamp(height - y - size, MARGIN, height - size - MARGIN),
            width: size,
            height: size,
        };
        const chats = [...document.querySelectorAll(CHATS)].filter(isVisible).map(boxOf);
        return restBeside(box, chats, this.viewport(), side);
    }

    /** A chat has been opened or closed: the frog moves to leave it in sight. */
    leaveRoom() {
        if (this.key !== "home" || this.isWorking || this.view.dragging || this.state.open) {
            return;
        }
        const { x, y } = this.home(this.scale);
        const { at } = this.mover;
        if (Math.abs(x - at.x) > 1 || Math.abs(y - at.y) > 1) {
            this.key = "";
            this.arrange();
        }
    }

    /** Puts everything in its place: after every change of the guide or the window. */
    arrange() {
        const { guide, view, scale } = this;
        const frogEl = this.frogRef.el;
        if (!frogEl || view.dragging) {
            return;
        }
        this.arrangeSpot();
        const bubbleEl = this.bubbleRef.el;
        if (!bubbleEl) {
            view.settled = false;
            if (guide.running) {
                return;
            }
            this.hasMoved = false;
            if (this.state.open) {
                view.looksLeft = true;
                this.moveTo("panel", this.seat().frog, scale);
            } else {
                this.moveTo("home", this.home(scale), scale);
            }
            return;
        }
        const target = guide.running && guide.box;
        const { at } = this.mover;
        // While the user does something else, it waits in its corner.
        const isAside = ["away", "aside"].includes(guide.phase);
        const here = guide.running && this.hasMoved && !isAside && at;
        const size = SIZE * scale;
        const place = placeCompanion({
            target: target ? spotBox(target, this.viewport()) : null,
            viewport: this.viewport(),
            frog: { width: size, height: size },
            bubble: { width: bubbleEl.offsetWidth, height: bubbleEl.offsetHeight },
            sides: guide.sides,
            avoid: target ? openLists() : [],
            // Without a target it speaks from where it is.
            home: here ? { x: at.x, y: at.y, width: size, height: size } : this.home(scale),
            compact: this.ui.isSmall,
        });
        view.angle = place.angle;
        view.looksLeft = place.looksLeft;
        view.bubbleOnRight = place.bubbleOnRight;
        this.placeBubble(bubbleEl, place);
        this.hasMoved = guide.running;
        const turn = guide.running ? guide.turn : "still";
        this.moveTo(`${turn}:${place.side}:${place.bubbleOnRight}`, place.frog, scale);
    }

    async moveTo(key, box, scale) {
        const { view, mover } = this;
        const to = { x: Math.round(box.x), y: Math.round(box.y), scale };
        if (key === this.key || !mover.at) {
            // The same place that has scrolled, or the very first one.
            this.key = key;
            mover.put(to);
            view.settled = !view.moving;
            return;
        }
        this.key = key;
        const far = Math.hypot(to.x - mover.at.x, to.y - mover.at.y) >= 60;
        const quiet = prefersReducedMotion();
        view.settled = false;
        view.moving = far && !quiet;
        if (view.moving) {
            this.assistant.sound("hop");
        }
        if (await mover.go(to, quiet && far)) {
            view.moving = false;
            view.settled = true;
        }
    }

    placeBubble({ style }, { bubble, frog }) {
        style.transform = `translate(${Math.round(bubble.x)}px, ${Math.round(bubble.y)}px)`;
        // The words come out of its mouth.
        const mouth = frog.y + frog.height * MOUTH - bubble.y;
        style.setProperty("--pai-tail", `${clamp(mouth, 26, bubble.height - 26)}px`);
    }

    arrangeSpot() {
        const el = this.spotRef.el;
        const { box, radius } = this.rec.on ? this.rec : this.guide;
        if (!el || !box) {
            this.darkSince ??= Date.now();
            return;
        }
        // It glides between two steps, but it does not cross the screen to appear.
        const appears = this.lit !== el || Date.now() - (this.darkSince ?? Date.now()) > 450;
        this.lit = el;
        this.darkSince = null;
        const { x, y, width, height } = spotBox(box, this.viewport());
        Object.assign(el.style, {
            transition: appears ? "opacity 180ms ease-out" : "",
            transform: `translate(${x}px, ${y}px)`,
            width: `${width}px`,
            height: `${height}px`,
            borderRadius: `${radius}px`,
        });
    }

    sayHello() {
        browser.clearTimeout(this.helloTimer);
        this.view.hello = true;
        this.helloTimer = browser.setTimeout(() => {
            this.view.hello = false;
        }, HELLO);
    }

    // ------------------------------------------------------------------- events

    /**
     * A click on the assistant is not a click outside of the lists, the dialogs or
     * the line that the user has open: Odoo must not close them.
     */
    onPress(ev) {
        if (!this.rootRef.el?.contains(ev.target)) {
            return;
        }
        ev.stopImmediatePropagation();
        if (ev.type === "mousedown") {
            if (!ev.target.closest("input, textarea, .o_pai_selectable")) {
                // The focus stays in the field that the user is filling in.
                ev.preventDefault();
            }
        } else if (ev.button === 0 && ev.target.closest(".o_pai_frog") && this.canDrag) {
            this.startDrag(ev);
        }
    }

    /** At rest, and also while it records: it can be over what has to be pressed. */
    get canDrag() {
        return this.rec.on || (!this.isWorking && !this.state.open);
    }

    startDrag(ev) {
        const start = { x: ev.clientX, y: ev.clientY };
        const { at } = this.mover;
        const size = SIZE * at.scale;
        this.dragged = false;
        const onMove = (move) => {
            const dx = move.clientX - start.x;
            const dy = move.clientY - start.y;
            if (!this.dragged && Math.hypot(dx, dy) < DRAG_FROM) {
                return;
            }
            this.dragged = true;
            this.view.dragging = true;
            const { width, height } = this.viewport();
            this.mover.put({
                x: clamp(at.x + dx, MARGIN, width - size - MARGIN),
                y: clamp(at.y + dy, MARGIN, height - size - MARGIN),
                scale: at.scale,
            });
        };
        const onEnd = () => {
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onEnd);
            window.removeEventListener("pointercancel", onEnd);
            if (this.dragged) {
                this.view.dragging = false;
                this.keepPlace(size);
            }
        };
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onEnd);
        window.addEventListener("pointercancel", onEnd);
    }

    keepPlace(size) {
        const { x, y } = this.mover.at;
        const { width, height } = this.viewport();
        const side = x + size / 2 < width / 2 ? "left" : "right";
        this.key = "home";
        this.assistant.setPosition({
            side,
            x: side === "left" ? x : width - x - size,
            y: height - y - size,
        });
    }

    onFrogClick() {
        if (this.dragged) {
            // The end of a drag is not a click.
            this.dragged = false;
            return;
        }
        if (this.guide.running || this.rec.on) {
            this.sayHello();
            return;
        }
        this.assistant.toggle();
    }

    onBubbleKeydown(ev) {
        if (ev.key === "Escape") {
            ev.stopPropagation();
            if (this.rec.on) {
                this.assistant.recorder.back();
            } else {
                this.leave();
            }
        }
    }

    leave() {
        if (this.rec.on) {
            this.assistant.recorder.leave();
        } else if (this.guide.running) {
            this.engine.leave();
        } else if (this.state.greeting) {
            this.assistant.answerWelcome(false);
        } else {
            this.state.notice = "";
        }
    }
}
