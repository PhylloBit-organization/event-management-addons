/**
 * What is said to the frog as if it were a person: «what is your name», «tell me a
 * joke». It answers at once and for free, and it does not take it for something of Odoo.
 * Only when the whole phrase says so: «hello, how do I add a contact» is a question.
 * Pure functions, without Odoo: they are tested in tests_local.
 */

import { normalize } from "./text";

// How a phrase starts before what matters, and what it is when there is nothing else.
const STARTS = [
    ["thanks", "no (muchas )?gracias|no (thanks|thank you)"],
    ["thanks", "((muchas|muchisimas|mil) )?gracias( por (todo|(la|tu) ayuda|ayudarme))?"],
    ["thanks", "(many )?thanks( (a lot|so much))?|thank you( (so|very) much)?( for (everything|your help))?"],
    ["hello", "hola+|holi|(muy )?buen[oa]s( (dias|tardes|noches))?|buen dia"],
    ["hello", "hello|hi|hey|good (morning|afternoon|evening)"],
    ["ok", "ok(ay|ey|is)?|vale|listo|perfecto|genial|estupendo|entendido|de acuerdo|(muy )?bien"],
    ["ok", "fine|great|perfect|got it|all right"],
    ["", "oye|bueno|pues|pero|entonces|a ver|dime|y|tu|por favor|please|and|so|but|tell me"],
    ["", "((me gustaria|quiero|queria|quisiera) saber|te pregunto|una pregunta)( si)?"],
    ["", "((querid[oa]|mi) )?(rana|ranita|phyllobit|frog|froggy|amig[oa])"],
].map(([kind, words]) => [kind, new RegExp(`^(?:${words})(?: |$)`)]);
// Of what has been said at the start, the first one of these is the one to answer.
const FIRST = ["thanks", "hello", "ok"];
// Two things in one phrase: «who are you and what can you do».
const TWO = /^(.+?) (?:y|e|and) (.+)$/;

const AI = "ia|ai|robot|bot|chatbot|maquina|programa|persona|human[oa]|ser humano|inteligencia artificial";
const BRANDS =
    "chat ?gpt|gpt|claude|haiku|sonnet|opus|anthropic|gemini|copilot|siri|alexa|openai|deepseek|llama|mistral|grok";
// What thinks behind the frog.
const MIND =
    "ia|ai|llm|inteligencia( artificial)?|(modelo|motor|razonamiento|tipo)( de (la )?(ia|ai|lenguaje|inteligencia artificial))?|tecnologia|cerebro";
const TURNED_ON = "activ[oa]|(activ|conect|integr)ad[oa]|encendid[oa]|puesta|lista|funcionando";
const WOW =
    "increible|impresionante|genial|sorprendente|asombros[oa]|alucinante|espectacular|chul[oa]|util|dificil|" +
    "avanzad[oa]|interesante|divertid[oa]|especial|potente|poderos[oa]|inteligente|guay|bacan[oa]?|chever[ea]|top";
const WOW_EN = "amazing|incredible|impressive|useful|interesting|powerful|advanced|surprising";
// What has been said to the frog, and what becomes of it.
const TOLD =
    "(lo que (te |me |yo |se |os )*(he |han |hemos )?(pregunt|dig|dij|dich|escrib|escrit|habl|cuent|pid|ped)\\S*|" +
    "(mis|las|tus|nuestras?|estas?|la) (preguntas?|respuestas?|conversacion(es)?|charlas?)|" +
    "(el|tu) historial (de (las )?(preguntas|conversaciones)|del chat))( (contigo|a ti|aqui|anteriores))?";
const KEPT = "(guard|grab|almacen|registr|qued|conserv|borr|elimin|recuerd)\\S*";
const TOLD_EN =
    "((my|our|the|these|those) (questions?|answers?|conversations?|chats?)|what i (ask|write|type|say|tell)( you)?|" +
    "this (chat|conversation))";
const KEPT_EN = "(saved?|stored?|kept|keep|record(ed)?|deleted?|remember|logged)";
const SECRET = "(privad|confidencial|anonim|segur|secret)\\S*";
const NICE =
    "genial|list[oa]|maj[oa]|bonit[oa]|guap[oa]|lind[oa]|bell[oa]|hermos[oa]|precios[oa]|mon[oa]|simpatic[oa]|" +
    "inteligente|increible|mejor|maravill\\S*|crack|util|buen[oa]|divertid[oa]|gracios[oa]|chul[oa]|bacan[oa]?|" +
    "chever[ea]|espectacular|fantastic[oa]|estupend[oa]|encant\\S*|sol|amor|cielo|tiern[oa]|adorable|monada|pasada|bien";
const NICE_EN =
    "great|cute|awesome|amazing|nice|smart|best|helpful|beautiful|funny|lovely|cool|pretty|clever|genius|useful";
const NASTY =
    "tont[oa]|mal[oa]|inutil|lent[oa]|torpe|pesad[oa]|fe[oa]|estupid[oa]|idiota|peor|basura|molest[oa]|burr[oa]|" +
    "tonteria|porqueria|desastre|horrible";
const NASTY_EN = "stupid|bad|useless|slow|dumb|annoying|worst|idiot|terrible|ugly";
const JOKE = "chist\\S*|bromas?|adivinanzas?|curiosidad\\S*|algo (gracioso|divertido|chistoso)";
const NOTHING = "( ((para|de|a|en) )?nada| bien)?";
const SOMETHING = "( (con (una cosa|algo)|en algo|un momento))?";

export const TALK = {
    name: [
        "(como|cual) (te llamas|te llaman|es tu nombre|te puedo llamar|puedo llamarte)",
        "como se llama( usted| (la|esta) ran(a|ita))?",
        "(dime tu|tu|tienes) nombre",
        "what(s| s| is) your name",
        "do you have a name",
    ],
    about: [
        "(quien|que) (eres|es usted|es (la|esta) ran(a|ita))",
        "que (sabes|puedes|puede|eres capaz de) hacer( por mi)?",
        "que haces( por mi)?",
        "para que (sirves|estas)",
        "(en que|como) (me )?(puedes ayudar(me)?|puede ayudar(me)?|ayudas)",
        "como funcionas",
        "presentate",
        "(hablame|cuentame)( algo)? (de|sobre) ti",
        "(who|what) are you",
        "what (can|do) you do( for me)?",
        "how (can|do|could) you help( me)?",
        "how do you work",
        "what are you for",
        "(tell me about|introduce) yourself",
    ],
    how: [
        "que tal( (estas|te va|todo|andas|va( todo)?|(el|tu) dia))?",
        "como (estas|esta( usted)?|te va( todo)?|andas|te encuentras|te sientes|va( todo)?|lo llevas|vas|amaneciste)( hoy)?",
        "todo bien",
        "que (hay|pasa|onda|mas|hubo|cuentas)( de nuevo)?",
        "how are (you|things)( (doing|today))*",
        "how(s| s| is) (it going|everything|your day)( today)?",
        "what(s| s| is) up",
    ],
    machine: [
        `(eres|hablo con|estoy hablando con) ((una?|la) )?(${AI})( (de verdad|real|artificial))?( o .*)?`,
        "eres (una rana|real|de verdad)( o .*)?",
        "hay alguien( ahi)?",
        `(are you|am i (talking|speaking) (to|with)) ((an?|the) )?(ai|robot|bot|chatbot|machine|program|person|human( being)?|real( person)?|alive)( or .*)?`,
        "is (anybody|anyone|somebody|someone) there",
    ],
    brain: [
        `(ya )?(tienes|usas|utilizas|llevas|hay|(funcionas|trabajas) con)( ya)?( (una?|la))? (ia|ai|inteligencia artificial)( (ya|de verdad|${TURNED_ON}))*`,
        `(ya )?((esta|funciona)( (ya|${TURNED_ON}))* (la|tu) (ia|inteligencia artificial)|(la|tu) (ia|inteligencia artificial) (ya )?(esta|funciona))( (ya|${TURNED_ON}))*`,
        `(con )?(que|cual)( version de)? (${MIND})( es (la|el) que)? (usas|utilizas|empleas|tienes|eres|llevas|funcionas|trabajas|hay|estas usando)( (por dentro|por detras|detras|dentro|actualmente|ahora( mismo)?|aqui))*( (${BRANDS})( o .*)?)?`,
        `cual es (la|el|tu) (${MIND})( que (usas|utilizas|empleas|tienes|llevas))?( (por dentro|por detras|detras|actualmente|ahora))*`,
        `(eres|usas|utilizas|tienes|llevas|(funcionas|trabajas|hablo|estoy hablando|estas hech[oa]) con)( (el|la|un|una))? (${BRANDS})( .*)?`,
        "(what|which)( (kind|type|version) of)? (ai|llm|model|ai model|language model|artificial intelligence|brain) (do you (use|have|run on)|are you( (using|running( on)?|based on))?|powers you|is behind (you|this))( .*)?",
        "(do you (have|use)|are you using|is there) ((an|any) )?(ai|artificial intelligence)( .*)?",
        "is (the|your) (ai|artificial intelligence) (on|working|enabled|connected|active)",
        `(are you|do you use|are you (using|based on|running on)|am i (talking|speaking) (to|with))( (an?|the))? (${BRANDS})( or .*)?`,
    ],
    memory: [
        `((donde|como|cuanto( tiempo)?|en que (sitio|lugar|lado|apartado|parte|menu)) )?((se|me|tu) )*${KEPT} ${TOLD}( .{1,40})?`,
        `${TOLD} ((donde|en que \\S+) )?((se|me) )*${KEPT}( .{1,40})?`,
        `(quien(es)?|alguien|(mi|el|la) (jef[ea]|empresa|administrador\\S*)) ((mas|puede|pueden) )*(ve|ven|ver|lee|leen|leer|tienen? acceso a) ${TOLD}`,
        `(donde|como) (veo|encuentro|busco|estan?|puedo ver) (lo que te .*|mis preguntas|nuestras? (conversacion(es)?|charlas?)|(el|tu) historial (de (las )?(preguntas|conversaciones)|del chat))`,
        `${TOLD} (quien(es)?|alguien) (l[oa]s? )?(ve|ven|lee|leen|pueden? (ver|leer)(l[oa]s?)?)`,
        `te (acuerdas|olvidas) (de )?${TOLD}`,
        "me (espias|vigilas|grabas|controlas)",
        `(es|son) ${SECRET} (${TOLD}|esto|este chat|hablar contigo)`,
        `(${TOLD}|esto|este chat|hablar contigo) (es|son) ${SECRET}`,
        `((where|for how long|how long) )?(are|is|do you|will you) ${TOLD_EN} ${KEPT_EN}( .{1,40})?`,
        `((where|for how long|how long) )?do you ${KEPT_EN} ${TOLD_EN}( .{1,40})?`,
        `who (else )?(can )?(sees?|reads?|has access to) ${TOLD_EN}`,
        `(is|are) (${TOLD_EN}|this) (private|confidential|anonymous|secret|safe)`,
        "are you (spying on|recording|watching) me",
    ],
    cost: [
        "cuanto (cuestas|vales|cobras|gastas)( .*)?",
        "cuanto (cuesta|vale|gasta) (usarte|preguntarte|hablar contigo|cada pregunta|(la|tu) (ia|inteligencia artificial)|(el|este) asistente)( .*)?",
        "eres (gratis|gratuit[oa]|de pago|car[oa])( .*)?",
        "(es|esto es) (gratis|gratuit[oa]|de pago|car[oa])( (usarte|preguntarte|hablar contigo|esto|(la|tu) ia|(el|este) asistente))?",
        "(cuestas|gastas|cobras)( dinero)?( .*)?",
        "how much (do you|does (this|it|the ai|each question)) cost( .*)?",
        "(are you|is (this|it)) (free|expensive|paid)( .*)?",
        "do you cost( .*)?",
    ],
    maker: [
        "quien te (ha )?(creo|creado|hizo|hecho|program[oa]\\S*|invent[oa]\\S*|diseñ[oa]\\S*|desarroll[oa]\\S*)",
        "quien (es|son) tus? (creador|dueñ|jef|autor|padre|madre)\\S*",
        "de (donde|quien) (eres|vienes|sales)",
        "who (made|created|built|designed|programmed|developed) you",
        "who(s| s| is) your (maker|creator|owner|boss|author)",
        "where (are you|do you come) from",
    ],
    me: [
        "(cuantos años|que edad) tienes",
        "cuando (naciste|es tu cumpleaños|cumples años)",
        "donde (vives|duermes|estas)",
        "que (comes|bebes|te gusta)( .*)?",
        "te gustan?( .*)?",
        "(cual es|que|cual) tu .*favorit[oa]( .*)?",
        "tienes (novi[oa]|pareja|marido|mujer|hij[oa]s|familia|herman[oa]s|amig[oa]s|hambre|sueño|frio|calor|sed|miedo|sentimientos)( .*)?",
        "sabes (cantar|nadar|cocinar|hablar|leer|volar|contar|croar)( .*)?",
        "estas (triste|content[oa]|feliz|cansad[oa]|enfadad[oa]|enojad[oa]|casad[oa]|solter[oa]|aburrid[oa]|ahi|despiert[oa]|dormid[oa]|sol[oa]|viv[oa])",
        "eres (chic[oa]|macho|hembra|niñ[oa]|hombre|mujer|venenos[oa])( o .*)?",
        "duermes( .*)?",
        "how old are you",
        "when (were you born|is your birthday)",
        "where (do you (live|sleep)|are you)",
        "what do you (eat|like|drink)( .*)?",
        "what(s| s| is) your favou?rite .*",
        "do you (like|love|sleep|eat|dream|sing|swim|have (a )?(boyfriend|girlfriend|family|friends|feelings))( .*)?",
        "are you (happy|sad|tired|hungry|married|single|asleep|awake|there|bored|poisonous|a (boy|girl))( or .*)?",
    ],
    bye: [
        "adios+|cha[ou]+",
        "hasta (luego|mañana|pronto|otra|la vista|(el|la) .*)",
        "nos vemos( .*)?",
        "me (voy|tengo que ir)( ya| a (casa|comer|dormir|descansar))?",
        "(que )?descanses?",
        "(good ?)?bye( bye)?",
        "see you( (later|soon|tomorrow))?",
        "good night",
        "i (have to go|m leaving|am leaving)",
    ],
    wish: [
        "feli(z|ces) .*",
        "((que )?(tengas|tenga|pases) )?(un )?(muy )?buen (finde|fin de semana|viaje|año|puente|dia)( .*)?",
        "(merry|happy) .*",
        "have a (nice|good|great|lovely) .*",
    ],
    praise: [
        `(eres|que|te ves) ((muy|tan|super|mas|una?|el|la|lo) )*(${NICE})( (eres|estas|te ves|trabajas|lo haces|de tod[oa]s))?`,
        `estas (muy |tan |super )?(guap|bonit|lind|hermos|precios|chul|genial)\\S*`,
        "me (encantas|gustas|caes (muy )?bien|has ayudado( mucho)?|ayudas mucho|has servido( mucho)?)( .*)?",
        "te (quiero|amo|adoro)( .*)?",
        "((muy )?buen|gran) trabajo",
        "bien hecho",
        "lo (haces|has hecho) (muy |tan )?(bien|genial)",
        "felicidades|enhorabuena",
        `(you( are|re| re)|so|very|how) ((so|very|really|the|an?) )*(${NICE_EN})( (frog|one))?`,
        "i (really )?(love|like) you( .*)?",
        "(good|great|nice|excellent) (job|work)",
        "well done",
        "congratulations",
    ],
    sorry: [
        `no (me )?(entiendes|ayudas|sirves|funcionas|sabes|comprendes|aciertas|has entendido|has ayudado)${NOTHING}`,
        `(eres|que|estas) ((muy|mas|tan|una?|la) )*(${NASTY})( eres)?`,
        "((eso|esto) )?no (es|era) (eso|asi|correcto|cierto|verdad|lo que .*)",
        "((eso|esto) )?(esta mal|es falso)",
        "te (equivocas|has equivocado|equivocaste)",
        `(eso )?no (me )?(sirve|ayuda|gusta)${NOTHING}`,
        "no|ningun[oa]( de (es[oa]s|est[oa]s))?|nada de eso",
        "you (don ?t|do not|didn ?t|did not) (understand|help|work)( (me|anything|at all))*",
        `you( are|re| re) ((so|very|really|an?|the) )*(${NASTY_EN})`,
        "(that|this|it)( is|s| s) (wrong|bad|not (it|right|true|what .*))",
        "(that|it) (doesn ?t|does not|didn ?t) help( me)?",
    ],
    quiet: [
        "calla(te|da)?( ya)?|silencio",
        "(vete|largate|fuera|desaparece)( (de aqui|ya))?",
        "dejame( (en paz|tranquil[oa]|sol[oa]|trabajar))?",
        "no (me )?molestes( mas)?",
        "duermete|a dormir|vete a dormir",
        "shut up|(be|keep) quiet|silence",
        "go (away|to sleep)",
        "leave me alone",
        "(don ?t|do not|stop) bother(ing)?( me)?",
    ],
    joke: [
        `(cuentame|cuenta|dime|di|sabes|te sabes|quiero|dame|tienes)( (un|algun|otro|mas|unos|una|otra|alguna))? (${JOKE})( .*)?`,
        "(un|otro) chiste",
        "cuentame algo",
        "haz(me|nos) reir",
        "me aburro|estoy (muy )?aburrid[oa]",
        "(tell|say|do you know)( (me|us))?( (a|another|any|some))? (jokes?|riddle|something funny)( .*)?",
        "another joke",
        "make me laugh",
        "i( m| am) bored",
    ],
    best: [
        `((que|cual|muestrame|enseñame|cuentame|haz|hazme) )*(es )?(lo|la cosa|el truco|la funcion) (mejor|mas (${WOW}))( (que )?(puedas?|puedes|sabes|sepas|haces|tienes|ofreces|eres capaz de)( (hacer|ofrecer|mostrar|enseñar)(me)?)?| de ti)?( (por mi|aqui|en odoo))?`,
        "(sorprende|impresiona|asombra)me( .*)?",
        `(muestrame|enseñame|haz|hazme) (algo|una cosa|un truco)( (mas|muy))? (${WOW})( .*)?`,
        "(demuestrame|enseñame|muestrame)( todo)? (lo )?que (sabes|puedes)( hacer)?",
        "que (cosas )?(mas )?(te (puedo|podria) (preguntar|pedir)|(puedo|podria) (preguntarte|pedirte))( aqui)?",
        "que me recomiendas (preguntarte|pedirte|probar)( (primero|contigo))?",
        "(dame|dime|ponme) ((un|algun|algunos|unos) )?ejemplos? de (lo que|cosas que|que) (sabes|puedes|te puedo)( .*)?",
        `((what(s| s| is)|show me) )?(the )?(best|coolest|greatest|smartest|most (${WOW_EN}))( thing)? (that )?you (can (do|offer|show me)|do|have)( .*)?`,
        "(surprise|impress|amaze) me( .*)?",
        `show me (what you (can do|know|have got|ve got)|something (cool|${WOW_EN}))`,
        "what (else )?(can|could|should) i ask( you)?",
    ],
    aside: [
        "(me )?(tapas|estorbas)( .*)?",
        "estas en( el)? medio( .*)?",
        "(quita|aparta|mueve|corre)te( .*)?",
        "(como|donde) te (muevo|quito|aparto|escondo|oculto|arrastro|cierro|apago|desactivo|cambio de sitio)( .*)?",
        "(como )?(te )?(puedo|se puede) (mover|quitar|apartar|esconder|ocultar|arrastrar|apagar|cerrar)te( .*)?",
        "te puedo (mover|quitar|apartar|esconder|ocultar|arrastrar|apagar|cerrar)( .*)?",
        "you( are|re| re) (in the way|covering .*)",
        "(move|get) (away|aside|over|out of the way)",
        "(how|where) (do|can) i (move|hide|close|drag|turn off|disable) you( .*)?",
        "can i (move|hide|close|drag|turn off|disable) you( .*)?",
    ],
    jump: [
        "((puedes|sabes|quiero que|a ver si) )?(salt(a|ar|es)|brin(ca|car|ques)|bail(a|ar|es)|salud(a|ar|es))( (para mi|otra vez|mas( alto)?|un poco|conmigo|ahora))?",
        "((puedes|sabes) )?(da|dame|dar|haz|hazme|hacer) (un|una|otro|otra) (salto|saltito|brinco|voltereta|vuelta|pirueta|truco|baile)",
        "((can|could|do) you )?(jump|hop|dance|wave)( (for me|again|higher|now))?",
        "do (a|another) (flip|trick|jump|dance)",
    ],
    time: [
        "((me )?dices |dime |sabes )?(que|la) hora( (es|son|tienes))?( ya)?",
        "((me )?dices |dime |sabes )?(a |en )?que (dia|fecha|mes|año)( de la semana)? (es|estamos)( hoy)?",
        "a (cuanto|cuantos|que) estamos( hoy)?",
        "(cual es )?la fecha( de hoy)?",
        "what(s| s| is)? ?(the )?(time|date|day)( (is it|it is))?( (today|now))?",
        "what (day|date) is (it|today)( today)?",
    ],
    lost: [
        "(yo )?no (se|entiendo|comprendo)( (nada|que hacer|por donde (empezar|empiezo)|como (empezar|seguir)))?",
        "(estoy|ando|me siento) ((muy|un poco|algo|totalmente|completamente) )?(perdid|liad|atascad|bloquead|confundid)[oa]",
        "me he (perdido|liado|atascado)",
        "(soy|estoy) nuev[oa]( en (la empresa|odoo))?",
        "por donde (empiezo|empezamos|empezar)",
        "(ahora )?que (hago|hacemos)( (ahora|yo))?",
        "i( m| am) ((a bit|so|very|totally|completely) )?(lost|stuck|confused|new( to odoo)?)",
        "i (don ?t|do not) (know|understand)( (what to do|anything|where to (start|begin)|how to start))?",
        "(where|how) do i (start|begin)",
        "(now )?what (do|should) i do( (now|next))?|what now",
    ],
    help: [
        `((necesito|quiero|busco|dame) )?((un poco de|tu|una|algo de) )?(ayuda|ayudita|ayudame|auxilio|socorro)( (ya|urgente))?${SOMETHING}`,
        `(me )?(puedes|podrias|puede|podria) (ayudar(me)?|echar(me)? una mano)${SOMETHING}`,
        `(necesito|quiero) que me ayudes${SOMETHING}`,
        "echame una mano",
        "(tengo )?una (duda|pregunta|consulta)",
        "((i need|i want) )?(some |your )?help( me)?( with something)?",
        "(can|could|will) you help( me)?( with something)?",
        "i (have|ve got) a question",
    ],
};
const KINDS = Object.entries(TALK).map(([kind, phrases]) => [
    kind,
    new RegExp(`^(?:${phrases.join("|")})$`),
]);
const LAST = / (rana|ranita|phyllobit|frog|froggy|amig[oa]|por favor|please|gracias|thanks|thank you)$/;

/**
 * What the user says to the frog, and not about Odoo.
 *
 * @param {string} text
 * @returns {string} "hello", "name", "joke"… (the keys of TALK, and the ones of FIRST), or
 *   "" when it is a question like any other
 */
export function smallTalk(text) {
    let rest = normalize(text);
    if (!rest) {
        // «???» asks for help too.
        return /\?/.test(text) ? "help" : "";
    }
    const said = new Set();
    while (rest) {
        const talk = KINDS.find(([, expression]) => expression.test(rest));
        if (talk) {
            return talk[0];
        }
        const [kind, courtesy] =
            STARTS.find(([, expression]) => expression.test(rest)) || ["", LAST];
        if (!courtesy.test(rest)) {
            const [, one, other] = TWO.exec(rest) || [];
            // The second one is what they want to know.
            return one && smallTalk(one) ? smallTalk(other) : "";
        }
        said.add(kind);
        rest = rest.replace(courtesy, "");
    }
    return FIRST.find((kind) => said.has(kind)) || "hello";
}
