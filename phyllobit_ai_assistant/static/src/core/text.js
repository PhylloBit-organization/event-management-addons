/**
 * Text tools of the local router. Pure functions, without Odoo: they are tested
 * in tests_local with a JavaScript engine.
 */

// Words that say nothing about what the user wants, in Spanish and in English.
const STOP_WORDS = new Set(
    (
        "a al algo algun alguna ante asi aun ayuda ayudame ayudar ayudarme bien boton buenas " +
        "buenos button " +
        "como con cosa cual cuales cuando de del desde dia dias dime donde dos el ella " +
        "ellos en enseñame enseña " +
        "enseñar era eres es esa ese eso esta estan estas este esto estos explica explicame favor " +
        "forma fue gracias ha han hasta hay he hola la las le les lo los manera mas me mi mis mucho " +
        "muestra muestrame muy necesito ni no nos nosotros o os otra otro para pero poco podria por " +
        "podrias porque pues puede puedes puedo que queremos queria quien quiero saber se sea ser " +
        "si sin sobre solo son su " +
        "sus tambien tan te tengo tenemos tiene tienen todo tu tus un una unas uno unos va vamos " +
        "vez y ya yo hago haces hace hacemos debo toca quisiera gustaria llevame lleva abre abreme " +
        "cada hemos habia sido estamos estoy ahora mismo actualmente todavia nuestro nuestra " +
        "nuestros nuestras quienes cuanto cuanta cuantos cuantas numero total cantidad cifra " +
        "necesita necesitan van pronto proximamente soon cosas things dinero money llevamos aqui here " +
        "importe lista listado hecho hecha hechos hechas " +
        "lunes martes miercoles jueves viernes sabado domingo monday tuesday wednesday thursday " +
        "friday saturday sunday " +
        "about am an and any are as at be been but by can could did do does for from get give go " +
        "had has have help her hers him his how i if in into is it its just let like me my need of " +
        "on or our out please she should show so some take teach than that the their them then there " +
        "these they this those to want was way we were what when where which who will with would you " +
        "your"
    ).split(" ")
);

// The words of the list above that say nothing at all. The others («where», «who»,
// «has») tell apart two phrases that share their only word.
const EMPTY_WORDS = new Set(
    (
        "a al con de del el en la las le les lo los me mi mis por para se si su sus tu tus un una " +
        "unas unos y yo favor quiero necesito puedo debo como hago cada hemos ahora mismo " +
        "actualmente todavia aun ya hecho hecha hechos hechas a an and by for from i in me my " +
        "of on or our please the their this to with how do can want need"
    ).split(" ")
);

// Expressions whose words mean something else on their own.
const EXPRESSIONS = [
    [/\bd(ar|amos|oy|a|ado|arle|arlo|arla) de alta\b/g, "crear"],
    [/\bd(ar|amos|oy|a|ado|arle|arlo|arla) de baja\b/g, "baja"],
    [/\bponer(me|se)? en contacto\b/g, "escribir"],
    [/\b(d(ar|oy|a|as|an|amos|ado|arle) )?(el |su |mi )?visto bueno\b/g, "aprobar"],
    [/\ba punto de\b/g, "proximo"],
    [/\bfuera de plazo\b/g, "atrasado"],
    [/\bpasad[oa]s? de fecha\b/g, "vencido"],
    [/\bse (me |nos )?(ha|han) pasado\b/g, "vencido"],
    [/\b(va|van|llega|llegan) (tarde|con retraso)\b/g, "atrasado"],
    // «Llevamos facturado» is what has been invoiced: nobody carries anything.
    [/\bllev(o|a|as|amos|an) (?=\S+([ai]do|cho)\b)/g, ""],
    // What is still to be done has many names: «por firmar», «sin firmar», «no se ha firmado».
    [/\b((faltan?|quedan?) )?(por|sin) (?=\S+[aei]r\b)/g, "pendiente "],
    [/\b(faltan?|quedan?) (?=\S+[aei]r\b)/g, "pendiente "],
    [/\bno (se )?(me |nos )?(he|ha|han|hemos) (?=\S+([ai]do|cho)\b)/g, "pendiente "],
];

// «darle», «apuntarme», «subirlo»: a verb with its pronoun.
const WITH_PRONOUN = /^(\S{2,}[aei]r|dar|ver)(me|te|se|nos|le|les|lo|la|los|las)$/;

// «Apruebo», «se devuelve»: the verbs that change their root, as they are looked up.
const CHANGED_ROOTS = new Map(
    (
        "aprueb:aprobar comprueb:comprobar cuento:contar recuent:recontar encuentr:encontrar " +
        "muestr:mostrar muev:mover renuev:renovar devuelv:devolver resuelv:resolver " +
        "vuelv:volver cierr:cerrar empiez:empezar pierd:perder denieg:denegar pid:pedir " +
        "despid:despedir sig:seguir sigu:seguir corrij:corregir corrig:corregir elij:elegir " +
        "elig:elegir recoj:recoger traig:traer pong:poner le:leer ve:ver valid:validar " +
        "traslad:trasladar olvid:olvidar"
    )
        .split(" ")
        .map((pair) => pair.split(":"))
);
const PRESENT = /(o|as?|an|es?|en)$/;

/** «Apruebo» is «aprobar»; any other word is left as it is. */
function infinitive(word) {
    return CHANGED_ROOTS.get(word) || CHANGED_ROOTS.get(word.replace(PRESENT, "")) || word;
}

// Words that mean the same for a guide: every one becomes the first of its line.
const SAME_WORDS = [
    "crear hacer registrar registro añadir agregar nuevo nueva nuevos nuevas alta meter poner introducir generar apuntar anotar rellenar create add new register enter make record",
    "buscar encontrar localizar find search locate",
    "ver consultar mirar revisar see view check look consult",
    "borrar eliminar quitar suprimir delete remove",
    "cambiar modificar editar corregir actualizar mover pasar change edit update move",
    "entregar dar doy da damos dan dado dio dieron dale prestar repartir give given deliver hand",
    "epi epis equipo proteccion ppe",
    "cotizacion cotizar presupuesto presupuestos quotation quote",
    "obra obras proyecto proyectos work works project",
    "trabajador empleado operario obrero albañil peon oficial gente persona plantilla employee worker staff people",
    "incorporar contratar contratado contratacion hire",
    "empresa compañia sociedad company",
    // «Apuntar» is to write down, and «apunte» what the accounting keeps.
    "apunte apuntes asiento asientos entry entries",
    // «Fichar» is to clock in, and «ficha» any record.
    "fichar fichaje fichado fichada fichados fichadas ficho",
    "expediente ficha fichas",
    "correo email mail",
    "proveedor suministrador vendor supplier",
    "cliente customer client",
    "factura facturacion invoice bill",
    "oportunidad oportunidades opportunity lead",
    "licitacion concurso licitar tender",
    "vehiculo coche furgoneta furgon camion flota vehicle car truck fleet",
    "averia averias averiado averiada averiados averiadas roto rota estropeado estropeada broken breakdown",
    "herramienta maquina maquinaria andamio hormigonera martillo radial taladro compresor tool machine scaffold mixer drill",
    "recibir recibido llegar llegado llegada entrado receive arrive",
    "aprobar aprobacion aceptar firmar firma autorizar validar approve approval sign signature validate",
    "rechazar rechazo denegar refuse reject deny",
    "caducar vencer expirar atrasar atraso retrasar retraso expire overdue late",
    "solicitud solicitar peticion request",
    "gasto gastar coste costar cuesta cuestan cost spend",
    // «Debemos» and «nos deben» are opposite things.
    "deuda deudas debemos owe",
    "deben debe owes",
    "curso formacion course training",
    // To certify is to say what has been built; the certificates are papers.
    "certificar certificacion certificado certify certification",
    "diploma certificados certificate certificates",
    "seguro poliza insurance policy",
    "prestamo prestamos loan",
];

const COMBINING_MARKS = /[\u0300-\u036f]/g;
const NOT_A_WORD = /[^\p{L}\p{N}]+/gu;

/** Lower case, without accents (ñ is kept: «año» is not «ano») nor punctuation. */
export function normalize(text) {
    return String(text ?? "")
        .toLowerCase()
        .replaceAll("ñ", "\u0001")
        .normalize("NFD")
        .replace(COMBINING_MARKS, "")
        .replaceAll("\u0001", "ñ")
        .replace(NOT_A_WORD, " ")
        .trim();
}

const PLURALS = ["es", "s"];
const ENDINGS = [
    "aciones",
    "iciones",
    "acion",
    "icion",
    "ando",
    "iendo",
    "aron",
    "ieron",
    "amos",
    "ado",
    "ada",
    "ido",
    "ida",
    "ing",
    "ed",
    "ar",
    "er",
    "ir",
    "an",
    "en",
    "a",
    "e",
    "o",
];

function cut(word, endings, shortest) {
    for (const ending of endings) {
        if (word.endsWith(ending) && word.length - ending.length >= shortest) {
            return word.slice(0, -ending.length);
        }
    }
    return word;
}

/** «Facturas» is «factura», but «facturación» is something else. */
export function singular(word) {
    return cut(word, /[aeiou]es$/.test(word) ? ["s"] : PLURALS, 3);
}

// «Ganamos», «vendemos».
const WE = /^(.{3,})[ae]mos$/;

/** The root of a word, good enough to join «entrega», «entregar» and «entregas». */
export function stem(word) {
    if (/^\d+$/.test(word) || word.length < 4) {
        return word;
    }
    if (WE.test(word)) {
        return word.replace(WE, "$1");
    }
    return cut(singular(word), ENDINGS, 3);
}

// The whole word goes first and its root after: «worker» has the root of «work»,
// but one is a person and the other a construction work.
const CANONICAL = new Map();
for (const line of SAME_WORDS) {
    const words = line.split(" ").map(normalize);
    const canonical = stem(words[0]);
    for (const word of words) {
        CANONICAL.set(word, canonical);
        const root = stem(word);
        if (!CANONICAL.has(root)) {
            CANONICAL.set(root, canonical);
        }
    }
}

/** The roots that stand for a general action («create», «see»): they weigh less. */
export const COMMON_ACTIONS = new Set(
    ["crear", "buscar", "ver", "borrar", "cambiar"].map((word) => stem(word))
);

/** The words of a text, with its expressions and its verbs in their plain form. */
function plainWords(text) {
    let plain = normalize(text);
    for (const [expression, meaning] of EXPRESSIONS) {
        plain = plain.replace(expression, meaning);
    }
    const words = plain.split(" ").filter(Boolean);
    return words.map((word) =>
        STOP_WORDS.has(word) ? word : infinitive(word.replace(WITH_PRONOUN, "$1"))
    );
}

/** The question words and the like: «where is a tool» and «give a tool» share the rest. */
export function smallWords(text) {
    return plainWords(text).filter((word) => STOP_WORDS.has(word) && !EMPTY_WORDS.has(word));
}

/** The words of a text that matter, as they are written. */
export function contentWords(text) {
    return plainWords(text).filter((word) => !STOP_WORDS.has(word));
}

/** The words of a text that matter, each one as its root and without repeating. */
export function keyWords(text) {
    const result = [];
    for (const word of contentWords(text)) {
        const root = stem(word);
        const canonical = CANONICAL.get(word) || CANONICAL.get(root) || root;
        if (!result.includes(canonical)) {
            result.push(canonical);
        }
    }
    return result;
}

/** Edit distance with swapped letters, up to a limit (beyond it, limit + 1). */
export function distance(a, b, limit) {
    if (Math.abs(a.length - b.length) > limit) {
        return limit + 1;
    }
    let beforeLast = [];
    let last = Array.from({ length: b.length + 1 }, (_, index) => index);
    for (let i = 1; i <= a.length; i++) {
        const row = [i];
        for (let j = 1; j <= b.length; j++) {
            const cost = a[i - 1] === b[j - 1] ? 0 : 1;
            row[j] = Math.min(row[j - 1] + 1, last[j] + 1, last[j - 1] + cost);
            if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
                row[j] = Math.min(row[j], beforeLast[j - 2] + 1);
            }
        }
        beforeLast = last;
        last = row;
    }
    return last[b.length];
}

/** How much two roots are alike, from 0 to 1: equal, one inside another or a typo. */
export function likeness(a, b) {
    if (a === b) {
        return 1;
    }
    const [short, long] = a.length <= b.length ? [a, b] : [b, a];
    if (/\d/.test(short) || short.length < 4) {
        return 0;
    }
    const extra = long.length - short.length;
    if (long.startsWith(short) && extra <= (short.length < 5 ? 1 : 3)) {
        return 0.85;
    }
    const allowed = short.length >= 9 ? 2 : 1;
    const edits = distance(a, b, allowed);
    return edits > allowed ? 0 : 0.9 - 0.1 * edits;
}
