import { Component } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { TOUR } from "../engine/tour";

/** Where a menu is; the ones that are not inside another are the apps. */
export const whereIs = ({ kind, path }) => (kind === "place" ? path || _t("App") : "");

/** One guide of any list, or a menu: it opens to say what it teaches and how. */
export class GuideItem extends Component {
    static template = "phyllobit_ai_assistant.GuideItem";
    static props = {
        guide: Object,
        open: Boolean,
        onToggle: Function,
        // (mode) => …, "teach" or "take"
        onPlay: Function,
        // The only one: it is always open
        isAlone: { type: Boolean, optional: true },
    };

    /** A place is a menu; the others are guides with their description. */
    get isPlace() {
        return this.props.guide.kind === "place";
    }

    get path() {
        return whereIs(this.props.guide);
    }

    get isTour() {
        return this.props.guide.code === TOUR;
    }
}

/** «Show me this screen», as one more of a list. */
export const tourItem = () => ({ code: TOUR, name: _t("Show me this screen"), start: {} });
