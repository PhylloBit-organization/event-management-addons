/**
 * The menus of the user as places to find by their name. Pure functions, tested in
 * tests_local.
 */

export const PLACE = "menu:";

const DELIVERY_NOTES = ["albaranes", "delivery notes"];
const ACCOUNTING = ["contabilidad", "accounting"];
/**
 * What users call some menus of Odoo, besides the name they have on the screen. In
 * Spanish and in English, as the rest of what the router knows. Another module adds the
 * names of its menus with Object.assign.
 */
export const ALSO_CALLED = {
    "account.menu_action_move_in_invoice_type": ["facturas", "bills"],
    "account.menu_action_move_out_invoice_type": ["facturas", "invoices"],
    "account.menu_finance": ACCOUNTING,
    "account_usability.menu_finance": ACCOUNTING,
    "calendar.mail_menu_calendar": ["agenda", "diary"],
    "crm.menu_crm_opportunities": ["oportunidades", "opportunities"],
    "hr.menu_hr_root": ["personal", "recursos humanos", "human resources"],
    "hr_attendance.menu_hr_attendance_root": ["fichajes", "clock ins"],
    "hr_holidays.menu_hr_holidays_root": ["vacaciones", "holidays"],
    "mail.menu_root_discuss": ["chat", "mensajes", "messages"],
    "stock.in_picking": [...DELIVERY_NOTES, "albaranes de entrada"],
    "stock.menu_stock_root": ["almacén", "warehouse"],
    "stock.out_picking": [...DELIVERY_NOTES, "albaranes de salida"],
};

// What is under them has the name of a list («Customers»), but it is a report of it or
// something for who configures Odoo.
const ASIDE = /report|^base\.menu_custom$/;

/** Other ways to ask for a menu: «invoicing vendors bills» and also «vendor bills». */
export function keywordsOf(xmlid, path, name) {
    const route = path.length ? [[...path, name].join(" ")] : [];
    return [...route, ...(ALSO_CALLED[xmlid] || [])];
}

/**
 * @param {Object[]} apps menus with {xmlid, name, children: ids}
 * @param {(id: number) => Object} menuOf
 * @returns {Object[]} {kind, code, xmlid, name, path, app, action, isAside, keywords}
 */
export function listPlaces(apps, menuOf) {
    const places = [];
    const add = (menu, path, app, isAside) => {
        if (menu.actionID && menu.xmlid) {
            places.push({
                kind: "place",
                code: PLACE + menu.xmlid,
                xmlid: menu.xmlid,
                name: menu.name,
                app: app.xmlid,
                action: menu.actionID,
                path: path.join(" › "),
                isAside,
                keywords: keywordsOf(menu.xmlid, path, menu.name),
            });
        }
    };
    const walk = (menu, path, app, isAside) => {
        for (const child of menu.children.map(menuOf).filter(Boolean)) {
            const isOut = isAside || ASIDE.test(child.xmlid);
            add(child, path, app, isOut);
            walk(child, [...path, child.name], app, isOut);
        }
    };
    for (const app of apps) {
        add(app, [], app, false);
        walk(app, [app.name], app, false);
    }
    return places;
}

/** Without the menus that have the name of another one and open the same: «Fleet» › «Fleet». */
export function withoutTwins(places) {
    const seen = new Set();
    return places.filter(({ name, action }) => {
        const key = `${action} ${name}`;
        return !seen.has(key) && seen.add(key);
    });
}
