import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

const NAMESPACE = "?";
const GUIDES = "phyllobit_ai_guides";
const FIGURES = "phyllobit_ai_figures";
const PLACES = "phyllobit_ai_places";

/**
 * The guides in the command palette: Ctrl + K and «?», like the menus with «/». They are
 * found with the same words as in the panel.
 */
export function addCommands() {
    registry.category("command_setup").add(NAMESPACE, {
        debounceDelay: 60,
        emptyMessage: _t("Nothing matches those words, but you can ask me."),
        name: _t("guides"),
        placeholder: _t("What do you want to do?"),
    });
    const names = { [GUIDES]: _t("Guides"), [FIGURES]: _t("Figures"), [PLACES]: _t("In the menus") };
    Object.entries(names).forEach(([category, name], sequence) => {
        const info = { namespace: NAMESPACE, name };
        registry.category("command_categories").add(category, info, { sequence });
    });
    registry.category("command_provider").add("phyllobit_ai_assistant", {
        namespace: NAMESPACE,
        provide: async (env, { searchValue }) => {
            const assistant = env.services.phyllobit_assistant;
            await assistant.load();
            const text = (searchValue || "").trim();
            const toPlay = (category) => ({ code, name, path }) => ({
                category,
                name: path ? `${path} › ${name}` : name,
                action: () => assistant.play(code),
            });
            if (!text) {
                const all = assistant.guidesByApp().flatMap((app) => app.guides);
                return all.map(toPlay(GUIDES));
            }
            const { guides, figures, places } = assistant.search(text, true);
            return [
                ...guides.map(toPlay(GUIDES)),
                ...figures.map(({ code, name }) => ({
                    category: FIGURES,
                    name,
                    action: () => assistant.askFigure(code),
                })),
                ...places.map(toPlay(PLACES)),
                {
                    name: _t("Ask Phyllobit: «%s»", text),
                    action: () => assistant.ask(text),
                },
            ];
        },
    });
}

/** «Try it», in the form of a guide: also when it is a draft. */
registry.category("actions").add("phyllobit_ai_assistant.play", (env, { params }) => {
    env.services.phyllobit_assistant.start(params.guide, "teach", { isTrial: true });
});

/** «Try it», in the form of a quick question: the same card that the users will see. */
registry.category("actions").add("phyllobit_ai_assistant.ask", (env, { params }) => {
    env.services.phyllobit_assistant.tryFigure(params);
});

/** «Record a Guide», over the list of guides. */
registry.category("actions").add("phyllobit_ai_assistant.record", (env) => {
    env.services.phyllobit_assistant.record();
});
