import { registry } from "@web/core/registry";
import { ListTextField, listTextField } from "@web/views/fields/text/text_field";
import { pieces } from "../core/guide";

/**
 * What the frog says, in the list of the steps of a guide: with its bold, as it is
 * seen in the bubble. A step that only opens a menu says which one.
 */
export class StepTextField extends ListTextField {
    static template = "phyllobit_ai_assistant.StepTextField";

    get pieces() {
        return pieces(this.props.record.data[this.props.name]);
    }

    get place() {
        const { type, menu_id: menu, action } = this.props.record.data;
        return type === "navigate" ? menu?.[1] || action || "" : "";
    }
}

registry.category("fields").add("phyllobit_ai_step_text", {
    ...listTextField,
    component: StepTextField,
});
