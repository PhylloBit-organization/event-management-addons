import { EventBus, reactive } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { rpcBus } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { completeGuide, stepsLeft } from "../core/guide";
import {
    asksForFile,
    boxOf,
    bringIntoView,
    clickSafely,
    closeUserMenu,
    exists,
    find,
    focusIsIn,
    foldedMenus,
    frontDialog,
    goesAway,
    hasUnsavedChanges,
    hasValue,
    highlightBox,
    isChoice,
    isChoosing,
    isReachable,
    isSafe,
    isTextBox,
    mainButton,
    menuChain,
    nextOnTheWay,
    openLists,
    OWN,
    prefersReducedMotion,
    radiusOf,
    valueText,
} from "./dom";

/**
 * Frog Guide Engine: runs the steps of a guide over the real screen.
 *
 * It never saves, confirms, posts nor deletes: it only clicks the closed list of
 * safe elements of dom.js, and any other button waits for the user. The steps of
 * a guide are the ones of its JSON (see readme/CONFIGURE.md).
 */

const STORE_KEY = "phyllobit_ai_assistant.guide";
// A guide left open longer than this does not come back after a reload.
const STORE_LIFE = 2 * 60 * 60 * 1000;

const LOST_AFTER = 7000;
// It was on the screen of the step and the user has gone to another one.
const AWAY_AFTER = 2500;
const SLOW_SERVER = 30000;
const OPTIONAL_AFTER = 1600;
// Without writing for this long, a value is taken as finished.
const STILL = 700;
// Before the frog clicks: the user sees first where it is going to do it.
const LOOK_FIRST = { teach: 1300, take: 550 };
// What Odoo takes at least to show something after a click.
const ANSWER = 1200;
// A window that opens can bring the list of the step: it draws it a bit later.
const OPENING = 600;
const HEARTBEAT = 450;
const STEADY = 90;
const BLINK = 260;

/** The records of the window that opens a field to choose its value. */
const CHOICES = [
    ".modal-body > .o_kanban_view .o_kanban_renderer",
    ".modal-body > .o_list_view .o_list_renderer",
];

const FIELD_SIDES = ["right", "left", "top", "bottom"];
const LIST_SIDES = ["right", "left", "bottom", "top"];
const BUTTON_SIDES = ["bottom", "right", "left", "top"];

const now = () => Date.now();

const sameBox = (a, b) =>
    ["x", "y", "width", "height"].every((side) => Math.abs(a[side] - b[side]) < 1);

/** The same menu or the same record: another view of it is not another screen. */
const sameScreen = (a, b) => a.actionId === b.actionId && a.model === b.model;

const EMPTY = {
    running: false,
    code: "",
    name: "",
    mode: "teach",
    position: 0,
    total: 0,
    // Grows with every new place of the frog: it jumps then, and not on a scroll
    turn: 0,
    // moving (looking for the element), step, aside (a dialog is open), lost,
    // away (another screen) or end
    phase: "",
    kind: "",
    text: "",
    // Why it is there, in small, and what stops the guide
    hint: "",
    note: "",
    mood: "idle",
    // The element in the light, in pixels of the window
    box: null,
    radius: 8,
    sides: BUTTON_SIDES,
    // Changes when a list opens: the frog and its bubble leave it in sight
    lists: "",
    dim: false,
    options: [],
    canDo: false,
    canNext: false,
    canSkip: false,
    canBack: false,
    canReturn: false,
    // It is in another screen on purpose
    canStay: false,
    // The next one is the end
    isLast: false,
};

export class GuideEngine {
    constructor(env, { action, menu, ui }) {
        this.env = env;
        this.action = action;
        this.menu = menu;
        this.ui = ui;
        this.bus = new EventBus();
        this.state = reactive({ ...EMPTY });
        this.guide = null;
        this.pendingCalls = 0;
        this.answered = 0;
        this.stopListening = [];
        this.check = this.check.bind(this);
        this.schedule = this.schedule.bind(this);
    }

    // ------------------------------------------------------------------ control

    /**
     * @param {Object} guide in the JSON format, with its steps
     * @param {Object} [options]
     * @param {"teach"|"take"} [options.mode] «Teach me» or «Take me»
     * @param {number} [options.position] step where it starts
     * @param {boolean} [options.resumed] the page was reloaded in the middle
     * @param {Object} [options.data] kept with the guide (the ID of its log)
     */
    start(guide, { mode = "teach", position = 0, resumed = false, data = {} } = {}) {
        if (this.state.running) {
            this.leave("replaced");
        }
        this.guide = guide = completeGuide(guide);
        this.left = stepsLeft(guide.steps);
        this.data = data;
        this.trail = [];
        this.place = null;
        this.astray = null;
        this.dialog = null;
        this.resumed = resumed;
        this.moved = position > 0;
        Object.assign(this.state, EMPTY, {
            running: true,
            turn: this.state.turn,
            code: guide.code,
            name: guide.name,
            mode,
            total: Math.max(0, ...this.left),
        });
        closeUserMenu();
        this.listen();
        if (!resumed) {
            this.trigger("started");
        }
        this.enter(position);
    }

    /** The user leaves the guide (or another one takes its place). */
    leave(reason = "left") {
        if (!this.state.running) {
            return;
        }
        const ended = this.state.phase === "end";
        const detail = { reason, step: this.step?.id, position: this.state.position };
        this.unlisten();
        this.forget();
        this.guide = this.step = this.el = null;
        const { code, turn } = this.state;
        Object.assign(this.state, EMPTY, { turn: turn + 1 });
        if (!ended) {
            this.trigger("left", { ...detail, code });
        }
        this.trigger("closed", { code, finished: ended });
    }

    next(target) {
        if (!this.step) {
            return;
        }
        this.trail.push(this.position);
        const goto = target || this.step.goto;
        const position = goto ? this.positionOf(goto) : this.position + 1;
        this.enter(position);
    }

    back() {
        const index = this.previous();
        if (index >= 0) {
            const position = this.trail[index];
            this.trail.length = index;
            this.enter(position);
        }
    }

    /** The last step of the trail that can be shown again on this screen. */
    previous() {
        return this.trail.findLastIndex((position) => {
            const step = this.guide.steps[position];
            if (step.type === "say" || step.type === "ask") {
                return true;
            }
            const isOver = step.wait_for?.length && step.wait !== "disappear";
            return step.type === "point" && !isOver && Boolean(find(step.target));
        });
    }

    skip() {
        this.trigger("skipped", { step: this.step.id });
        this.next();
    }

    choose(option) {
        if (option.goto_guide) {
            this.trigger("other-guide", { code: option.goto_guide });
            return;
        }
        this.next(option.goto);
    }

    /** «Do it for me», for the steps that write nothing. */
    doIt() {
        if (!this.state.canDo) {
            return;
        }
        if (this.step.type === "navigate") {
            this.goTo(this.chain.at(-1));
            return;
        }
        this.automatic = true;
        this.pressAt = 0;
        this.check();
    }

    /** The user went to another screen on purpose: the guide goes on there. */
    stay() {
        this.astray = null;
        this.wasSeen = false;
        this.lastSeen = now();
        this.show({ phase: "moving", text: "", box: null });
        this.check();
    }

    /** Back to the screen of the guide, and on from the step that can be done there. */
    async comeBack() {
        if (this.isBusyWithForm()) {
            return;
        }
        const { actionId, resId, view, appId } = this.astray || this.place || {};
        this.astray = null;
        this.show({ phase: "moving", mood: "jumping", text: "", box: null });
        const options = {
            clearBreadcrumbs: true,
            viewType: view,
            // The menus of its application come back too.
            onActionReady: () => appId && this.menu.setCurrentMenu(appId),
        };
        if (actionId && resId) {
            await this.action.doAction(actionId, { ...options, props: { resId } });
        } else if (actionId && view && view !== "form") {
            await this.action.doAction(actionId, options);
        } else {
            const start = this.guide.start?.menu;
            const chain = start && menuChain(this.menu, start);
            if (chain) {
                await this.menu.selectMenu(chain.at(-1));
            }
        }
        this.lookForPlace(now() + 5000);
    }

    lookForPlace(until) {
        if (!this.state.running) {
            return;
        }
        for (let position = this.position; position >= 0; position--) {
            const step = this.guide.steps[position];
            if (["point", "auto"].includes(step.type) && find(step.target)) {
                this.enter(position);
                return;
            }
        }
        if (now() < until) {
            browser.setTimeout(() => this.lookForPlace(until), 200);
            return;
        }
        this.enter(this.guide.steps.findIndex((step) => step.type !== "say"));
    }

    // -------------------------------------------------------------------- steps

    positionOf(id) {
        const position = this.guide.steps.findIndex((step) => step.id === id);
        return position < 0 ? this.guide.steps.length : position;
    }

    enter(position) {
        const step = this.guide.steps[position];
        this.position = position;
        this.step = step || { id: "end", type: "end", text: "" };
        this.el = null;
        this.opening = "";
        this.clicked = false;
        this.automatic = false;
        this.pressAt = 0;
        this.going = false;
        this.arrived = false;
        this.initial = null;
        this.lastInput = 0;
        this.lastSeen = now();
        this.goneAt = 0;
        this.wasSeen = false;
        this.enteredAt = now();
        this.isCalm = false;
        this.scrolledTo = null;
        this.looked = [];
        this.chain = null;
        this.save();
        this.state.position = this.state.total - this.left[position] + 1;
        const { type } = this.step;
        if (type === "end") {
            this.finish();
            return;
        }
        // «Take me» goes straight to the screen, without its introduction.
        if (type === "say" && this.state.mode === "take" && !this.moved) {
            this.next();
            return;
        }
        this.moved = true;
        if (type === "say" || type === "ask") {
            this.show({
                phase: "step",
                kind: type,
                text: this.step.text,
                mood: "talking",
                options: this.step.options,
                canNext: type === "say" && !this.step.wait_for.length,
                box: null,
            });
        } else {
            this.show({ phase: "moving", kind: type, text: "", box: null });
        }
        this.check();
    }

    show(changes) {
        if (changes.phase !== "moving") {
            this.state.turn++;
        }
        Object.assign(this.state, {
            hint: "",
            note: "",
            options: [],
            dim: false,
            canDo: false,
            canNext: false,
            canSkip: false,
            canReturn: false,
            canStay: false,
            canBack: this.previous() >= 0,
            isLast: this.left[this.position] === 1,
            ...changes,
        });
    }

    finish() {
        this.unlisten();
        this.forget();
        this.show({
            phase: "end",
            kind: "end",
            text: this.step.text || _t("Done!"),
            mood: this.step.mood || "celebrating",
            options: this.step.options || [],
            box: null,
            canBack: false,
        });
        this.state.position = this.state.total;
        this.trigger("finished");
    }

    // -------------------------------------------------------------- observation

    listen() {
        const listen = (target, type, handler, options) => {
            target.addEventListener(type, handler, options);
            this.stopListening.push(() => target.removeEventListener(type, handler, options));
        };
        const observer = new MutationObserver((mutations) => {
            if (mutations.some(({ target }) => !target.closest?.(OWN))) {
                this.schedule();
            }
        });
        observer.observe(document.body, {
            childList: true,
            subtree: true,
            attributes: true,
            attributeFilter: ["class", "style", "disabled", "aria-expanded"],
        });
        this.stopListening.push(() => observer.disconnect());
        listen(window, "scroll", this.schedule, { capture: true, passive: true });
        listen(window, "resize", this.schedule);
        listen(document, "click", (ev) => this.onClick(ev), true);
        listen(document, "keydown", (ev) => this.onKeydown(ev), true);
        listen(document, "input", (ev) => this.onInput(ev), true);
        listen(document, "change", this.schedule, true);
        listen(document, "focusin", (ev) => this.onFocus(ev), true);
        listen(document, "focusout", this.schedule, true);
        listen(this.env.bus, "ACTION_MANAGER:UI-UPDATED", ({ detail: mode }) => {
            // A menu can open the action of another one (a server action) or a dialog.
            this.arrived = Boolean(this.going);
            if (mode !== "new") {
                this.noticeStroll();
            }
            this.schedule();
        });
        listen(rpcBus, "RPC:REQUEST", () => this.pendingCalls++);
        listen(rpcBus, "RPC:RESPONSE", () => {
            this.pendingCalls = Math.max(0, this.pendingCalls - 1);
            this.answered = now();
            this.schedule();
        });
        // Some changes leave no trace in the page (a value set by code).
        const heartbeat = browser.setInterval(this.check, HEARTBEAT);
        this.stopListening.push(() => browser.clearInterval(heartbeat));
    }

    unlisten() {
        for (const stop of this.stopListening) {
            stop();
        }
        this.stopListening = [];
        this.pendingCalls = 0;
        browser.cancelAnimationFrame(this.frame);
        this.frame = null;
    }

    schedule() {
        if (!this.frame) {
            this.frame = browser.requestAnimationFrame(() => {
                this.frame = null;
                this.check();
            });
        }
    }

    onClick(ev) {
        const { step, el } = this;
        if (!step || ev.target.closest(OWN)) {
            return;
        }
        this.state.dim = false;
        if (step.type === "navigate") {
            this.onMenuClick(ev.target);
            return;
        }
        if (this.opening === "open") {
            this.looked.push(...this.foldedMenus().filter((menu) => menu.contains(ev.target)));
        }
        if (!["point", "auto"].includes(step.type) || this.opening || !el) {
            return;
        }
        // Going into the box of a search opens nothing yet.
        const isAnswer = step.wait !== "appear" || !isTextBox(ev.target);
        if (isAnswer && this.isOfStep(ev.target)) {
            this.clicked = now();
            // After Odoo has answered to the click.
            browser.setTimeout(this.check, 60);
        }
    }

    /**
     * Any element of the step counts: the frog points at the first card, and the user
     * can open another one.
     */
    isOfStep(target) {
        return this.el.contains(target) || this.step.target.some((s) => closest(target, s));
    }

    /** A search box opens with Enter what it finds: as good as pressing it. */
    onKeydown(ev) {
        const { step, el } = this;
        const isPoint = step?.type === "point" && step.wait === "appear";
        if (ev.key === "Enter" && isPoint && el && !this.opening) {
            if (isTextBox(ev.target) && this.isOfStep(ev.target)) {
                this.clicked = now();
            }
        }
    }

    /** The user has pressed the last menu of the way: the screen is coming. */
    onMenuClick(target) {
        const xmlid = target.closest("[data-menu-xmlid]")?.dataset.menuXmlid;
        if (this.chain && xmlid === this.chain.at(-1).xmlid) {
            this.going = now();
            this.wait();
        }
    }

    onInput(ev) {
        if (this.el && focusIsIn(this.el) && !ev.target.closest(OWN)) {
            this.lastInput = now();
            this.state.dim = false;
        }
    }

    onFocus(ev) {
        // The user is on it: the light has done its work and the lists must be seen.
        if (this.el && !ev.target.closest(OWN) && focusIsIn(this.el)) {
            this.state.dim = false;
        }
        this.schedule();
    }

    // -------------------------------------------------------------------- check

    /** Looks at the screen and decides: called on every change, so it must be light. */
    check() {
        const { step, state } = this;
        if (!state.running || !step || state.phase === "end") {
            return;
        }
        if (step.type === "navigate") {
            this.checkNavigate();
        } else if (step.type === "point" || step.type === "auto") {
            this.checkElement();
        } else if (step.wait_for.length && exists(step.wait_for)) {
            this.next();
        } else if (step.target.length) {
            const el = find(step.target);
            if (el) {
                this.lightUp(el);
            }
        }
    }

    /**
     * Another screen that the step has not opened: the user has gone there. Many
     * elements are in every screen (a search, «New»), so the guide cannot go on there.
     */
    noticeStroll() {
        const { step, place } = this;
        const isShowing = ["point", "auto"].includes(step?.type) && this.wasSeen && this.isCalm;
        // The value of a field and what is only looked at do not open anything.
        const isOpening = this.clicked && !["value", "next"].includes(step?.wait);
        if (isShowing && !isOpening && !this.astray && !sameScreen(place, this.screen())) {
            this.astray = place;
        }
    }

    isAstray() {
        if (this.astray && sameScreen(this.astray, this.screen())) {
            this.astray = null;
        }
        return Boolean(this.astray);
    }

    checkElement() {
        const { step } = this;
        // What the step before has opened is already here.
        const quiet = now() - Math.max(this.enteredAt, this.answered);
        this.isCalm ||= !this.pendingCalls && quiet > ANSWER;
        if (this.isAstray()) {
            if (this.state.phase !== "away") {
                this.getLost(true);
            }
            return;
        }
        if (this.isDone()) {
            this.next();
            return;
        }
        let el = find(step.target);
        let way = "";
        if (el) {
            this.looked = [];
        } else {
            ({ el, way } = this.detour());
        }
        if (!el) {
            this.missing();
            return;
        }
        const arrived = this.follow(el, way);
        if (this.el !== el) {
            // It is still moving: the frog waits for it.
            return;
        }
        let automatic =
            this.automatic || step.type === "auto" || (this.isTaking() && step.auto_allowed);
        if (automatic && !isSafe(el)) {
            // The user has to press it.
            this.automatic = automatic = false;
            if (goesAway(el)) {
                this.isBusyWithForm();
            }
        }
        if (automatic && !step.user_only && !this.clicked) {
            if (arrived && !this.automatic) {
                const pause = LOOK_FIRST[this.state.mode];
                this.pressAt = now() + pause;
                browser.setTimeout(this.check, pause + 10);
            }
            if (now() >= this.pressAt) {
                this.press(el, way);
            }
            return;
        }
        if (step.wait === "value" && !way) {
            this.state.canNext = hasValue(el);
        }
        this.checkAnswer();
    }

    /** Pressed: a menu closes then, and what it opens is on its way. */
    isAnswering() {
        const quiet = now() - Math.max(this.clicked, this.answered);
        return Boolean(this.clicked) && (this.pendingCalls > 0 || quiet < ANSWER);
    }

    /** How to get to the element of the step when it is not in sight yet. */
    detour() {
        const ways = { choose: () => this.listToChoose() };
        if (!this.isAnswering()) {
            ways.open = () => find(this.step.open) || this.menuToLook();
            ways.finish = () => this.wayOut();
        }
        for (const way in ways) {
            const el = ways[way]();
            if (el) {
                return { el, way };
            }
        }
        return { el: null, way: "" };
    }

    /** The window where a field is chosen: on a phone, and with «Search More…». */
    listToChoose() {
        const isField = this.step.target.some((selector) => selector.includes(".o_field_widget"));
        return isField && this.wasSeen ? find(CHOICES) : null;
    }

    foldedMenus() {
        return foldedMenus(this.step.target, this.ui.isSmall);
    }

    /** The menu that can have the button inside. Each one is opened once: it is there or not. */
    menuToLook() {
        return this.foldedMenus().find((el) => !this.looked.includes(el) && isReachable(el));
    }

    /** The step is behind the dialog where the guide was working: that one goes first. */
    wayOut() {
        const dialog = frontDialog();
        if (!dialog || dialog !== this.dialog) {
            return null;
        }
        const isBehind = exists(this.step.target) || this.foldedMenus().length;
        return isBehind ? mainButton(dialog) : null;
    }

    press(el, way) {
        if (this.pressed && now() - this.pressed < 900) {
            return;
        }
        this.pressed = now();
        clickSafely(el);
        if (!way) {
            this.clicked = now();
        }
        browser.setTimeout(this.check, 120);
    }

    /** Nothing in the light while Odoo brings the next screen. */
    wait() {
        this.el = null;
        this.show({ phase: "moving", mood: "thinking", text: "", box: null });
    }

    /** The condition of the step to go on is fulfilled. */
    isDone() {
        const { step, el } = this;
        if (step.wait === "appear") {
            return exists(step.wait_for.length ? step.wait_for : step.target);
        }
        if (step.wait === "disappear") {
            return this.wasSeen && !exists(step.wait_for) && now() - this.lastSeen < LOST_AFTER;
        }
        if (step.wait === "value") {
            return Boolean(el?.isConnected) && !this.opening && this.isFilled(el);
        }
        if (step.wait_for.length) {
            return exists(step.wait_for);
        }
        return Boolean(this.clicked) && step.wait !== "next";
    }

    isFilled(el) {
        const text = valueText(el);
        if (this.initial === null || !hasValue(el) || isChoosing()) {
            return false;
        }
        if (text === this.initial && this.initialFilled) {
            // It already had a value: the user says if it is right («Next»).
            return false;
        }
        const still = now() - this.lastInput > STILL;
        // A text ends when the user leaves it; a choice, when it is chosen.
        return still && (isChoice(el) || !focusIsIn(el));
    }

    /** After the click something had to appear, and it has not. */
    checkAnswer() {
        const { step, el } = this;
        const waiting = this.clicked && step.wait_for.length && !this.pendingCalls;
        const isLate = waiting && now() - this.clicked > 5000;
        // Choosing a file takes its time.
        if (isLate && !frontDialog() && !(el && asksForFile(el))) {
            this.clicked = false;
            this.state.note = _t("Odoo needs something else. Check it and press again.");
        }
    }

    missing() {
        const waited = now() - this.lastSeen;
        const { step, state } = this;
        if (this.el && state.phase === "step") {
            // Odoo draws a form again when a value changes: it comes back at once.
            if (!this.goneAt) {
                this.goneAt = now();
                browser.setTimeout(this.check, BLINK + 10);
            }
            if (now() - this.goneAt < BLINK) {
                return;
            }
            this.wait();
        }
        if (this.pendingCalls > 0 && waited < SLOW_SERVER) {
            return;
        }
        if (this.isInOtherDialog()) {
            if (waited < OPENING || this.isAnswering()) {
                return;
            }
            // The user is in another window: the guide waits aside.
            this.lastSeen = now();
            if (state.phase !== "aside" && this.wasSeen) {
                this.show({
                    phase: "aside",
                    text: _t("Finish here and we'll carry on."),
                    mood: "idle",
                    box: null,
                });
            }
            return;
        }
        if (step.optional && waited > OPTIONAL_AFTER) {
            this.next(step.otherwise);
            return;
        }
        if (["lost", "away"].includes(state.phase)) {
            return;
        }
        const away =
            this.wasSeen &&
            this.place &&
            (this.isHomeOpen() || this.screen().key !== this.place.key);
        if (waited > (away ? AWAY_AFTER : LOST_AFTER)) {
            this.getLost(away || this.resumed);
        }
    }

    /** A dialog is open, and it is not the one where the guide is working. */
    isInOtherDialog() {
        const dialog = frontDialog();
        const isOwn =
            dialog === this.dialog || this.step.target.some((s) => /\.(modal|o_dialog)\b/.test(s));
        return Boolean(dialog) && !isOwn;
    }

    getLost(away) {
        const text = away
            ? _t("Shall we pick up where we left off?")
            : _t("I can't find the next step on this screen.");
        this.show({
            phase: away ? "away" : "lost",
            text,
            mood: "confused",
            box: null,
            canSkip: !away,
            canReturn: Boolean(this.place?.actionId || this.guide.start?.menu),
            canStay: Boolean(this.astray),
        });
        this.resumed = false;
        this.trigger("lost", { step: this.step.id, away: Boolean(away) });
    }

    /**
     * Moves the light to an element. Returns true when it is a new one.
     *
     * @param {HTMLElement} el
     * @param {""|"open"|"choose"|"finish"} way it is not the element of the step, but the
     *   one that opens its place, the list where its value is chosen or the button that
     *   finishes the dialog in front of it
     */
    follow(el, way) {
        this.lastSeen = now();
        this.goneAt = 0;
        const { step, state } = this;
        const isOther = way !== this.opening || state.phase !== "step";
        const isNew = isOther || el !== this.el;
        if (isNew && !this.isStill(el)) {
            return false;
        }
        if (isNew && !isOther && this.el && state.box && sameBox(state.box, highlightBox(el))) {
            // The same one, that Odoo has drawn again.
            this.el = el;
            this.dialog = el.closest(".modal");
            return false;
        }
        if (isNew) {
            this.el = el;
            this.opening = way;
            this.resumed = false;
            this.wasSeen = true;
            // Only the first time: a field can be drawn again when it gets its value.
            if (!way && this.initial === null) {
                this.initial = valueText(el);
                this.initialFilled = hasValue(el);
            }
            this.place = this.screen();
            this.dialog = el.closest(".modal");
            this.show({
                phase: "step",
                kind: step.type,
                text: this.textOf(way),
                mood: "pointing",
                sides: this.sidesOf(el),
                // In a review, the page is read and there is nothing to skip.
                dim: !step.review && !focusIsIn(el),
                canDo: Boolean(step.auto_allowed) && !step.user_only && isSafe(el),
                canNext: !way && step.wait === "next",
                canSkip: Boolean(step.optional) && !step.review,
            });
        }
        this.lightUp(el);
        return isNew;
    }

    textOf(way) {
        const texts = {
            open: _t("First, open this."),
            choose: _t("Choose it from this list. You can search at the top."),
            finish: _t("Finish with this window and we'll carry on."),
        };
        return texts[way] || this.step.text;
    }

    /**
     * The element does not move any more (a scroll, a dialog that opens): the frog
     * does not jump to a place that will not be the one.
     */
    isStill(el) {
        if (this.scrolledTo !== el) {
            this.scrolledTo = el;
            bringIntoView(el, !prefersReducedMotion());
        }
        const box = boxOf(el);
        const { last } = this;
        if (last && last.el === el && sameBox(last.box, box)) {
            return now() - last.at >= STEADY;
        }
        this.last = { el, box, at: now() };
        browser.setTimeout(this.check, STEADY + 10);
        return false;
    }

    lightUp(el) {
        const box = highlightBox(el);
        if (!this.state.box || !sameBox(this.state.box, box)) {
            this.state.radius = radiusOf(el);
            this.state.box = box;
        }
        const lists = openLists()
            .map((list) => Object.values(list).map(Math.round).join())
            .join(";");
        if (this.state.lists !== lists) {
            this.state.lists = lists;
        }
    }

    sidesOf(el) {
        if (el.closest(".o-dropdown--menu, .o_phyllobit_sidebar, .o_app_menu_sidebar")) {
            return LIST_SIDES;
        }
        return el.closest(".o_field_widget, .o_data_row") ? FIELD_SIDES : BUTTON_SIDES;
    }

    isTaking() {
        return this.state.mode === "take";
    }

    // --------------------------------------------------------------- navigation

    checkNavigate() {
        const { step } = this;
        if (!step.menu) {
            this.openAction(step.action);
            return;
        }
        this.chain ??= menuChain(this.menu, step.menu);
        if (!this.chain) {
            this.missing();
            return;
        }
        const entry = this.chain.at(-1);
        if (this.arrived || this.isAt(entry)) {
            this.next();
            return;
        }
        if (this.going) {
            if (now() - this.going > LOST_AFTER && !this.pendingCalls) {
                this.going = false;
            }
            return;
        }
        if (this.isTaking() && this.goTo(entry)) {
            return;
        }
        const way = nextOnTheWay(this.chain, this.isInApp(this.chain[0]));
        if (!way) {
            this.missing();
            return;
        }
        const isNew = this.follow(way.el, "");
        if (isNew) {
            this.state.text = this.textOfWay(way);
            this.state.hint = step.text;
            this.state.canDo = !hasUnsavedChanges();
        }
    }

    /** An action that is in no menu: there is no way to show, so it just opens it. */
    async openAction(action) {
        if (this.going) {
            return;
        }
        if (this.isBusyWithForm()) {
            this.show({ phase: "step", text: this.step.text, mood: "talking", box: null });
            this.isBusyWithForm();
            return;
        }
        this.going = now();
        const { step } = this;
        this.show({ phase: "moving", mood: "jumping", text: "", box: null });
        await this.action.doAction(action, { clearBreadcrumbs: true });
        if (this.step === step) {
            this.next();
        }
    }

    textOfWay({ kind, menu }) {
        const texts = {
            apps: _t("Open the apps menu."),
            app: _t("Open %s.", menu.name),
            section: _t("Open the menu %s.", menu.name),
            more: _t("Open this menu: the options that didn't fit are here."),
            entry: _t("Choose %s.", menu.name),
        };
        return texts[kind];
    }

    /** The apps are in sight, over the screen (the home of the Phyllobit theme). */
    isHomeOpen() {
        return document.body.classList.contains("o_phyllobit_home_open");
    }

    isInApp(app) {
        return !this.isHomeOpen() && this.menu.getCurrentApp()?.xmlid === app.xmlid;
    }

    isAt(menu) {
        if (this.isHomeOpen()) {
            return false;
        }
        const controller = this.action.currentController;
        if (!controller) {
            return false;
        }
        // The action that a server action opens keeps its path.
        const { id, path } = controller.action;
        if (id !== menu.actionID && !(path && path === menu.actionPath)) {
            return false;
        }
        // Inside a record of that list it is not there yet.
        const view = controller.props?.type;
        const first = controller.action.views?.[0]?.[1];
        return view !== "form" || first === "form";
    }

    /** Opens a menu. False when a form would be saved by leaving it. */
    goTo(menu) {
        if (this.isBusyWithForm()) {
            return false;
        }
        this.going = now();
        this.show({ phase: "moving", mood: "jumping", text: "", box: null });
        this.menu.selectMenu(menu);
        return true;
    }

    isBusyWithForm() {
        if (!hasUnsavedChanges()) {
            return false;
        }
        this.state.note = _t("You have unsaved changes here. Save or discard them first.");
        return true;
    }

    /** The current screen: model, view, record and application. */
    screen() {
        const controller = this.action.currentController;
        const action = controller?.action || {};
        const model = action.res_model || action.tag || "";
        const view = controller?.props?.type || "";
        return {
            key: `${model}/${view}`,
            model: action.res_model || "",
            view,
            resId: (view === "form" && controller.currentState?.resId) || false,
            actionId: action.id || false,
            appId: this.menu.getCurrentApp()?.id || false,
        };
    }

    // -------------------------------------------------------------- persistence

    save() {
        if (!this.guide || this.state.phase === "end") {
            return;
        }
        const run = {
            code: this.guide.code,
            // A guide made by the AI is not in the catalog: it goes whole.
            guide: this.guide.temporary ? this.guide : null,
            mode: this.state.mode,
            position: this.position,
            data: { id: this.data.id, lost: this.data.lost, isTrial: this.data.isTrial },
            at: now(),
        };
        browser.sessionStorage.setItem(STORE_KEY, JSON.stringify(run));
    }

    forget() {
        browser.sessionStorage.removeItem(STORE_KEY);
    }

    /** The guide that was running before the page was reloaded. */
    stored() {
        try {
            const run = JSON.parse(browser.sessionStorage.getItem(STORE_KEY) || "null");
            return run && now() - run.at < STORE_LIFE ? run : null;
        } catch {
            return null;
        }
    }

    trigger(name, detail = {}) {
        this.bus.trigger(name, { code: this.guide?.code, data: this.data, ...detail });
    }
}

function closest(el, selector) {
    try {
        return el.closest(selector);
    } catch {
        return null;
    }
}

export const frogGuideService = {
    dependencies: ["action", "menu", "ui"],
    start(env, services) {
        return new GuideEngine(env, services);
    },
};

registry.category("services").add("frog_guide", frogGuideService);
