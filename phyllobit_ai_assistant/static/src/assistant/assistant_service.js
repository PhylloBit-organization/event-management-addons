import { reactive } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { isMacOS } from "@web/core/browser/feature_detection";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { session } from "@web/session";
import { Chat } from "../chat/chat_store";
import { guidesFor } from "../core/guide";
import { listPlaces, PLACE, withoutTwins } from "../core/places";
import { buildCounts, buildIndex, countOf, rank } from "../core/router";
import { Recorder } from "../engine/recorder";
import { ScreenReader } from "../engine/screen";
import { buildTour, buildWay, TOUR } from "../engine/tour";
import { FrogSounds } from "../frog/frog_sounds";
import { AssistantSystray } from "../systray/systray";
import { Assistant } from "./assistant";
import { addCommands } from "./commands";
import { Usage } from "./usage";

/** Where the guides are kept. */
const GUIDES_MENU = "phyllobit_ai_assistant.menu_guide";
const RECENT_KEY = "phyllobit_ai_assistant.recent";
const RECENT_MAX = 3;
const MAX_GUIDES = 5;
const MAX_PLACES = 4;
const MAX_FIGURES = 4;
// From here on a result is worth showing.
const WORTH = 0.3;
// The catalog is asked once, when Odoo has finished its own work.
const FIRST_LOAD = 1800;
// When it is older than this, it is asked again as the panel opens. Who keeps the guides
// wants to see the one that has just been published.
const KEPT = 30 * 60 * 1000;
const KEPT_BY_MANAGER = 20 * 1000;

export const DEFAULT_POSITION = { side: "right", x: 24, y: 24 };

/** The icon of an app as the source of an image, if it has one. */
export function appIcon({ webIconData: data }) {
    if (!data || data.startsWith("data:image") || data.startsWith("/")) {
        return data || "";
    }
    const type = data.startsWith("P") ? "svg+xml" : "png";
    return `data:image/${type};base64,${data.replace(/\s/g, "")}`;
}

/** «right:24:24» → the place of the frog at rest. */
export function readPosition(text) {
    const [side, x, y] = String(text || "").split(":");
    if (!["left", "right"].includes(side) || !(x >= 0) || !(y >= 0)) {
        return { ...DEFAULT_POSITION };
    }
    return { side, x: Number(x), y: Number(y) };
}

/**
 * The assistant of the user: its catalog, its preferences and what is open. The
 * guides run in the engine (guide_service.js) and the components only draw this.
 */
export class AssistantStore {
    constructor(env, { action, frog_guide: engine, menu, orm, ui }) {
        this.env = env;
        this.action = action;
        this.engine = engine;
        this.menu = menu;
        this.orm = orm;
        this.reader = new ScreenReader({ action, orm, ui });
        this.recorder = new Recorder(env, { action, menu, reader: this.reader });
        this.sounds = new FrogSounds();
        this.guides = [];
        // The quick questions, whose answer is a figure
        this.queries = [];
        // The data whose records can be counted: «how many vendor bills are there»
        this.counts = [];
        // What the frog says of itself: {model, days}
        this.about = { model: "", days: 0 };
        this.byCode = new Map();
        const settings = user.settings;
        this.state = reactive({
            ready: false,
            failed: false,
            open: false,
            greeting: false,
            // A short message of the frog outside a guide
            notice: "",
            // Grows when the frog says hello with a hop
            hops: 0,
            quiet: Boolean(settings.phyllobit_ai_quiet),
            sounds: Boolean(settings.phyllobit_ai_sounds),
            inSystray: Boolean(settings.phyllobit_ai_in_systray),
            welcomed: Boolean(settings.phyllobit_ai_welcomed),
            position: readPosition(settings.phyllobit_ai_position),
            screen: { model: "", view: "", app: "" },
            recent: this.readRecent(),
        });
        this.greeted = new Set();
        env.bus.addEventListener("ACTION_MANAGER:UI-UPDATED", ({ detail: mode }) => {
            if (mode !== "new") {
                this.updateScreen();
            }
        });
        this.usage = new Usage(engine, this.state);
        this.chat = new Chat(this, { action, menu, ui });
        engine.bus.addEventListener("other-guide", ({ detail }) => this.play(detail.code));
        engine.bus.addEventListener("closed", ({ detail }) => {
            if (detail.finished && detail.code === "welcome") {
                // The best way to see how it is asked: with everything in sight.
                this.open();
            }
        });
    }

    /** Its name with the keys that open it: Odoo reads Ctrl as Alt on a Mac. */
    get title() {
        const keys = isMacOS() ? "Ctrl + Shift + H" : _t("Alt + Shift + H");
        return `Phyllobit AI Assistant (${keys})`;
    }

    /** The questions that the frog does not know can go to the AI. */
    get hasAi() {
        return Boolean(session.phyllobit_ai?.ai);
    }

    /** «Make me an invoice»: it can prepare it, for the user to review and save. */
    get canFill() {
        return this.hasAi && Boolean(session.phyllobit_ai?.fill);
    }

    /** Who keeps the guides can record them. */
    get isManager() {
        return Boolean(session.phyllobit_ai?.manager);
    }

    /** How sure it has to be to answer without the AI, from 0 to 1. */
    get threshold() {
        return session.phyllobit_ai?.threshold || 0.7;
    }

    // ------------------------------------------------------------------ catalog

    load() {
        this.loading ??= this.fetchCatalog();
        return this.loading;
    }

    readCatalog() {
        this.askedOn = Date.now();
        return rpc("/phyllobit_ai/catalog", {}, { silent: true });
    }

    async fetchCatalog() {
        try {
            this.setCatalog(await this.readCatalog());
        } catch (error) {
            // Without the catalog there is no assistant, but Odoo works the same.
            console.warn("Phyllobit AI Assistant: the guides could not be loaded.", error);
            this.state.failed = true;
            this.loading = null;
        }
    }

    /** What has been published since, without loading the page again. */
    async refresh() {
        const age = Date.now() - this.askedOn;
        if (!this.state.ready || age < (this.isManager ? KEPT_BY_MANAGER : KEPT)) {
            return;
        }
        try {
            this.useCatalog(await this.readCatalog());
        } catch (error) {
            console.warn("Phyllobit AI Assistant: the guides could not be refreshed.", error);
        }
    }

    setCatalog(catalog) {
        this.useCatalog(catalog);
        if (!this.isManager || !this.recorder.resume()) {
            this.resume();
        }
    }

    useCatalog({ guides, queries = [], counts = [], about = {} }) {
        this.guides = guides;
        this.queries = queries;
        this.counts = counts;
        this.about = { model: "", days: 0, ...about };
        this.byCode = new Map(guides.map((guide) => [guide.code, guide]));
        this.index = null;
        this.menus = null;
        this.state.recent = this.state.recent.filter((code) => this.byCode.has(code));
        this.state.failed = false;
        this.state.ready = true;
        this.updateScreen();
    }

    // ------------------------------------------------------------------- screen

    updateScreen() {
        const controller = this.action.currentController;
        const app = this.menu.getCurrentApp();
        this.state.screen = {
            model: controller?.action.res_model || controller?.action.tag || "",
            view: controller?.props?.type || "",
            app: app?.xmlid || "",
        };
        this.sayHello();
    }

    guidesHere() {
        return guidesFor(this.guides, this.state.screen);
    }

    /** The guides by app: the one on the screen, the general ones and the others. */
    guidesByApp() {
        const icons = new Map(this.menu.getApps().map((app) => [app.xmlid, appIcon(app)]));
        const groups = new Map();
        for (const guide of this.guides) {
            const { xmlid, name } = guide.app;
            if (!groups.has(xmlid)) {
                groups.set(xmlid, { xmlid, name, icon: icons.get(xmlid) || "", guides: [] });
            }
            groups.get(xmlid).guides.push(guide);
        }
        const apps = [...icons.keys()];
        const rank = ({ xmlid }) => {
            if (xmlid === this.state.screen.app) {
                return -2;
            }
            return xmlid === "general" ? -1 : apps.indexOf(xmlid);
        };
        return [...groups.values()].sort((a, b) => rank(a) - rank(b));
    }

    /** The quick questions of this screen, then the ones of its app; or the general ones. */
    figuresHere() {
        const { model, app } = this.state.screen;
        const isHere = (query) => query.models.includes(model);
        const own = this.queries.filter((query) => query.app === app || isHere(query));
        const found = own.length ? own : this.queries.filter((query) => !query.app);
        const order = (query) => (isHere(query) ? 0 : 1000) + query.sequence;
        return found.sort((a, b) => order(a) - order(b)).slice(0, MAX_FIGURES);
    }

    /** Some figures to try the frog with: the ones of this screen, or the first ones. */
    examples(max) {
        const here = this.figuresHere();
        return (here.length ? here : this.queries).slice(0, max);
    }

    figureOf(code) {
        return [...this.queries, ...this.counts].find((query) => query.code === code);
    }

    // ------------------------------------------------------------------- search

    get places() {
        this.menus ??= listPlaces(this.menu.getApps(), (id) => this.menu.getMenu(id));
        return this.menus;
    }

    placeOf(code) {
        return this.places.find((place) => place.code === code);
    }

    /** What the router looks into (core/router.js). */
    get indexes() {
        if (!this.index) {
            const guides = this.guides.map((guide) => ({ ...guide, kind: "guide" }));
            this.index = {
                guides: buildIndex(guides),
                queries: buildIndex(this.queries),
                // The two together: the best answer is one or the other.
                items: buildIndex([...guides, ...this.queries]),
                counts: buildCounts(this.counts),
                places: buildIndex(withoutTwins(this.places)),
            };
        }
        return this.index;
    }

    /**
     * What answers some words, without the server: guides, figures and the menus that
     * have that name. Everything of Odoo is found, also what has no guides.
     *
     * @param {string} text
     * @param {boolean} [partial] the user is still writing
     * @returns {{guides: Object[], figures: Object[], places: Object[]}}
     */
    search(text, partial = false) {
        const look = (index, max) =>
            rank(index, text, { partial })
                .filter(({ score }) => score >= WORTH)
                .slice(0, max)
                .map(({ item, score }) => ({ ...item, score }));
        const { guides, queries, counts, places } = this.indexes;
        const { item, near } = countOf(counts, text);
        // «How many bills»: of the vendors or of the customers.
        const counted = (item ? [item] : near).map((count) => ({ ...count, score: 1 }));
        return {
            guides: look(guides, MAX_GUIDES),
            figures: [...counted, ...look(queries, MAX_FIGURES)].slice(0, MAX_FIGURES),
            places: look(places, MAX_PLACES),
        };
    }

    /** One hop, once for every kind of screen that has guides. */
    sayHello() {
        const { state } = this;
        const { model } = state.screen;
        const quiet = state.quiet || state.open || this.isBusy;
        if (!state.ready || quiet || !model || this.greeted.has(model)) {
            return;
        }
        if (this.guidesHere().some((guide) => guide.models.length)) {
            this.greeted.add(model);
            state.hops++;
        }
    }

    // ------------------------------------------------------------------- guides

    /**
     * @param {string} code a guide of the catalog, «screen» (the tour of the one that is
     *   open) or «menu:<xmlid>» (the way to it)
     * @param {"teach"|"take"} [mode]
     */
    async play(code, mode = "teach") {
        await this.load();
        const guide = await this.guideOf(code);
        if (!guide) {
            this.state.notice = _t("That guide isn't available to you.");
            return;
        }
        if (!guide.temporary) {
            this.remember(guide.code);
        }
        this.start(guide, mode);
    }

    /**
     * Any guide: one of the catalog, a draft that is being tried, one of the AI.
     *
     * @param {Object} [data] what goes with it to its end: {isTrial}
     */
    start(guide, mode = "teach", data = {}) {
        if (this.isRecording()) {
            return;
        }
        this.chat.cancel();
        this.state.open = false;
        this.state.greeting = false;
        this.state.notice = "";
        this.engine.start(guide, { mode, data });
    }

    async guideOf(code) {
        if (code === TOUR) {
            const others = this.guidesHere().filter((guide) => guide.models.length);
            const screen = await this.reader.read();
            // In a screen that is not of Odoo, its own guide knows more than the reader.
            const own = !screen.parts.length && others[0];
            return own || buildTour(screen, others.slice(0, 2));
        }
        if (code.startsWith(PLACE)) {
            const place = this.placeOf(code);
            return place && buildWay(place);
        }
        return this.byCode.get(code);
    }

    resume() {
        const run = this.engine.stored();
        const guide = run && (run.guide || this.byCode.get(run.code));
        if (guide) {
            const { mode, position, data } = run;
            this.engine.start(guide, { mode, position, data, resumed: true });
        }
    }

    readRecent() {
        try {
            const stored = JSON.parse(browser.localStorage.getItem(RECENT_KEY) || "{}");
            return stored[user.userId] || [];
        } catch {
            return [];
        }
    }

    remember(code) {
        const recent = [code, ...this.state.recent.filter((other) => other !== code)];
        this.state.recent = recent.slice(0, RECENT_MAX);
        browser.localStorage.setItem(
            RECENT_KEY,
            JSON.stringify({ [user.userId]: this.state.recent })
        );
    }

    // ---------------------------------------------------------------- recorder

    /** The administrator does a task and the frog writes its guide down. */
    record() {
        if (!this.isManager || this.recorder.state.on) {
            return;
        }
        this.engine.leave();
        this.close();
        this.state.greeting = false;
        this.state.notice = "";
        this.recorder.start();
    }

    /** What has been recorded, as a draft that is opened to correct its words. */
    async saveRecording(name) {
        const definition = this.recorder.definition(name);
        if (!definition) {
            return;
        }
        const action = await this.orm.call("phyllobit.ai.guide", "save_recording", [definition]);
        this.recorder.stop();
        const menu = this.menu.getAll().find(({ xmlid }) => xmlid === GUIDES_MENU);
        await this.action.doAction(action, {
            clearBreadcrumbs: true,
            onActionReady: () => menu && this.menu.setCurrentMenu(menu),
        });
        this.state.notice = _t("The guide is saved as a draft. Review its texts, try it out and publish it.");
    }

    /** What the frog does is not what has to be recorded: that goes first. */
    isRecording() {
        const { state } = this.recorder;
        if (state.on) {
            state.note = _t("Finish the recording first.");
        }
        return state.on;
    }

    /** It is showing or recording something: nothing else can begin. */
    get isBusy() {
        return this.engine.state.running || this.recorder.state.on;
    }

    // -------------------------------------------------------------------- panel

    async open() {
        if (this.isRecording()) {
            return;
        }
        if (this.engine.state.running) {
            // Asked in the middle of a guide, from the command palette: one thing at a time.
            this.engine.leave();
        }
        this.state.greeting = false;
        this.state.notice = "";
        this.state.open = true;
        await this.load();
        this.refresh();
    }

    close() {
        this.chat.cancel();
        this.state.open = false;
    }

    /** Open the panel with a question already asked (the command palette). */
    async ask(text) {
        await this.open();
        await this.chat.ask(text);
    }

    async askFigure(code) {
        await this.open();
        await this.chat.figure(code);
    }

    /** A quick question that is being written: {code, name}. */
    async tryFigure(query) {
        await this.open();
        await this.chat.figure(query.code, "", query);
    }

    toggle() {
        if (this.state.open) {
            this.close();
        } else if (!this.isBusy) {
            this.open();
        }
    }

    // -------------------------------------------------------------- preferences

    setQuiet(quiet) {
        this.state.quiet = quiet;
        return user.setUserSettings("phyllobit_ai_quiet", quiet);
    }

    /** They are off until the user turns them on, and one is heard to know them. */
    setSounds(sounds) {
        this.state.sounds = sounds;
        this.sound("hello");
        return user.setUserSettings("phyllobit_ai_sounds", sounds);
    }

    sound(name) {
        if (this.state.sounds) {
            this.sounds.play(name);
        }
    }

    setInSystray(inSystray) {
        this.state.inSystray = inSystray;
        return user.setUserSettings("phyllobit_ai_in_systray", inSystray);
    }

    setPosition({ side, x, y }) {
        this.state.position = { side, x: Math.round(x), y: Math.round(y) };
        const text = [side, Math.round(x), Math.round(y)].join(":");
        return user.setUserSettings("phyllobit_ai_position", text);
    }

    welcome() {
        const { state } = this;
        if (!state.welcomed && !state.quiet && !state.open && !this.isBusy) {
            state.greeting = this.byCode.has("welcome");
        }
    }

    /** The first greeting is said once, whatever the user answers. */
    answerWelcome(accepted) {
        this.state.greeting = false;
        this.state.welcomed = true;
        if (accepted) {
            this.play("welcome");
        }
        return user.setUserSettings("phyllobit_ai_welcomed", true);
    }
}

export const assistantService = {
    dependencies: ["action", "frog_guide", "menu", "orm", "ui"],
    start(env, services) {
        const store = new AssistantStore(env, services);
        if (!session.phyllobit_ai) {
            // Off, or not for this user: nothing is drawn nor asked.
            return store;
        }
        // After the dialogs and before the notifications, which stay in front.
        registry
            .category("main_components")
            .add("phyllobit_ai_assistant", { Component: Assistant, props: {} }, { sequence: 95 });
        registry
            .category("systray")
            .add("phyllobit_ai_assistant", { Component: AssistantSystray }, { sequence: 40 });
        addCommands();
        env.bus.addEventListener(
            "WEB_CLIENT_READY",
            () => {
                browser.setTimeout(async () => {
                    await store.load();
                    store.welcome();
                }, FIRST_LOAD);
            },
            { once: true }
        );
        return store;
    },
};

registry.category("services").add("phyllobit_assistant", assistantService);
