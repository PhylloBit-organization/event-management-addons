import { _t } from "@web/core/l10n/translation";

const { DateTime } = luxon;

/**
 * What Phyllobit says to each kind of small talk (core/small_talk.js): courteous, short,
 * and back to work.
 *
 * The ones about itself get what the server says of it (ai_service.py, _get_about): the
 * AI that it uses and the days that the questions are kept; and if it can prepare
 * documents.
 */
const TEXTS = {
    hello: () => _t("Hello! I'm Phyllobit. Tell me what you need and I'll help you."),
    name: () =>
        _t(
            "I'm Phyllobit, the frog that helps you with Odoo. Tell me what you want to do and I'll show you how."
        ),
    about: ({ canFill }) =>
        canFill
            ? _t(
                  "I teach you to use Odoo on your own screen, take you to any menu, give you your figures and prepare documents for you to review. I never save or confirm anything: that's always up to you."
              )
            : _t(
                  "I teach you to use Odoo on your own screen, take you to any menu and give you your figures. I never save or confirm anything: that's always up to you."
              ),
    how: () => _t("Very well, thank you. How can I help you today?"),
    machine: ({ model }) =>
        model
            ? _t(
                  "I'm a digital assistant. The guides and the figures come straight from your Odoo; for open questions I use artificial intelligence."
              )
            : _t(
                  "I'm a digital assistant: the guides and the figures come straight from your Odoo."
              ),
    brain: ({ model }) =>
        model
            ? _t(
                  "For open questions I use %(model)s, made by Anthropic. The guides and the figures don't need it: they come straight from your Odoo.",
                  { model }
              )
            : _t(
                  "I'm not using any artificial intelligence right now: I work with my guides and the figures of your Odoo. An administrator can turn it on in the settings."
              ),
    memory: ({ model, days }) => {
        const kept = days
            ? _t(
                  "What you ask me and what I answer is kept for %(days)s days. Only the administrators of the assistant can read it, to improve my answers.",
                  { days }
              )
            : _t(
                  "What you ask me and what I answer is kept. Only the administrators of the assistant can read it, to improve my answers."
              );
        const sent = _t("Open questions also go to Anthropic, which makes the AI, to be answered.");
        return model ? `${kept} ${sent}` : kept;
    },
    cost: ({ model }) =>
        model
            ? _t(
                  "The guides, the menus and the quick figures are free. Open questions use the AI, which is paid by use: the administrators see what each month costs."
              )
            : _t("Nothing: right now everything I do comes from your own Odoo, without any AI."),
    best: () =>
        _t(
            "What I do best is guiding you on your own screen, button by button, until the job is done, and giving you your figures in seconds. Try one of these:"
        ),
    aside: () =>
        _t(
            "You can drag me anywhere. The pin in my panel moves me to the top bar, and the bell turns off my greetings and suggestions."
        ),
    maker: () =>
        _t("Phyllobit Technologies created me, so that people learn Odoo while they use it."),
    me: () =>
        _t(
            "There isn't much to tell about me: I'm here to help you with Odoo. What do you need?"
        ),
    help: () =>
        _t(
            "Of course. Tell me in a few words what you want to do, like «add a contact», or let me show you this screen."
        ),
    lost: () =>
        _t(
            "Don't worry. Tell me in a few words what you want to do, or let me show you this screen."
        ),
    sorry: () =>
        _t(
            "I'm sorry. Try other words, like «add a contact», and I'll look again."
        ),
    thanks: () => _t("You're welcome. I'm here if you need me."),
    ok: () => _t("Great. If you need anything else, I'm here."),
    bye: () => _t("See you soon!"),
    wish: () => _t("Thank you, the same to you!"),
    praise: () => _t("Thank you! I'm glad to be of help."),
    jump: () => _t("Here I go!"),
    quiet: () => _t("All right, I won't interrupt you. The bell in my panel turns my suggestions back on."),
    joke: () =>
        _t(
            "Jokes aren't my strong point, but saving you time with Odoo is. What do you need?"
        ),
    time: () => {
        const now = DateTime.now();
        return _t("Right now: %(date)s, %(time)s.", {
            date: now.toLocaleString(DateTime.DATE_HUGE),
            time: now.toLocaleString(DateTime.TIME_SIMPLE),
        });
    },
};
// After these, it offers something to start with.
const OFFERS = ["hello", "name", "how", "about", "best", "help", "lost", "sorry", "joke"];
// After these, two of the figures of the company as well.
const FIGURES = ["about", "best"];
// Where the administrators see it: nobody else has these menus.
const PLACES = {
    cost: ["phyllobit_ai_assistant.menu_overview"],
    memory: ["phyllobit_ai_assistant.menu_log"],
};
// It says them with a gesture: one of the moods of its drawing.
const GESTURES = {
    hello: "hello",
    name: "hello",
    bye: "hello",
    best: "celebrating",
    praise: "celebrating",
    wish: "celebrating",
    jump: "celebrating",
};

/**
 * @param {string} kind
 * @param {{model: string, days: number, canFill: boolean}} about
 * @returns {{text: string, gesture: string, isOffer: boolean, hasFigures: boolean,
 *   menus: string[]}} menus: XML IDs
 */
export function talkOf(kind, about) {
    return {
        text: String(TEXTS[kind](about)),
        gesture: GESTURES[kind] || "",
        isOffer: OFFERS.includes(kind),
        hasFigures: FIGURES.includes(kind),
        menus: PLACES[kind] || [],
    };
}
