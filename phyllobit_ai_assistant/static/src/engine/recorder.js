import { reactive, toRaw } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { addMark, guideOf, settle, SIGNS, stepsDone } from "../core/recording";
import {
    exists,
    find,
    frontDialog,
    hasUnsavedChanges,
    highlightBox,
    OWN,
    radiusOf,
    valueText,
} from "./dom";
import {
    fieldAt,
    hasInput,
    isPart,
    readField,
    readPart,
    readPress,
    readSearch,
} from "./reading";

/**
 * Guide recorder: the administrator does a task as always and each thing that is done
 * becomes a step, with the selector of its element. It only watches: it presses nothing
 * and keeps no value of what is written. The steps are joined in core/recording.js.
 */

const STORE_KEY = "phyllobit_ai_assistant.recording";
const STORE_LIFE = 2 * 60 * 60 * 1000;
const HEARTBEAT = 300;
// What a click opens is on the screen by then.
const SETTLED = 2500;
// The light on what has just been written down.
const FLASH = 1100;

/** What a field opens outside of itself: the calendar, the list of a menu. */
const LISTS_OF_FIELDS =
    ".o-autocomplete--dropdown-menu, .o_datetime_picker, .o_popover, .o-dropdown--menu";

const PALETTE = ".o_command_palette";
/** What changes inside of the same screen: a menu is not there. */
const INSIDE = ".o_action_manager, .modal, .o-dropdown--menu";

/** Everything that happens on the page while something is being chosen to point at. */
const MOUSE = ["pointerdown", "mousedown", "pointerup", "mouseup", "click"];

const now = () => Date.now();

const signsNow = () => Object.keys(SIGNS).filter((sign) => exists([SIGNS[sign]]));

/** The value of a field, only to know if it changes. */
const signatureOf = (el) => (hasInput(el) ? valueText(el) : el.innerHTML);

export class Recorder {
    constructor(env, { action, menu, reader }) {
        this.env = env;
        this.action = action;
        this.menu = menu;
        this.reader = reader;
        this.stopListening = [];
        this.state = reactive({
            on: false,
            // watch, point (choosing an element), say (writing), name, leave
            mode: "watch",
            marks: [],
            // How many of them were written by itself, when it began
            given: 0,
            note: "",
            // What is being pointed at, before saying something about it
            label: "",
            box: null,
            radius: 8,
            // Grows with each step: the frog says that it has seen it
            turn: 0,
        });
    }

    // ------------------------------------------------------------------ control

    /** From the screen that is open, if it is the one of a menu. */
    start() {
        const isOurs = this.menu.getCurrentApp()?.xmlid.startsWith("phyllobit_ai_assistant.");
        const menu = isOurs ? null : this.menuOfScreen();
        this.begin({ marks: [], model: "", given: menu ? 1 : 0 });
        if (menu) {
            this.goTo(menu);
        }
    }

    begin({ marks, model, given = 0 }) {
        this.model = model;
        this.fields = {};
        this.field = null;
        this.looking = null;
        this.over = null;
        this.pending = null;
        this.going = "";
        const mode = "watch";
        Object.assign(this.state, { on: true, mode, marks, given, note: "", box: null });
        this.state.turn++;
        this.listen();
        this.loadFields();
    }

    /** The button that closes: it only asks when there is something to lose, and once. */
    leave() {
        if (this.state.mode === "leave" || !stepsDone(this.state)) {
            this.stop();
        } else {
            this.setMode("leave");
        }
    }

    /** Escape goes back to what was being done, and from there it leaves. */
    back() {
        if (this.state.mode === "watch") {
            this.leave();
        } else {
            this.setMode("watch");
        }
    }

    stop() {
        this.unlisten();
        browser.clearTimeout(this.flashTimer);
        browser.sessionStorage.removeItem(STORE_KEY);
        Object.assign(this.state, { on: false, mode: "watch", marks: [], note: "", box: null });
    }

    setMode(mode) {
        this.close();
        Object.assign(this.state, { mode, note: "", box: null, label: "" });
        this.looking = null;
    }

    undo() {
        this.close();
        this.pending = null;
        this.state.marks = this.state.marks.slice(0, -1);
        this.state.note = "";
        this.save();
    }

    /** What the frog has to explain: of the element that was chosen, or in general. */
    say(text) {
        const target = this.looking;
        this.setMode("watch");
        if (text.trim()) {
            const step = target
                ? { type: "point", text: text.trim(), target, wait: "next" }
                : { type: "say", text: text.trim() };
            const kind = target ? "look" : "say";
            this.write({ kind, base: "explain", step }, find(target));
        }
    }

    /** The guide, to be kept as a draft. Null when leaving would make Odoo save something. */
    definition(name) {
        this.close();
        if (hasUnsavedChanges()) {
            this.state.note = _t("You have unsaved changes here. Save or discard them first.");
            return null;
        }
        const marks = toRaw(this.state.marks);
        return guideOf({ name, marks, model: this.model, goodbye: _t("Done!") });
    }

    // -------------------------------------------------------------- observation

    listen() {
        this.unlisten();
        const listen = (target, type, handler) => {
            target.addEventListener(type, handler, true);
            this.stopListening.push(() => target.removeEventListener(type, handler, true));
        };
        for (const type of MOUSE) {
            // Before anything else of the page: here a click can only choose an element.
            listen(window, type, (ev) => this.onMouse(ev));
        }
        listen(window, "pointermove", (ev) => this.onMove(ev));
        listen(document, "focusin", ({ target }) => this.onFocus(target));
        listen(document, "keydown", (ev) => this.onKey(ev));
        for (const type of ["input", "change"]) {
            listen(document, type, () => this.checkField());
        }
        listen(this.env.bus, "ACTION_MANAGER:UI-UPDATED", ({ detail: mode }) => {
            if (mode !== "new") {
                this.onScreen();
            }
        });
        const heartbeat = browser.setInterval(() => this.check(), HEARTBEAT);
        this.stopListening.push(() => browser.clearInterval(heartbeat));
    }

    unlisten() {
        for (const stop of this.stopListening) {
            stop();
        }
        this.stopListening = [];
    }

    /** While it is written what to say, the page can be used but nothing is a step. */
    get isWatching() {
        return ["watch", "name"].includes(this.state.mode);
    }

    onMouse(ev) {
        const { target, type } = ev;
        if (!target.closest || target.closest(OWN)) {
            return;
        }
        if (this.state.mode === "point") {
            ev.preventDefault();
            ev.stopImmediatePropagation();
            if (type === "click") {
                this.choose(target);
            }
        } else if (this.isWatching && type === "pointerdown") {
            // Before the click changes its value.
            this.onFocus(target);
        } else if (this.isWatching && type === "click") {
            this.onClick(target);
        }
    }

    onMove({ target }) {
        if (this.state.mode !== "point" || target === this.over || !target.closest) {
            return;
        }
        this.over = target;
        if (!target.closest(OWN)) {
            this.light(readPart(target, this.fields));
        }
    }

    onFocus(target) {
        if (!this.isWatching || !target.closest || target.closest(OWN)) {
            return;
        }
        const field = fieldAt(target);
        if (field && !this.isInItsWindow()) {
            this.watchField(field);
        }
    }

    onKey(ev) {
        if (ev.key === "Escape" && this.state.mode === "point") {
            ev.stopImmediatePropagation();
            this.setMode("watch");
        } else if (ev.key === "Enter" && this.isWatching) {
            if (ev.target.closest?.(PALETTE)) {
                this.going = "?";
            } else if (ev.target.matches?.(".o_searchview_input") && ev.target.value) {
                this.close();
                this.write(readSearch(), ev.target);
            }
        }
    }

    onClick(target) {
        this.checkField();
        if (this.field && target.closest(LISTS_OF_FIELDS)) {
            // Its value is being chosen.
            return;
        }
        if (this.isInItsWindow()) {
            this.state.note = _t("What you do in this window is part of the last step.");
            return;
        }
        // An app or a menu: which one it is, is known when its screen opens.
        const xmlid = target.closest("[data-menu-xmlid]")?.dataset.menuXmlid;
        const isInside = target.closest(INSIDE) && !target.closest(PALETTE);
        this.going = xmlid || (isInside ? "" : "?");
        if (xmlid || (fieldAt(target) && !isPart(target))) {
            return;
        }
        this.close();
        const mark = readPress(target, this.fields);
        if (mark === undefined) {
            this.state.note = _t(
                "That couldn't be recorded. Explain it with «Say», or point at something nearby."
            );
        } else if (mark) {
            this.write(mark, target);
        }
    }

    check() {
        this.checkField();
        if (this.pending && now() - this.pending.at > SETTLED) {
            this.settle();
        }
    }

    /** The step that was going on is finished: something else begins. */
    close() {
        this.checkField();
        this.field = null;
        this.settle();
    }

    // ------------------------------------------------------------------- fields

    watchField(el) {
        const mark = readField(el, this.fields);
        const [selector] = mark.step.target;
        if (this.field?.selector === selector) {
            return;
        }
        this.close();
        this.field = {
            el,
            mark,
            selector,
            before: signatureOf(el),
            dialog: el.closest(".modal"),
            isWritten: false,
        };
    }

    /** A window that the field has opened: to search, or to create what is missing. */
    isInItsWindow() {
        const dialog = this.field && frontDialog();
        const isOther = dialog && dialog !== this.field.dialog;
        return Boolean(isOther) && !dialog.querySelector(PALETTE);
    }

    /** It is a step when its value changes. */
    checkField() {
        const { field } = this;
        if (!field || field.isWritten || !this.isWatching) {
            return;
        }
        const el = field.el.isConnected ? field.el : find([field.selector]);
        if (this.isInItsWindow() || (el && signatureOf(el) !== field.before)) {
            field.isWritten = true;
            this.write(field.mark, el);
        }
    }

    loadFields() {
        const model = this.action.currentController?.action.res_model;
        this.fields = {};
        if (model) {
            this.reader.loadFields(model).then((fields) => (this.fields = fields));
        }
    }

    // -------------------------------------------------------------------- steps

    write(mark, el) {
        const { state } = this;
        this.settle();
        const marks = addMark(toRaw(state.marks), mark);
        state.note = "";
        if (marks.length === state.marks.length && mark.kind !== "menu") {
            return;
        }
        this.pending = { position: marks.length - 1, before: signsNow(), at: now() };
        state.marks = marks;
        state.turn++;
        if (el?.isConnected) {
            this.flash(el);
        }
        this.save();
    }

    /** What Odoo has shown after the last click tells when its step goes on. */
    settle() {
        const { pending, state } = this;
        this.pending = null;
        if (pending) {
            const shown = signsNow().filter((sign) => !pending.before.includes(sign));
            state.marks = toRaw(state.marks).map((mark, position) =>
                position === pending.position ? settle(mark, shown) : mark
            );
            this.save();
        }
    }

    flash(el) {
        this.state.radius = radiusOf(el);
        this.state.box = highlightBox(el);
        browser.clearTimeout(this.flashTimer);
        this.flashTimer = browser.setTimeout(() => {
            if (this.state.mode !== "point" && !this.looking) {
                this.state.box = null;
            }
        }, FLASH);
    }

    // ------------------------------------------------------------------ screens

    onScreen() {
        this.loadFields();
        if (this.field && !this.field.el.isConnected) {
            // Another one with the same name can be in the new screen.
            this.field = null;
        }
        const { going } = this;
        this.going = "";
        if (this.state.mode !== "point" && !this.looking) {
            // What was lit is not there any more.
            this.state.box = null;
        }
        if (!going || !this.isWatching) {
            return;
        }
        const menu = this.menuOfScreen(going);
        if (menu) {
            this.goTo(menu);
        } else {
            this.state.note = _t("This screen isn't in any menu. Start from the task's menu.");
        }
    }

    goTo(menu) {
        this.close();
        if (!this.state.marks.length || this.state.marks.at(-1).kind === "menu") {
            // The guide is offered in the screen where the task begins.
            this.model = this.action.currentController?.action.res_model || "";
        }
        const step = { type: "navigate", menu: menu.xmlid };
        this.write({ kind: "menu", base: "open", label: menu.name, step });
    }

    /** The menu that opens the screen: the one that has been pressed, or the one it has. */
    menuOfScreen(xmlid) {
        const { id } = this.action.currentController?.action || {};
        const menus = this.menu.getAll().filter((menu) => menu.actionID && menu.xmlid);
        const app = this.menu.getCurrentApp()?.appID;
        const isIts = (menu) => menu.actionID === id;
        return (
            menus.find((menu) => menu.xmlid === xmlid) ||
            // An app has the action of its first menu: better the menu.
            menus.find((menu) => isIts(menu) && menu.appID === app && menu.id !== menu.appID) ||
            menus.find(isIts)
        );
    }

    // ----------------------------------------------------------------- pointing

    light(part) {
        const { state } = this;
        const el = part && find(part.target);
        state.label = el ? part.label : "";
        state.box = el ? highlightBox(el) : null;
        if (el) {
            state.radius = radiusOf(el);
        }
        return el;
    }

    choose(target) {
        const part = readPart(target, this.fields);
        const el = this.light(part);
        if (!el) {
            this.state.note = _t("That element couldn't be located again. Point at something nearby.");
            return;
        }
        this.looking = part.target;
        this.state.note = "";
        this.state.mode = "say";
    }

    // -------------------------------------------------------------- persistence

    save() {
        const { marks, given } = this.state;
        const recording = { marks, given, model: this.model, at: now() };
        browser.sessionStorage.setItem(STORE_KEY, JSON.stringify(recording));
    }

    /** The page was reloaded in the middle of a recording. */
    resume() {
        if (this.state.on) {
            return true;
        }
        let recording = null;
        try {
            recording = JSON.parse(browser.sessionStorage.getItem(STORE_KEY) || "null");
        } catch {
            return false;
        }
        // With nothing done yet, there is nothing to go on with.
        const isFresh = Boolean(recording) && now() - recording.at < STORE_LIFE;
        const goesOn = isFresh && stepsDone(recording) > 0;
        if (goesOn) {
            this.begin(recording);
        }
        return goesOn;
    }
}
