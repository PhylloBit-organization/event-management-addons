import { Component, onWillStart, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { KeepLast } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { useSetupAction } from "@web/search/action_hook";
import { Layout } from "@web/search/layout";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { pieces } from "../core/guide";
import { changeOf, shareOf, sumOf } from "../core/overview";
import { Frog } from "../frog/frog";
import { DayColumns } from "./day_columns";

const { DateTime } = luxon;

const RUNS = "phyllobit_ai_assistant.action_guide_run";
const QUESTIONS = "phyllobit_ai_assistant.action_log";

/**
 * The first screen of the administrators: whom the frog helps, where the users get
 * stuck and what it does not know yet. Each figure opens the records it comes from.
 */
export class Overview extends Component {
    static template = "phyllobit_ai_assistant.Overview";
    static components = { DayColumns, Frog, Layout };
    static props = { ...standardActionServiceProps };

    setup() {
        this.action = useService("action");
        this.orm = useService("orm");
        this.display = { controlPanel: {} };
        this.keepLast = new KeepLast();
        this.state = useState({ data: null, isLoading: false });
        const days = this.props.state?.days;
        useSetupAction({
            rootRef: useRef("root"),
            getLocalState: () => ({ days: this.state.data?.days }),
        });
        onWillStart(async () => {
            const [canConfigure] = await Promise.all([
                user.hasGroup("base.group_system"),
                this.load(days),
            ]);
            this.canConfigure = canConfigure;
        });
    }

    async load(days = this.state.data?.days) {
        this.state.isLoading = true;
        try {
            const args = days ? [days] : [];
            this.state.data = await this.keepLast.add(
                this.orm.call("phyllobit.ai.overview", "get_overview", args)
            );
        } finally {
            this.state.isLoading = false;
        }
    }

    // ------------------------------------------------------------------- numbers

    sayNumber(number) {
        return new Intl.NumberFormat(user.lang).format(number);
    }

    sayShare(share, options = {}) {
        const format = { style: "percent", maximumFractionDigits: 0, ...options };
        return new Intl.NumberFormat(user.lang, format).format(share);
    }

    sayMoney(dollars) {
        const format = { style: "currency", currency: "USD", currencyDisplay: "narrowSymbol" };
        return new Intl.NumberFormat(user.lang, format).format(dollars);
    }

    sayDay(day) {
        return DateTime.fromISO(day).toLocaleString({ day: "numeric", month: "short" });
    }

    sayTimes(times) {
        return times === 1 ? _t("once") : _t("%s times", this.sayNumber(times));
    }

    // --------------------------------------------------------------------- texts

    get periods() {
        const names = { 7: _t("7 days"), 30: _t("30 days"), 84: _t("12 weeks") };
        return this.state.data.periods.map((days) => ({ days, name: names[days] }));
    }

    get lastPeriod() {
        const names = {
            7: _t("in the last 7 days"),
            30: _t("in the last 30 days"),
            84: _t("in the last 12 weeks"),
        };
        return names[this.state.data.days];
    }

    /** The whole screen in one sentence. */
    get headline() {
        const { people, runs, questions } = this.state.data;
        const say = (number, one, several) => (number === 1 ? one : several);
        const guides = sumOf(runs.now);
        const asked = sumOf(questions.now);
        return pieces(
            _t("%(people)s, %(guides)s and %(questions)s %(period)s", {
                people: say(people, _t("**1** person"), _t("**%s** people", this.sayNumber(people))),
                guides: say(guides, _t("**1** guide"), _t("**%s** guides", this.sayNumber(guides))),
                questions: say(
                    asked,
                    _t("**1** question"),
                    _t("**%s** questions", this.sayNumber(asked))
                ),
                period: this.lastPeriod,
            })
        );
    }

    get tiles() {
        const { cost, questions, ratings, runs } = this.state.data;
        const guides = sumOf(runs.now);
        const asked = sumOf(questions.now);
        const share = (part, whole, note = "") => {
            if (!whole) {
                return { value: "–", note: _t("No data in this period") };
            }
            const count = _t("%(part)s of %(whole)s", {
                part: this.sayNumber(part || 0),
                whole: this.sayNumber(whole),
            });
            return {
                value: this.sayShare(shareOf(part, whole)),
                note: note ? `${count} · ${note}` : count,
            };
        };
        return [
            {
                name: "finished",
                label: _t("Guides completed"),
                ...share(runs.now.finished, guides),
            },
            {
                name: "free",
                label: _t("Questions answered without AI"),
                ...share(questions.now.local, asked, _t("at no cost")),
            },
            {
                name: "useful",
                label: _t("Positive ratings"),
                ...share(ratings.good, sumOf(ratings)),
            },
            {
                name: "cost",
                label: _t("AI cost this month"),
                value: this.sayMoney(cost.month),
                note: this.sayLimit(cost),
                meter: cost.limit && `width: ${Math.min(cost.month / cost.limit, 1) * 100}%`,
            },
        ];
    }

    sayLimit({ is_on: isOn, limit }) {
        if (!isOn) {
            return _t("The AI is off");
        }
        return limit ? _t("of a limit of %s", this.sayMoney(limit)) : _t("No limit");
    }

    get charts() {
        const { questions, runs } = this.state.data;
        return [
            { name: "runs", title: _t("Guides followed"), ...runs },
            { name: "questions", title: _t("Questions"), ...questions },
        ].map(({ name, title, now, before }) => ({
            name,
            title,
            total: this.sayNumber(sumOf(now)),
            change: this.sayChange(sumOf(now), sumOf(before)),
            columns: this.state.data.columns.map((column) => ({ ...column, value: column[name] })),
        }));
    }

    sayChange(now, before) {
        const change = changeOf(now, before);
        return change === null
            ? ""
            : _t("%(change)s compared with the previous %(days)s days", {
                  change: this.sayShare(change, { signDisplay: "exceptZero" }),
                  days: this.state.data.days,
              });
    }

    /** The guides that are followed the most, with a length for each one. */
    get guides() {
        const { guides } = this.state.data;
        const most = Math.max(...guides.map((guide) => guide.times));
        return guides.map((guide) => ({
            ...guide,
            style: `width: ${(guide.times / most) * 100}%`,
        }));
    }

    sayAsked({ last, times }) {
        return times === 1
            ? this.sayDay(last)
            : _t("%(times)s, last on %(day)s", {
                  times: this.sayTimes(times),
                  day: this.sayDay(last),
              });
    }

    // ------------------------------------------------------------------- records

    async openRecords(xmlid, { name, domain = [], context = {} }) {
        const action = await this.action.loadAction(xmlid);
        return this.action.doAction({
            ...action,
            name: name || action.name,
            domain: [...this.state.data.domain, ...domain],
            context,
        });
    }

    /** What a chart counts: day by day, or only the records of a column. */
    openChart(name, column) {
        const xmlid = name === "runs" ? RUNS : QUESTIONS;
        return column
            ? this.openRecords(xmlid, { domain: column.domain })
            : this.openRecords(xmlid, { context: { group_by: ["create_date:day"] } });
    }

    openRuns(filter) {
        return this.openRecords(RUNS, { context: { [`search_default_${filter}`]: 1 } });
    }

    openQuestions(filter) {
        return this.openRecords(QUESTIONS, { context: { [`search_default_${filter}`]: 1 } });
    }

    openRunsOf(guide) {
        return this.openRecords(RUNS, {
            name: guide.name,
            domain: [["guide_id", "=", guide.id]],
            context: { search_default_group_state: 1 },
        });
    }

    openRecord(model, id) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: id,
            views: [[false, "form"]],
        });
    }

    openComment({ guide_id: guideId, log_id: logId }) {
        return logId
            ? this.openRecord("phyllobit.ai.log", logId)
            : this.openRecord("phyllobit.ai.guide", guideId);
    }

    teach({ text }) {
        return this.action.doAction("phyllobit_ai_assistant.action_teach", {
            additionalContext: { default_question: text },
            onClose: () => this.load(),
        });
    }

    openGuides() {
        return this.action.doAction("phyllobit_ai_assistant.action_guide");
    }

    openSettings() {
        return this.action.doAction("phyllobit_ai_assistant.action_settings");
    }
}

registry.category("actions").add("phyllobit_ai_assistant.overview", Overview);
