import { Component, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { daysToSay, topOf } from "../core/overview";

const { DateTime } = luxon;

const MOVES = { ArrowLeft: -1, ArrowRight: 1 };

/**
 * How many there have been each day, or each week, in columns. What is under the
 * pointer, or reached with the arrows of the keyboard, says its days and its number.
 */
export class DayColumns extends Component {
    static template = "phyllobit_ai_assistant.DayColumns";
    static props = {
        // What is counted, for the ones who cannot see it
        label: String,
        // [{start, end, value}], the last one ends today
        columns: Array,
        open: Function,
    };

    setup() {
        this.state = useState({ at: null });
    }

    get top() {
        return topOf(this.props.columns.map((column) => column.value));
    }

    get bars() {
        const top = this.top;
        return this.props.columns.map(({ value }, index) => ({
            index,
            value,
            style: `height: ${(value / top) * 100}%`,
        }));
    }

    /** The days under the columns. */
    get days() {
        const { columns } = this.props;
        const isWeek = columns.length <= 7;
        return daysToSay(columns.length).map((index) => ({
            index,
            text: this.sayDay(columns, index, isWeek),
            style: `grid-column: ${index + 1}`,
        }));
    }

    sayDay(columns, index, isWeek) {
        if (index === columns.length - 1) {
            return _t("Today");
        }
        const day = DateTime.fromISO(columns[index].start);
        return day.toLocaleString(
            isWeek ? { weekday: "short", day: "numeric" } : { day: "numeric", month: "short" }
        );
    }

    /** What is said of the column that is pointed at. */
    get tip() {
        const { at } = this.state;
        const column = this.props.columns[at];
        if (!column) {
            return null;
        }
        const count = this.props.columns.length;
        const [start, end] = [column.start, column.end].map((day) => DateTime.fromISO(day));
        const short = { day: "numeric", month: "short" };
        // Near an end it grows towards the other one.
        const side = at < count * 0.2 ? "start" : at >= count * 0.8 ? "end" : "middle";
        return {
            side,
            value: column.value,
            days:
                column.start === column.end
                    ? start.toLocaleString({ weekday: "long", day: "numeric", month: "long" })
                    : `${start.toLocaleString(short)} – ${end.toLocaleString(short)}`,
            style: `inset-inline-start: ${((at + 0.5) / count) * 100}%`,
        };
    }

    point(index) {
        this.state.at = index;
    }

    /** With the keyboard, it starts with the last one. */
    onFocusin(ev) {
        if (ev.target.matches(":focus-visible")) {
            this.point(this.props.columns.length - 1);
        }
    }

    /** A finger leaves when it is lifted, and what it has pointed at is still there. */
    onPointerleave(ev) {
        if (ev.pointerType !== "touch") {
            this.point(null);
        }
    }

    /** With a finger, the first time only says what there is. */
    onClick(ev, index) {
        const isFirst = ev.pointerType === "touch" && this.touched !== index;
        this.touched = index;
        if (!isFirst) {
            this.openAt(index);
        }
    }

    openAt(index) {
        const column = this.props.columns[index];
        if (column?.value) {
            this.props.open(column);
        }
    }

    onKeydown(ev) {
        const last = this.props.columns.length - 1;
        if (ev.key in MOVES) {
            const at = (this.state.at ?? last) + MOVES[ev.key];
            this.point(Math.max(0, Math.min(at, last)));
            ev.preventDefault();
        } else if (ev.key === "Enter" && this.state.at !== null) {
            this.openAt(this.state.at);
        }
    }
}
