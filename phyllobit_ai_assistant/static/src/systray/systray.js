import { Component, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { Frog } from "../frog/frog";

/** The frog in the top bar, for who prefers nothing over the screen. */
export class AssistantSystray extends Component {
    static template = "phyllobit_ai_assistant.Systray";
    static components = { Frog };
    static props = {};

    setup() {
        this.assistant = useService("phyllobit_assistant");
        this.state = useState(this.assistant.state);
    }
}
