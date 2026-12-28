import { Component, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

/**
 * Shown while the bill is being read in the background: reloads the form
 * when the server says the bill was read (unless the user is editing it).
 */
export class AiReaderLive extends Component {
    static template = "ai_bill_reader.AiReaderLive";
    static props = { ...standardFieldProps };

    setup() {
        this.bus = useService("bus_service");
        this.onRead = this.onRead.bind(this);
        this.bus.subscribe("ai_bill_reader/read", this.onRead);
        onWillUnmount(() => this.bus.unsubscribe("ai_bill_reader/read", this.onRead));
    }

    async onRead(payload) {
        const record = this.props.record;
        if (!payload?.move_ids?.includes(record.resId)) {
            return;
        }
        if (await record.isDirty()) {
            return;
        }
        await record.load();
    }
}

export const aiReaderLive = {
    component: AiReaderLive,
    supportedTypes: ["selection"],
};

registry.category("fields").add("ai_reader_live", aiReaderLive);
