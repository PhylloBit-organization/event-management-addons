import { reactive } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";
import { isOrder, isToSave } from "../core/orders";
import { PLACE } from "../core/places";
import { decide, intentOf } from "../core/router";
import { forTheAi } from "../core/screen_text";
import { hasUnsavedChanges } from "../engine/dom";
import { fillForm } from "../engine/form_filler";
import { formIn, isOpen } from "../engine/open_form";
import { buildReview, buildSteps, TOUR } from "../engine/tour";
import { talkOf } from "./talk_texts";

// The number grows when a message changes its shape: the old ones are not read.
const STORE_KEY = "phyllobit_ai_assistant.chat.2";
// The server remembers a conversation for this long, and so does the browser.
const STORE_LIFE = 60 * 60 * 1000;
const MAX_MESSAGES = 40;
// Also an e-mail or an order, pasted to prepare something with it.
export const MAX_QUESTION = 4000;
const MAX_CLOSE = 3;
const MAX_PLACES = 2;
const MAX_EXAMPLES = 2;
// The guide where the frog introduces itself
const WELCOME = "welcome";
// The sentence of the frog is read before it jumps.
const READ_FIRST = 1300;
// After this, it says that it is still looking.
const SLOW = 3500;
// A figure that is seen before asking for it is worked out again after this.
const FRESH = 5 * 60 * 1000;
// What an empty form takes to open, at most.
const OPENING = 8000;
const LOOK_EVERY = 100;

const NOTHING = { close: [], places: [] };
const copy = (value) => JSON.parse(JSON.stringify(value));
const codesOf = (items) => items.map(({ code }) => code);
const isFigure = (item) => item?.kind === "query";

/**
 * A conversation with the frog. What it knows by itself (a guide, a menu, one of the
 * quick figures) is answered here, at once and for free; the rest goes to the server.
 */
export class Chat {
    constructor(assistant, { action, menu, ui }) {
        this.assistant = assistant;
        this.action = action;
        this.menu = menu;
        this.ui = ui;
        this.state = reactive({
            // The conversation is in sight, and not the home of the panel
            open: false,
            // {id, from: "user"|"frog", text, question, route, cards, guides, figures,
            //  places, isFigure, next, filled, hint, act, isGuess, canRetry, rating}. The
            //  guides, figures and places are codes. isFigure: the figures go before the
            //  others. next: what can be asked after it. filled: what has been written in
            //  a form (engine/form_filler.js)
            messages: [],
            // "", "soon" or "long": how long the user has been waiting
            waiting: "",
            // What it is doing meanwhile, when it is more than thinking
            doing: "",
            // Grows with every answer: the frog says it
            beat: 0,
            letters: 0,
            isLost: false,
            // A mood of the frog for the last answer, instead of only talking
            gesture: "",
            // Of the quick questions, before asking them: {code: {text, at}}
            figures: {},
        });
        this.logs = new Map();
        this.start();
        this.restore();
    }

    start() {
        const random = Math.random().toString(36).slice(2, 12);
        this.conversation = `${Date.now().toString(36)}${random}`;
        this.lastId = 0;
    }

    /** Forget everything that has been said. */
    clear() {
        this.stop();
        this.start();
        Object.assign(this.state, { messages: [], open: false, beat: 0 });
        Object.assign(this.state, { isLost: false, gesture: "" });
        browser.sessionStorage.removeItem(STORE_KEY);
    }

    // ------------------------------------------------------------- the questions

    /** @param {string} text what the user has written */
    async ask(text) {
        const question = String(text || "")
            .trim()
            .slice(0, MAX_QUESTION);
        if (!question || this.state.waiting) {
            return;
        }
        this.cancel();
        this.add({ from: "user", text: question });
        this.state.open = true;
        if (this.saveSaid(question)) {
            return;
        }
        await this.assistant.load();
        const { indexes, threshold } = this.assistant;
        const answer = decide(question, indexes, threshold, this.app);
        const isTalk = answer.kind === "talk";
        if (isTalk && !this.isForTheAi(answer.talk)) {
            this.talk(question, answer.talk);
        } else if (!isTalk && this.isWork(question)) {
            await this.askServer(question, this.near(question));
        } else if (answer.kind === "screen") {
            await this.explainScreen(question, answer);
        } else if (answer.kind === "guide") {
            this.answerHere(question, {
                text: _t("I can teach you step by step, or take you straight there."),
                guides: codesOf(answer.items),
                isGuess: true,
            });
        } else if (answer.kind === "query") {
            await this.figure(answer.items[0].code, question);
        } else if (answer.kind === "place") {
            this.goSomewhere(question, answer);
        } else if (answer.kind === "choose") {
            this.choose(question, answer.items);
        } else {
            await this.askServer(question, answer);
        }
    }

    /** Its name, a joke, a thank you: it answers as the character that it is. */
    talk(question, kind) {
        const { assistant } = this;
        const about = { ...assistant.about, canFill: assistant.canFill };
        const { text, gesture, isOffer, hasFigures, menus } = talkOf(kind, about);
        // With some figures next to them, one guide of this screen is enough.
        const here = codesOf(assistant.guidesHere()).slice(0, hasFigures ? 1 : MAX_CLOSE);
        const first = kind === "about" ? [WELCOME, TOUR] : [TOUR];
        const guides = isOffer ? [...new Set([...first, ...here])] : [];
        const figures = hasFigures ? codesOf(assistant.examples(MAX_EXAMPLES)) : [];
        const places = menus.map((xmlid) => PLACE + xmlid);
        this.answerHere(question, { text, gesture, guides, figures, places });
        if (kind === "quiet") {
            assistant.setQuiet(true);
        }
    }

    /** The last thing that the AI has said ends with a question, or only has one. */
    hasAsked(expression) {
        const last = this.state.messages.filter(({ from }) => from === "frog").at(-1);
        return this.assistant.hasAi && last?.route === "ai" && expression.test(last.text);
    }

    /** «I'm lost» and «that's not it» are better answered by who can read the screen. */
    isForTheAi(kind) {
        const kinds = this.hasAsked(/\?\s*$/) ? ["lost", "sorry", "ok"] : ["lost", "sorry"];
        return this.assistant.hasAi && kinds.includes(kind);
    }

    /** «Make me an invoice», or the answer to what the AI has asked: only the AI does it. */
    isWork(question) {
        const isReply = this.hasAsked(/\?/) && !["guide", "data"].includes(intentOf(question));
        return isReply || (this.assistant.canFill && isOrder(question));
    }

    /** What to write in each field, the AI knows better; what there is, the frog. */
    async explainScreen(question, { isFilling }) {
        if (isFilling && this.assistant.hasAi) {
            await this.askServer(question);
            return;
        }
        const here = this.assistant.guidesHere().slice(0, MAX_CLOSE);
        this.answerHere(question, {
            text: _t("I'll show you this screen, part by part."),
            guides: [TOUR, ...codesOf(here)],
            isGuess: true,
        });
    }

    /** «Take me to the bills» goes there; with only its name, it says where it is. */
    goSomewhere(question, { items, isGoing }) {
        const [first, ...others] = items;
        const isBlocked = hasUnsavedChanges();
        const goes = isGoing && !others.length && !isBlocked;
        let text = _t("It's in this menu.");
        if (others.length) {
            text = _t("There are several with that name. Which one is it?");
        } else if (goes) {
            text = _t("Opening it. If you like, I can show you the way too.");
        }
        const hint = isGoing && isBlocked ? this.unsaved : "";
        this.answerHere(question, { text, hint, places: codesOf(items), isGuess: true });
        if (goes) {
            this.go({ kind: "menu", xmlid: first.xmlid });
        }
    }

    /** Two or three that fit just as well: the user says which one. */
    choose(question, items) {
        const kindOf = (wanted) => codesOf(items.filter(({ kind }) => kind === wanted));
        this.answerHere(question, {
            text: _t("Which one do you mean?"),
            guides: kindOf("guide"),
            figures: kindOf("query"),
            isFigure: isFigure(items[0]),
            isGuess: true,
        });
    }

    /**
     * One of the quick questions: Odoo works it out, without the AI.
     *
     * @param {string} code
     * @param {string} [question] what the user has written, if it was not its name
     * @param {{name: string}} [trial] a question that is being written: nobody asks it
     */
    async figure(code, question = "", trial = null) {
        const item = trial || this.assistant.figureOf(code);
        if (!item || this.state.waiting) {
            return;
        }
        this.cancel();
        if (!question) {
            this.add({ from: "user", text: item.name });
            this.state.open = true;
        }
        const { result, problem } = await this.wait("/phyllobit_ai/query", { code });
        if (result) {
            const { title, figure, criterion } = result;
            const message = { cards: [result], figure: code, isGuess: Boolean(question) };
            if (trial) {
                // What was worked out before is of the old version.
                delete this.state.figures[code];
                this.answer({ question: item.name, route: "local", ...message });
                return;
            }
            this.answerHere(question || item.name, message, `${title}: ${figure}. ${criterion}`);
        } else if (problem !== "stopped") {
            this.answer({ text: problem || this.failure, isLost: true });
        }
    }

    /**
     * @param {string} question
     * @param {Object} [near] what the browser has found that looks like it
     */
    async askServer(question, near = NOTHING) {
        const { assistant } = this;
        if (!assistant.hasAi) {
            this.offerNear(question, near);
            return;
        }
        this.work("");
        const screen = await this.look();
        const { result, problem } = await this.askAi(question, screen);
        if (problem === "stopped") {
            return;
        }
        if (result?.status !== "ok") {
            const canRetry = !result || result.status === "error";
            this.offerNear(question, near, { ...result, canRetry });
            return;
        }
        await this.settle(question, result, screen);
    }

    /** The screen in front of the user. Without it, the question is answered all the same. */
    async look() {
        try {
            return await this.assistant.reader.read();
        } catch (error) {
            console.warn("Phyllobit AI Assistant: the screen could not be read.", error);
            return { model: "", view: "", title: "", place: "", parts: [], form: null };
        }
    }

    /** @param {number} [follows] the answer that has opened the form where it goes on */
    askAi(question, screen, follows) {
        const { conversation } = this;
        const place = forTheAi(screen, this.menu.getCurrentApp()?.name);
        const more = follows ? { follows } : {};
        const params = { question, conversation, screen: place, ...more };
        return this.wait("/phyllobit_ai/chat", params);
    }

    /** What the AI has answered: what it says and what has to be done. */
    async settle(question, result, screen) {
        const { act } = result;
        if (act?.kind === "new") {
            await this.prepare(question, result);
        } else if (act?.kind === "fill") {
            await this.fill(question, result, screen);
        } else {
            this.perform(act, this.answerOfAi(question, result), screen);
        }
    }

    answerOfAi(question, { text, cards = [], next = [], log_id: logId }, more = {}) {
        const message = this.answer({ question, text, cards, next, route: "ai", ...more });
        this.logs.set(message.id, logId);
        return message;
    }

    /** Without the AI, or when it cannot: what looks most like the question. */
    offerNear(question, near, { text = "", canRetry = false, log_id: logId = null } = {}) {
        const close = near.close.slice(0, MAX_CLOSE);
        const kindOf = (wanted) => codesOf(close.filter(({ kind }) => kind === wanted));
        const offer = {
            guides: kindOf("guide"),
            figures: kindOf("query"),
            places: codesOf(near.places.slice(0, MAX_PLACES)),
        };
        const has = Object.values(offer).some((codes) => codes.length);
        offer.isFigure = isFigure(close[0]);
        let said = has
            ? _t("I'm not sure I understood you. Is it one of these?")
            : _t("I haven't found an answer to that. Try other words, or let me show you this screen.");
        if (canRetry) {
            said = has
                ? _t("I couldn't work that out just now. One of these may help:")
                : this.failure;
        }
        if (!has) {
            offer.guides = [TOUR];
        }
        const message = { question, text: text || said, ...offer, canRetry, isLost: true };
        if (logId) {
            this.logs.set(this.answer(message).id, logId);
        } else {
            // Nobody has written it down yet: a question without an answer.
            this.answerHere(question, message, "");
        }
    }

    get failure() {
        return _t("I couldn't get the answer just now. Please try again in a moment.");
    }

    // ------------------------------------------------------- what it does in a form

    /**
     * «Make me an invoice»: an empty one is opened and the AI, which can see its fields
     * then, goes on there. Its answer is the second one: the first is only the way.
     */
    async prepare(question, { act, text, log_id: logId }) {
        if (hasUnsavedChanges()) {
            // Leaving would make Odoo save them: only the user does that.
            const later = { act: { ...act, follows: logId }, hint: this.unsaved };
            this.answerOfAi(question, { text, log_id: logId }, later);
            return;
        }
        const isStopped = this.work(text || _t("Opening the form…"));
        const isReady = await this.openEmpty(act);
        const screen = await this.look();
        if (isStopped()) {
            this.rest();
            return;
        }
        if (!isReady || !screen.form) {
            this.rest();
            const sorry = _t("I couldn't open that form. You can open it yourself and ask me there.");
            this.answer({ question, text: sorry, isLost: true });
            return;
        }
        this.work(_t("Preparing it…"));
        const { result, problem } = await this.askAi(question, screen, logId);
        if (result?.status === "ok") {
            await this.settle(question, result, screen);
        } else if (problem !== "stopped") {
            const sorry = result?.text || _t("The form is open, but I couldn't prepare it just now.");
            this.answer({ question, text: sorry, canRetry: true, isLost: true });
        }
    }

    /** What could not begin before, because something had to be saved first. */
    async goOn({ id, question, act }) {
        const { messages } = this.state;
        const index = messages.findIndex((message) => message.id === id);
        if (index >= 0 && !this.state.waiting) {
            const { text } = messages[index];
            messages.splice(index, 1);
            await this.prepare(question, { act, text, log_id: act.follows });
        }
    }

    /** @returns {Promise<boolean>} the user has the empty form in front */
    async openEmpty({ xmlid }) {
        const menu = this.menu.getAll().find((one) => one.xmlid === xmlid);
        if (!menu?.actionID) {
            return false;
        }
        const isReady = () => {
            const area = document.querySelector(".o_action_manager");
            return Boolean(area && formIn(area)?.model.root.isNew);
        };
        try {
            // As the user does it: the list, and «New». Discarding it comes back to the list.
            await this.menu.selectMenu(menu);
            await this.action.switchView("form", { resId: false });
        } catch (error) {
            console.warn("Phyllobit AI Assistant: the form could not be opened.", error);
            return false;
        }
        for (let left = OPENING; left > 0 && !isReady(); left -= LOOK_EVERY) {
            await new Promise((resolve) => browser.setTimeout(resolve, LOOK_EVERY));
        }
        return isReady();
    }

    /** It writes in the form what the AI has prepared: the user sees it being written. */
    async fill(question, result, { form, parts }) {
        if (!form || !isOpen(form)) {
            const text = _t("That form is no longer open. Ask me again and I'll prepare a new one.");
            this.answerOfAi(question, { ...result, text }, { isLost: true });
            return;
        }
        const { conversation } = this;
        const isStopped = this.work(_t("Writing it in the form…"));
        const lists = parts.filter(({ lines }) => lines?.length);
        const known = Object.fromEntries(lists.map(({ name, lines }) => [name, lines]));
        const filled = await fillForm(form, result.act, { known, isStopped });
        this.rest();
        this.form = form;
        if (conversation !== this.conversation) {
            // The user has begun another one meanwhile.
            return;
        }
        const hasSome = filled.fields.length || filled.lines.length;
        let { text } = result;
        if (!hasSome) {
            text = filled.isStopped
                ? _t("I've stopped: nothing has been written.")
                : _t("I couldn't write it in the form:");
        } else if (filled.isStopped) {
            text = _t("I've stopped. This is what I had already written:");
        }
        this.answerOfAi(question, { ...result, text }, { filled, isLost: !hasSome });
        if (hasSome && this.ui.isSmall) {
            // On a phone the panel covers the form.
            await this.review();
        }
    }

    /** The form where the last thing was written, while there is something to save in it. */
    get toSave() {
        const { form } = this;
        const isThere = form && isOpen(form) && form.model.root.dirty;
        // A window has its own button, and it does more than saving: it sends, it creates…
        return isThere && !form.env.inDialog ? form : null;
    }

    /**
     * The user presses «Save» under what has been written: it is the button of the form,
     * with all that Odoo checks. Nobody else calls it.
     */
    async keep(message) {
        const form = this.toSave;
        if (!form || this.state.waiting) {
            await this.review(message);
            return;
        }
        this.work(_t("Saving it…"));
        let isSaved = false;
        try {
            isSaved = await form.saveButtonClicked();
        } catch (error) {
            console.warn("Phyllobit AI Assistant: Odoo has not saved it.", error);
        }
        this.rest();
        if (isSaved === false || form.model.root.dirty) {
            message.hint = _t("Odoo hasn't saved it: something is missing or isn't right.");
            await this.review();
            return;
        }
        message.kept = form.model.root.data.display_name || _t("Saved");
        message.hint = "";
        this.state.gesture = "celebrating";
        this.save();
    }

    /** «Save it», said: the same as pressing the button of the last thing written. */
    saveSaid(question) {
        const last = this.state.messages.findLast(({ filled }) => filled);
        if (!last || last.kept || !this.toSave || !isToSave(question)) {
            return false;
        }
        this.keep(last);
        return true;
    }

    /** What has been written, on its own form: what is missing and the button to save it. */
    async review(message) {
        if (!this.form || !isOpen(this.form) || !this.form.model.root.dirty) {
            if (message) {
                message.hint = _t("That form is no longer open, or it's already saved.");
            }
            return;
        }
        this.assistant.start(buildReview(await this.look()));
    }

    /**
     * It is doing something that takes some seconds.
     *
     * @returns {Function} whether the user has asked it to stop since then
     */
    work(doing) {
        Object.assign(this.state, { doing, waiting: "soon", isLost: false, gesture: "" });
        let isStopped = false;
        this.onStop = () => (isStopped = true);
        return () => isStopped;
    }

    rest() {
        Object.assign(this.state, { doing: "", waiting: "" });
    }

    // ------------------------------------------------------------ what the AI does

    /** It starts a guide, it goes somewhere or it shows something of the screen. */
    perform(act, message, screen) {
        const { assistant } = this;
        const known = (codes) => codes.filter((code) => assistant.byCode.has(code));
        if (act?.kind === "guide") {
            message.guides = known([act.code]);
            if (message.guides.length) {
                this.later(() => assistant.play(act.code, act.mode));
            }
        } else if (act?.kind === "guides") {
            message.guides = known(act.codes);
        } else if (act?.kind === "steps") {
            const guide = buildSteps(screen, act.steps);
            if (guide) {
                this.later(() => assistant.start(guide));
            }
        } else if (act) {
            if (hasUnsavedChanges()) {
                // Leaving would make Odoo save them: only the user does that.
                message.hint = this.unsaved;
                message.act = act;
            } else {
                this.go(act);
            }
        }
        this.save();
    }

    get unsaved() {
        return _t("You have unsaved changes here. Save or discard them first.");
    }

    /** Open a menu or some records, with the conversation still in sight. */
    async go(act) {
        this.cancel();
        if (this.ui.isSmall) {
            // On a phone the panel covers the whole screen.
            this.assistant.close();
        }
        if (act.kind === "menu") {
            const menu = this.menu.getAll().find(({ xmlid }) => xmlid === act.xmlid);
            await (menu && this.menu.selectMenu(menu));
        } else {
            await this.action.doAction(copy(act.action));
        }
    }

    later(task) {
        this.cancel();
        this.timer = browser.setTimeout(task, READ_FIRST);
    }

    /** The user does something else: what was about to start does not. */
    cancel() {
        browser.clearTimeout(this.timer);
    }

    // ------------------------------------------------- the figures before asking

    /** The figure of a quick question, to see it in the home of the panel. */
    async peek(code) {
        const { figures } = this.state;
        if (figures[code] && Date.now() - figures[code].at < FRESH) {
            return;
        }
        figures[code] = { text: figures[code]?.text || "", at: Date.now() };
        try {
            const params = { code, companies: this.companies };
            const card = await rpc("/phyllobit_ai/query", params, { silent: true });
            figures[code].text = card.figure;
        } catch {
            // Too slow or not allowed: it is not offered.
            figures[code].text = "—";
        }
    }

    // --------------------------------------------------------------- the messages

    add(message) {
        const { messages } = this.state;
        messages.push({ id: ++this.lastId, ...message });
        if (messages.length > MAX_MESSAGES) {
            messages.splice(0, messages.length - MAX_MESSAGES);
        }
        this.save();
        return messages[messages.length - 1];
    }

    answer(message) {
        this.state.isLost = Boolean(message.isLost);
        this.state.gesture = message.gesture || "";
        this.state.letters = (message.text || "").length || 40;
        this.state.beat++;
        return this.add({ from: "frog", route: "none", ...message });
    }

    /**
     * An answer that has cost nothing. It is written down all the same: it says what the
     * users ask, and the AI reads it if the conversation goes on with it.
     *
     * @param {string} [said] what is written down; "": that there was no answer
     */
    answerHere(question, message, said = message.text) {
        const route = said ? "local" : "none";
        const answer = this.answer({ question, route, ...message });
        const { model, view } = this.assistant.state.screen;
        const values = {
            question,
            conversation: this.conversation,
            answer: said,
            code: message.guides?.[0] || "",
            screen: [model, view].filter(Boolean).join("/"),
        };
        this.logs.set(answer.id, this.tell("ask", null, values));
        return answer;
    }

    /** «That's not it»: what the frog knew by itself was not what the user wanted. */
    async deny(message) {
        const { question, guides = [], figures = [], places = [], figure } = message;
        message.isGuess = false;
        this.rate(message, "bad");
        const offered = new Set([...guides, ...figures, ...places, figure]);
        const others = (items) => items.filter(({ code }) => !offered.has(code));
        const { close, places: menus } = this.near(question);
        await this.askServer(question, { close: others(close), places: others(menus) });
    }

    /** The new answer takes the place of the one that could not be. */
    async retry({ id, question }) {
        const { messages, waiting } = this.state;
        const index = messages.findIndex((message) => message.id === id);
        if (index >= 0 && !waiting) {
            messages.splice(index, 1);
            await this.askServer(question, this.near(question));
        }
    }

    /** Everything that looks like a question: with that threshold it is never sure. */
    near(question) {
        return decide(question, this.assistant.indexes, 2, this.app);
    }

    get app() {
        return this.assistant.state.screen.app;
    }

    canRate({ id, route }) {
        return route === "ai" && this.logs.has(id);
    }

    async rate(message, rating, comment = "") {
        message.rating = rating;
        const id = await this.logs.get(message.id);
        if (id) {
            this.tell("rate", id, { rating, comment });
        }
    }

    // ----------------------------------------------------------------- the server

    get companies() {
        return user.context.allowed_company_ids || [];
    }

    /** What the assistant keeps for the administrator: nobody waits for it. */
    tell(event, logId, values) {
        const params = { event, log_id: logId, values };
        return rpc("/phyllobit_ai/log", params, { silent: true }).catch(() => false);
    }

    /**
     * Ask the server while the frog thinks.
     *
     * @returns {Promise<{result: Object|null, problem: string}>} problem: what Odoo says
     *   to the user, "stopped" or "" (the connection)
     */
    async wait(route, params) {
        const slow = browser.setTimeout(() => (this.state.waiting = "long"), SLOW);
        Object.assign(this.state, { waiting: "soon", isLost: false, gesture: "" });
        const call = rpc(route, { ...params, companies: this.companies }, { silent: true });
        const stopped = new Promise((resolve) => (this.onStop = resolve));
        try {
            const result = await Promise.race([call, stopped]);
            return { result, problem: result ? "" : "stopped" };
        } catch (error) {
            return { result: null, problem: error.data?.message || "" };
        } finally {
            browser.clearTimeout(slow);
            this.rest();
        }
    }

    /** The user does not want to wait any longer. */
    stop() {
        this.cancel();
        this.onStop?.(null);
    }

    // ---------------------------------------------------------------- persistence

    save() {
        const { messages } = this.state;
        const stored = { user: user.userId, at: Date.now(), id: this.conversation, messages };
        try {
            browser.sessionStorage.setItem(STORE_KEY, JSON.stringify(stored));
        } catch {
            // Too much for the browser: the conversation stays only in this page.
        }
    }

    /** After a reload of the page, in the same tab and with the same user. */
    restore() {
        let stored = null;
        try {
            stored = JSON.parse(browser.sessionStorage.getItem(STORE_KEY) || "null");
        } catch {
            return;
        }
        if (!stored || stored.user !== user.userId || Date.now() - stored.at > STORE_LIFE) {
            return;
        }
        this.conversation = stored.id;
        this.state.messages = stored.messages;
        this.lastId = Math.max(0, ...stored.messages.map(({ id }) => id));
    }
}
