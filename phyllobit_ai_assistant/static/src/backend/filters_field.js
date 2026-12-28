import { Component } from "@odoo/owl";
import { AutoComplete } from "@web/core/autocomplete/autocomplete";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { TagsList } from "@web/core/tags_list/tags_list";
import { useBus, useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import {
    editorOf,
    isComplete,
    newFilter,
    readFilters,
    withAnswer,
    withOperator,
    writeFilters,
} from "../core/filters";
import { normalize } from "../core/text";
import { Choice } from "./choice";
import { labelOf } from "./choice_fields";

/** The user who asks, whoever it is (ai_data_query.py). */
const ME = "me";
const MAX_FOUND = 8;
const NOTHING = { field: "", operator: "is", values: [] };

const without = (list, position) => list.filter((item, index) => index !== position);

/**
 * The filters of a quick question, one per row: a field of the data, how it is compared
 * and with what. Everything is chosen by its name; the record keeps their JSON.
 */
export class FiltersField extends Component {
    static template = "phyllobit_ai_assistant.FiltersField";
    static components = { AutoComplete, Choice, TagsList };
    static props = { ...standardFieldProps };

    setup() {
        this.orm = useService("orm");
        // Odoo asks for what is still pending before it saves.
        useBus(this.props.record.model.bus, "NEED_LOCAL_CHANGES", ({ detail }) => {
            if (this.choices && this.rows.some(({ isMissing }) => isMissing)) {
                detail.proms.push(this.props.record.setInvalidField(this.props.name));
            }
        });
    }

    get choices() {
        return this.props.record.data.choices;
    }

    get fields() {
        return this.choices?.fields || {};
    }

    /** The fields that can be a filter: [[name, label], …]. */
    get names() {
        return Object.entries(this.fields).map(([name, { label }]) => [name, label]);
    }

    get filters() {
        return readFilters(this.props.record.data[this.props.name]);
    }

    get rows() {
        return this.filters.map((filter, index) => {
            const info = this.fields[filter.field];
            return {
                ...filter,
                index,
                info,
                label: info?.label || filter.field,
                editor: info ? editorOf(info, filter.operator) : "",
                operators: info?.operators || [],
                isYes: filter.values[0] !== false,
                isMissing: !isComplete(filter, info),
            };
        });
    }

    get isInvalid() {
        return this.props.record.isFieldInvalid(this.props.name);
    }

    get answers() {
        return [
            ["yes", _t("Yes")],
            ["no", _t("No")],
        ];
    }

    get choose() {
        return _t("Choose…");
    }

    /** What an empty value says. */
    hint({ values, editor }) {
        if (["records", "options"].includes(editor) && values.length) {
            return _t("or another one…");
        }
        const hints = { records: _t("Its name…"), number: _t("A number…"), text: _t("A text…") };
        return hints[editor] || this.choose;
    }

    // ------------------------------------------------------------------- how it reads

    /** A value as the administrator reads it. */
    tell({ info, editor }, value) {
        if (editor === "options") {
            return labelOf(info.values, value);
        }
        if (editor === "period") {
            return labelOf(this.choices.periods, value);
        }
        return value === ME && info?.is_person ? _t("The user who asks") : String(value);
    }

    /** «Status is Posted»: the whole filter, when it cannot be changed. */
    sentence(row) {
        const { label, operator, operators, editor, isYes, values } = row;
        const parts = [label];
        if (operators.length > 1 || !operators.length) {
            parts.push(labelOf(operators, operator));
        }
        if (editor === "answer") {
            parts.push(labelOf(this.answers, isYes ? "yes" : "no"));
        } else {
            parts.push(values.map((value) => this.tell(row, value)).join(", "));
        }
        return parts.filter(Boolean).join(" ");
    }

    tags(row) {
        return row.values.map((value, position) => ({
            id: `${position}-${value}`,
            text: this.tell(row, value),
            onDelete: () => this.setValues(row, without(row.values, position)),
        }));
    }

    optionsLeft({ info, values }) {
        return info.values.filter(([key]) => !values.includes(key));
    }

    // ---------------------------------------------------------------- what is changed

    save(filters) {
        return this.props.record.update({ [this.props.name]: writeFilters(filters) });
    }

    replace(row, filter) {
        return this.save(this.filters.map((old, index) => (index === row.index ? filter : old)));
    }

    add() {
        return this.save([...this.filters, NOTHING]);
    }

    remove(row) {
        return this.save(without(this.filters, row.index));
    }

    setField(row, name) {
        const info = this.fields[name];
        return this.replace(row, info ? newFilter(name, info) : NOTHING);
    }

    setOperator(row, operator) {
        return this.replace(row, withOperator(this.filters[row.index], operator));
    }

    setAnswer(row, answer) {
        const filter = this.filters[row.index];
        return this.replace(row, withAnswer(filter, row.info, answer === "yes"));
    }

    setValues(row, values) {
        return this.replace(row, { ...this.filters[row.index], values });
    }

    setNumber(row, text) {
        return this.setValues(row, text === "" ? [] : [Number(text)]);
    }

    setText(row, text) {
        return this.setValues(row, text.trim() ? [text.trim()] : []);
    }

    addValue(row, value) {
        if (value && !row.values.includes(value)) {
            return this.setValues(row, [...row.values, value]);
        }
    }

    /** A name that is not in the list; pressing one of the list is not writing it. */
    addWritten(row, { inputValue, isOptionSelected }) {
        if (!isOptionSelected) {
            return this.addValue(row, inputValue.trim());
        }
    }

    // ------------------------------------------------------------ the records by name

    sources(row) {
        return [{ placeholder: _t("Loading..."), options: (text) => this.look(row, text) }];
    }

    async look({ info, values }, text) {
        const me = { value: ME, label: _t("The user who asks") };
        const isMe = info.is_person && normalize(me.label).includes(normalize(text));
        const params = { name: text, operator: "ilike", limit: MAX_FOUND };
        let found = [];
        try {
            found = await this.orm.silent.call(info.relation, "name_search", [], params);
        } catch {
            // Without access to them, their name can be written all the same.
        }
        const options = found.map(([, name]) => ({ value: name, label: name }));
        return [...(isMe ? [me] : []), ...options].filter(({ value }) => !values.includes(value));
    }
}

registry.category("fields").add("phyllobit_ai_filters", {
    component: FiltersField,
    displayName: _t("Filters of a question"),
    supportedTypes: ["text"],
    isEmpty: () => false,
});
