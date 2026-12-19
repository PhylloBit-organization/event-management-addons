/* Agua Flash · contratar un plan o comprar packs; termina en el pago de la tienda */
(function () {
  "use strict";

  var form = document.getElementById("fx-form");
  if (!form) return;

  var MODE = form.getAttribute("data-mode") === "pack" ? "pack" : "plan";
  var PREFIXES = (form.getAttribute("data-zip-prefixes") || "").split(",")
    .map(function (p) { return p.trim(); })
    .filter(Boolean);
  var AREA = form.getAttribute("data-zip-area") || "";
  var PHONE = form.getAttribute("data-phone") || "";
  var PHONE_HREF = form.getAttribute("data-phone-href") || "";
  var ENDPOINT = form.getAttribute("data-endpoint");
  var SELECTED = form.getAttribute("data-selected") || "";
  // Con sesión iniciada no se piden los datos: el pago usa los de la cuenta
  var LOGGED = form.hasAttribute("data-logged");
  var LAST = 4;

  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var steps = form.querySelectorAll(".fx-step");
  var dots = document.querySelectorAll(".fx-steps li");
  var bar = document.querySelector(".fx-bar");
  var back = form.querySelector("[data-back]");
  var next = form.querySelector("[data-next]");
  var nextLabel = form.querySelector("[data-next-label]");
  var errorBox = form.querySelector(".fx-error");
  var step = 1;
  var busy = false;

  function val(name) {
    var el = form.elements[name];
    return el ? String(el.value || "").trim() : "";
  }
  function euros(cents) {
    return (cents / 100).toFixed(2).replace(".", ",").replace(/\B(?=(\d{3})+(?!\d))/g, ".") + " €";
  }

  // ---------- planes (de la página) ----------
  var PLANS = {};
  form.querySelectorAll(".fx-plan").forEach(function (label) {
    PLANS[label.getAttribute("data-plan")] = {
      name: label.getAttribute("data-name"),
      jugs: Number(label.getAttribute("data-jugs") || 0),
      cents: Number(label.getAttribute("data-cents") || 0)
    };
  });
  function plan() { return PLANS[val("plan")]; }

  // ---------- packs: carrito ----------
  var PACKS = {};
  form.querySelectorAll(".fx-pack").forEach(function (row) {
    PACKS[row.getAttribute("data-pack")] = {
      row: row,
      name: row.getAttribute("data-name"),
      cents: Number(row.getAttribute("data-cents") || 0),
      max: Number(row.getAttribute("data-max") || 20),
      qty: 0
    };
  });
  function cartLines() {
    return Object.keys(PACKS).map(function (k) { return PACKS[k]; }).filter(function (p) { return p.qty > 0; });
  }
  function cartTotal() {
    return cartLines().reduce(function (s, p) { return s + p.qty * p.cents; }, 0);
  }
  function cartCount() {
    return cartLines().reduce(function (s, p) { return s + p.qty; }, 0);
  }
  function setQty(id, qty) {
    var p = PACKS[id];
    p.qty = Math.max(0, Math.min(p.max, qty));
    var out = p.row.querySelector("output");
    out.textContent = p.qty;
    out.classList.remove("fx-bump");
    void out.offsetWidth;
    out.classList.add("fx-bump");
    p.row.classList.toggle("is-on", p.qty > 0);
    p.row.querySelector("[data-dec]").disabled = p.qty === 0;
    p.row.querySelector("[data-inc]").disabled = p.qty >= p.max;
    paintSummary();
    refresh();
  }

  // ---------- validaciones ----------
  var RULES = {
    name: function (v) { return v.length >= 2; },
    surname: function (v) { return v.length >= 2; },
    street: function (v) { return v.length >= 4; },
    city: function (v) { return v.length >= 2; },
    phone: function (v) {
      var d = v.replace(/\D/g, "");
      return d.length === 9 || (d.length === 11 && d.indexOf("34") === 0);
    },
    email: function (v) { return /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v); }
  };
  function cpValid() { return /^\d{5}$/.test(val("cp")); }
  function cpInZone() {
    var cp = val("cp");
    // 5 cifras: ese código y nada más; menos cifras: todos los que empiezan así
    return !PREFIXES.length || PREFIXES.some(function (p) {
      return p.length >= 5 ? cp === p : cp.indexOf(p) === 0;
    });
  }
  function valid(n) {
    if (n === 1) return MODE === "pack" ? cartCount() > 0 : !!plan();
    if (n === 2) {
      var lift = val("lift");
      return cpValid() && cpInZone() && !!lift && (lift === "si" || !!val("floor"));
    }
    if (n === 3) return LOGGED || Object.keys(RULES).every(function (k) { return RULES[k](val(k)); });
    if (n === 4) return form.elements.terms.checked;
    return true;
  }
  function markField(name, force) {
    var box = form.querySelector('[data-field="' + name + '"]');
    if (!box || !RULES[name]) return;
    var v = val(name);
    box.classList.toggle("is-error", !RULES[name](v) && (force || v.length > 0));
  }
  function shake() {
    next.classList.remove("fx-shake");
    void next.offsetWidth;
    next.classList.add("fx-shake");
  }
  function showErrors(n) {
    if (n === 2 && !cpValid()) form.querySelector('[data-field="cp"]').classList.add("is-error");
    if (n === 3) Object.keys(RULES).forEach(function (k) { markField(k, true); });
    if (n === 4) form.querySelector('[data-field="terms"]').classList.add("is-error");
    shake();
  }
  function refresh() {
    next.setAttribute("aria-disabled", valid(step) ? "false" : "true");
    if (step !== LAST) nextLabel.textContent = "Continuar";
    else if (MODE === "pack") nextLabel.textContent = "Ir al pago · " + euros(cartTotal());
    else nextLabel.textContent = "Ir al pago";
  }

  // ---------- resumen lateral ----------
  var sBody = document.querySelector(".fx-summary__body");
  var sCart = document.querySelector(".fx-summary__cart");
  var sEmpty = document.querySelector("[data-s-empty]");
  var sJugs = document.querySelector("[data-s-jugs]");

  function paintSummary() {
    if (MODE === "pack") {
      var lines = cartLines();
      sEmpty.hidden = lines.length > 0;
      sCart.hidden = lines.length === 0;
      var ul = document.querySelector("[data-s-cart]");
      ul.textContent = "";
      lines.forEach(function (p) {
        var li = document.createElement("li");
        var span = document.createElement("span");
        span.textContent = p.qty + " × " + p.name;
        var b = document.createElement("b");
        b.textContent = euros(p.qty * p.cents);
        li.appendChild(span);
        li.appendChild(b);
        ul.appendChild(li);
      });
      document.querySelector("[data-s-total]").textContent = euros(cartTotal());
      return;
    }
    var p = plan();
    if (!p) return;
    sEmpty.hidden = true;
    sBody.hidden = false;
    document.querySelector("[data-s-name]").textContent = p.name + (p.jugs ? " · " + p.jugs + " botellones" : "");
    document.querySelector("[data-s-price]").textContent = euros(p.cents);
    sJugs.classList.remove("is-full");
    sJugs.innerHTML = new Array(p.jugs + 1).join("<i></i>");
    requestAnimationFrame(function () {
      requestAnimationFrame(function () { sJugs.classList.add("is-full"); });
    });
  }

  // ---------- pasos ----------
  function go(n) {
    form.classList.toggle("is-back", n < step);
    step = n;
    steps.forEach(function (s) {
      s.classList.toggle("is-active", Number(s.getAttribute("data-step")) === n);
    });
    dots.forEach(function (li) {
      var d = Number(li.getAttribute("data-dot"));
      li.classList.toggle("is-done", d < n);
      li.classList.toggle("is-on", d === n);
    });
    bar.style.setProperty("--w", Math.min(100, (n / LAST) * 100) + "%");
    back.classList.toggle("is-hidden", n === 1);
    if (errorBox) errorBox.hidden = true;
    if (n === LAST) fillReview();
    refresh();
    var top = form.getBoundingClientRect().top + window.scrollY - 90;
    if (window.scrollY > top) window.scrollTo({ top: Math.max(0, top), behavior: reduce ? "auto" : "smooth" });
    var title = form.querySelector('.fx-step[data-step="' + n + '"] .fx-title');
    if (title) title.focus({ preventScroll: true });
  }

  function lines(el, parts) {
    el.textContent = "";
    parts.forEach(function (t, i) {
      if (i) el.appendChild(document.createElement("br"));
      el.appendChild(document.createTextNode(t));
    });
  }
  function fillReview() {
    var what = form.querySelector('[data-r="plan"]');
    if (MODE === "pack") {
      lines(what, cartLines().map(function (p) {
        return p.qty + " × " + p.name + " · " + euros(p.qty * p.cents);
      }).concat(["Total " + euros(cartTotal()) + " (IVA incluido)"]));
    } else {
      var p = plan();
      lines(what, [p.name + (p.jugs ? " · " + p.jugs + " botellones al mes" : ""), euros(p.cents) + " al mes (IVA incluido)"]);
    }
    var lift = val("lift") === "si" ? "Con ascensor" : "Sin ascensor · " + val("floor");
    lines(form.querySelector('[data-r="delivery"]'), ["Código postal " + val("cp"), lift]);
    if (LOGGED) {
      lines(form.querySelector('[data-r="contact"]'), ["Los de tu cuenta", "Los revisas en el siguiente paso"]);
      return;
    }
    var addr = val("street") + (val("door") ? ", " + val("door") : "") + " · " + val("city");
    lines(form.querySelector('[data-r="contact"]'), [val("name") + " " + val("surname"), val("phone") + " · " + val("email"), addr]);
  }

  // ---------- último paso: al carrito y al pago ----------
  function fail(message) {
    busy = false;
    next.classList.remove("is-busy");
    refresh();
    if (errorBox) {
      errorBox.textContent = message || "No se ha podido continuar. Inténtalo de nuevo.";
      errorBox.hidden = false;
    }
    shake();
  }
  function submitOrder() {
    if (busy) return;
    busy = true;
    next.classList.add("is-busy");
    nextLabel.textContent = "Preparando el pago…";
    if (errorBox) errorBox.hidden = true;
    var orderLines = MODE === "pack"
      ? cartLines().map(function (p) { return { id: Number(p.row.getAttribute("data-pack")), qty: p.qty }; })
      : [{ id: Number(val("plan")), qty: 1 }];
    var params = {
      mode: MODE,
      lines: orderLines,
      delivery: { zip: val("cp"), lift: val("lift"), floor: val("floor") },
      contact: {
        name: val("name"), surname: val("surname"), phone: val("phone"), email: val("email"),
        street: val("street"), door: val("door"), city: val("city")
      }
    };
    fetch(ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({ jsonrpc: "2.0", method: "call", params: params })
    }).then(function (r) { return r.json(); }).then(function (data) {
      var res = data && data.result;
      if (res && res.redirect) {
        window.location.assign(res.redirect);
      } else {
        fail(res && res.error);
      }
    }).catch(function () { fail(); });
  }

  next.addEventListener("click", function () {
    if (!valid(step)) { showErrors(step); return; }
    if (step < LAST) go(step + 1); else submitOrder();
  });
  back.addEventListener("click", function () { if (step > 1 && !busy) go(step - 1); });
  form.querySelectorAll("[data-go]").forEach(function (b) {
    b.addEventListener("click", function () { if (!busy) go(Number(b.getAttribute("data-go"))); });
  });
  form.addEventListener("submit", function (e) { e.preventDefault(); });
  form.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && e.target.tagName === "INPUT" && e.target.type !== "checkbox") {
      e.preventDefault();
      next.click();
    }
  });

  // ---------- cambios en el formulario ----------
  form.addEventListener("change", function (e) {
    var t = e.target;
    if (t.name === "plan") paintSummary();
    if (t.name === "lift") {
      form.querySelector("[data-floor]").hidden = t.value !== "no";
      if (t.value !== "no") form.querySelectorAll('input[name="floor"]').forEach(function (r) { r.checked = false; });
    }
    if (t.name === "lift" || t.name === "floor") {
      form.querySelector("[data-floor-warn]").hidden = !(val("lift") === "no" && val("floor") === "3ª planta o más");
    }
    if (t.name === "terms") form.querySelector('[data-field="terms"]').classList.remove("is-error");
    refresh();
  });

  if (MODE === "plan") {
    var calcBtn = form.querySelector(".fx-calc-toggle");
    var calc = document.getElementById("fx-calc");
    if (calcBtn && calc) {
      calcBtn.addEventListener("click", function () {
        calc.hidden = !calc.hidden;
        calcBtn.setAttribute("aria-expanded", calc.hidden ? "false" : "true");
      });
    }
    var out = form.querySelector(".fx-calc__out");
    form.querySelectorAll("[data-people]").forEach(function (b) {
      b.addEventListener("click", function () {
        var people = Number(b.getAttribute("data-people"));
        // El plan con tantos botellones como personas (o el más cercano por arriba)
        var ids = Object.keys(PLANS).filter(function (k) { return PLANS[k].jugs; })
          .sort(function (a, c) { return PLANS[a].jugs - PLANS[c].jugs; });
        var pick = ids.filter(function (k) { return PLANS[k].jugs >= people; })[0] || ids[ids.length - 1];
        if (!pick) return;
        form.querySelectorAll("[data-people]").forEach(function (x) { x.classList.toggle("is-on", x === b); });
        form.querySelectorAll(".fx-plan").forEach(function (l) { l.classList.toggle("is-rec", l.getAttribute("data-plan") === pick); });
        var radio = form.querySelector('input[name="plan"][value="' + pick + '"]');
        radio.checked = true;
        radio.dispatchEvent(new Event("change", { bubbles: true }));
        out.textContent = "";
        out.appendChild(document.createTextNode("Para " + b.textContent.trim() + " personas te recomendamos "));
        var strong = document.createElement("b");
        strong.textContent = PLANS[pick].jugs + " botellones al mes";
        out.appendChild(strong);
        out.appendChild(document.createTextNode(". Siempre puedes pedir un garrafón extra por 7 €."));
      });
    });
  } else {
    form.querySelectorAll(".fx-pack").forEach(function (row) {
      var id = row.getAttribute("data-pack");
      row.querySelector("[data-inc]").addEventListener("click", function () { setQty(id, PACKS[id].qty + 1); });
      row.querySelector("[data-dec]").addEventListener("click", function () { setQty(id, PACKS[id].qty - 1); });
      row.querySelector("[data-dec]").disabled = true;
    });
    var filter = form.querySelector(".fx-filter");
    if (filter) {
      filter.addEventListener("click", function (e) {
        var b = e.target.closest("button[data-brand]");
        if (!b) return;
        filter.querySelectorAll("button").forEach(function (x) { x.classList.toggle("is-on", x === b); });
        var brand = b.getAttribute("data-brand");
        Object.keys(PACKS).forEach(function (k) {
          var row = PACKS[k].row;
          var show = brand === "all" || row.getAttribute("data-brand") === brand;
          row.classList.toggle("is-off", !show);
          row.classList.remove("is-in");
          if (show) { void row.offsetWidth; row.classList.add("is-in"); }
        });
      });
    }
  }

  // ---------- paso 2: código postal ----------
  var cpMsg = form.querySelector(".fx-cp-msg");
  var OK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.2 4.2L19 7"/></svg>';
  form.elements.cp.addEventListener("input", function () {
    var el = form.elements.cp;
    el.value = el.value.replace(/\D/g, "").slice(0, 5);
    form.querySelector('[data-field="cp"]').classList.remove("is-error");
    cpMsg.className = "fx-cp-msg";
    cpMsg.textContent = "";
    if (cpValid()) {
      if (cpInZone()) {
        cpMsg.classList.add("is-ok");
        cpMsg.innerHTML = OK + "Llegamos a tu zona.";
      } else {
        cpMsg.classList.add("is-ko");
        cpMsg.textContent = "Todavía no repartimos en ese código postal." +
          (AREA ? " Llegamos a " + AREA + "." : "");
        if (PHONE) {
          cpMsg.appendChild(document.createTextNode(" Llámanos al "));
          var a = document.createElement("a");
          a.href = PHONE_HREF;
          a.textContent = PHONE;
          cpMsg.appendChild(a);
          cpMsg.appendChild(document.createTextNode(" y lo vemos."));
        }
      }
    }
    refresh();
  });

  // ---------- paso 3: datos ----------
  Object.keys(RULES).forEach(function (k) {
    var el = form.elements[k];
    if (!el) return;
    el.addEventListener("blur", function () { markField(k, false); });
    el.addEventListener("input", function () {
      if (RULES[k](val(k))) form.querySelector('[data-field="' + k + '"]').classList.remove("is-error");
      refresh();
    });
  });

  // ---------- arranque: lo elegido en la portada ----------
  if (MODE === "pack") {
    if (PACKS[SELECTED]) setQty(SELECTED, 1);
  } else if (PLANS[SELECTED]) {
    form.querySelector('input[name="plan"][value="' + SELECTED + '"]').checked = true;
    paintSummary();
  }
  go(1);
})();
