import { Component } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { TagsList } from "@web/core/tags_list/tags_list";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { Choice } from "./choice";

// The same ones as the server (lib/data_query.py).
const MAX_SHOWN = 4;

export const labelOf = (options, key) => options.find(([name]) => name === key)?.[1] || key;

/**
 * A field that keeps the technical name of something of the data, and shows its label.
 * What can be chosen comes in «choices», a field of the same record (ai_query.py).
 */
export class ChoiceField extends Component {
    static template = "phyllobit_ai_assistant.ChoiceField";
    static components = { Choice };
    static props = {
        ...standardFieldProps,
        // Which of the lists of «choices», and which of its texts is «nothing chosen»
        list: { type: String, optional: true },
        empty: { type: String, optional: true },
        canWrite: { type: Boolean, optional: true },
        placeholder: { type: String, optional: true },
    };

    get choices() {
        return this.props.record.data.choices || {};
    }

    get value() {
        return this.props.record.data[this.props.name] || "";
    }

    get options() {
        return this.choices[this.props.list] || [];
    }

    get nothing() {
        return this.choices[this.props.empty] || this.props.placeholder || "";
    }

    get told() {
        return labelOf(this.options, this.value);
    }

    change(value) {
        return this.props.record.update({ [this.props.name]: value || false });
    }
}

/** What a figure is split by; the dates, also by which size. */
export class SplitField extends ChoiceField {
    static template = "phyllobit_ai_assistant.SplitField";

    get group() {
        return this.value.split(":")[0];
    }

    get unit() {
        return this.isDate(this.group) ? this.value.split(":")[1] || "month" : "";
    }

    get units() {
        return this.choices.units || [];
    }

    get told() {
        const unit = this.unit && labelOf(this.units, this.unit);
        return [labelOf(this.options, this.group), unit].filter(Boolean).join(", ");
    }

    isDate(name) {
        return (this.choices.by_date || []).includes(name);
    }

    changeGroup(name) {
        return this.change(this.isDate(name) ? `${name}:month` : name);
    }

    changeUnit(unit) {
        return this.change(`${this.group}:${unit}`);
    }
}

/** The fields that go under the name of each record. */
export class ShowsField extends ChoiceField {
    static template = "phyllobit_ai_assistant.ShowsField";
    static components = { Choice, TagsList };

    get names() {
        return this.value
            .split(",")
            .map((name) => name.trim())
            .filter(Boolean);
    }

    get tags() {
        const { names } = this;
        const without = (name) => names.filter((other) => other !== name);
        return names.map((name) => ({
            id: name,
            text: labelOf(this.options, name),
            onDelete: this.props.readonly ? undefined : () => this.changeNames(without(name)),
        }));
    }

    get others() {
        return this.options.filter(([name]) => !this.names.includes(name));
    }

    get canAdd() {
        return !this.props.readonly && this.names.length < MAX_SHOWN && this.others.length;
    }

    changeNames(names) {
        return this.change(names.join(", "));
    }
}

const define = (component, displayName) => ({
    component,
    displayName,
    supportedTypes: ["char"],
    extractProps: ({ attrs, options }) => ({
        list: options.list,
        empty: options.empty,
        canWrite: Boolean(options.can_write),
        placeholder: attrs.placeholder,
    }),
});

const fields = registry.category("fields");
fields.add("phyllobit_ai_choice", define(ChoiceField, _t("Something of the data")));
fields.add("phyllobit_ai_split", define(SplitField, _t("What a figure is split by")));
fields.add("phyllobit_ai_shows", define(ShowsField, _t("Several fields of the data")));
