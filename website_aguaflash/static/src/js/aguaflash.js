/* Agua Flash · rediseño de la home (maqueta local, v1) */
(function () {
  "use strict";

  var html = document.documentElement;
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Entrada de la portada
  requestAnimationFrame(function () {
    requestAnimationFrame(function () { html.classList.add("af-ready"); });
  });

  // Cabecera: sombra al bajar y menú del móvil
  var nav = document.getElementById("af-nav");
  var toggle = nav.querySelector(".af-nav__toggle");
  toggle.addEventListener("click", function () {
    var open = nav.classList.toggle("is-open");
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
  });
  nav.querySelectorAll(".af-menu a").forEach(function (a) {
    a.addEventListener("click", function () {
      nav.classList.remove("is-open");
      toggle.setAttribute("aria-expanded", "false");
    });
  });

  // Pasos de «Cómo funciona»: la línea se llena al bajar
  var steps = document.querySelector("[data-progress]");
  var stepItems = steps ? steps.querySelectorAll(".af-step") : [];

  function onScroll() {
    nav.classList.toggle("is-scrolled", window.scrollY > 8);
    if (!steps) return;
    var vh = window.innerHeight;
    var r = steps.getBoundingClientRect();
    var p = Math.min(1, Math.max(0, (vh * 0.62 - r.top) / (r.height - 40)));
    steps.style.setProperty("--p", p.toFixed(3));
    stepItems.forEach(function (li) {
      li.classList.toggle("is-on", li.getBoundingClientRect().top < vh * 0.62);
    });
  }
  var ticking = false;
  window.addEventListener("scroll", function () {
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(function () { ticking = false; onScroll(); });
  }, { passive: true });
  onScroll();

  // Aparición al hacer scroll
  var revealed = document.querySelectorAll("[data-reveal]");
  if (!reduce && "IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) {
          e.target.classList.add("is-in");
          io.unobserve(e.target);
        }
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.12 });
    revealed.forEach(function (el) { io.observe(el); });
  } else {
    revealed.forEach(function (el) { el.classList.add("is-in"); });
  }

  // Marcas: cinta continua; la del centro crece y toma su color (simétrico a ambos lados)
  var marquee = document.querySelector("[data-marquee]");
  if (marquee) {
    var marks = marquee.querySelectorAll("li");
    var running = false;
    var lens = function () {
      var box = marquee.getBoundingClientRect();
      var mid = box.left + box.width / 2;
      var reach = Math.max(220, box.width * 0.3);
      marks.forEach(function (li) {
        var r = li.getBoundingClientRect();
        var d = Math.abs(r.left + r.width / 2 - mid) / reach;
        var t = d >= 1 ? 0 : 1 - d * d * (3 - 2 * d);
        li.style.setProperty("--t", t.toFixed(3));
      });
    };
    var loop = function () {
      if (!running) return;
      lens();
      requestAnimationFrame(loop);
    };
    if (reduce || !("IntersectionObserver" in window)) {
      lens();
    } else {
      new IntersectionObserver(function (entries) {
        var visible = entries[0].isIntersecting;
        if (visible && !running) {
          running = true;
          requestAnimationFrame(loop);
        } else if (!visible) {
          running = false;
        }
      }).observe(marquee);
    }
  }

  // Nuestras aguas: escena del manantial; al bajar aparecen las tres aguas una por una
  var spring = document.querySelector("[data-spring]");
  if (spring) {
    var rnd = function (a, b) { return a + Math.random() * (b - a); };
    var fill = function (sel, n, vars) {
      var box = spring.querySelector(sel);
      for (var i = 0; i < n; i++) {
        var dot = document.createElement("i");
        var v = vars(i);
        Object.keys(v).forEach(function (k) { dot.style.setProperty(k, v[k]); });
        box.appendChild(dot);
      }
    };
    fill(".af-spring__motes", 30, function () {
      return { "--x": rnd(2, 98) + "%", "--y": rnd(8, 80) + "%", "--s": rnd(2, 4.5) + "px", "--d": rnd(7, 15) + "s", "--dl": -rnd(0, 15) + "s", "--dx": rnd(-30, 30) + "px" };
    });
    fill(".af-spring__stream", 22, function () {
      return { "--x": rnd(-60, 60) + "px", "--s": rnd(5, 15) + "px", "--d": rnd(5, 9) + "s", "--dl": -rnd(0, 9) + "s", "--w": rnd(8, 26) + "px" };
    });
    fill(".af-spring__burst", 18, function () {
      return { "--x": rnd(-40, 40) + "px", "--s": rnd(6, 18) + "px", "--d": rnd(1.4, 2.4) + "s", "--dl": rnd(0, .35) + "s", "--bx": rnd(-260, 260) + "px", "--by": -rnd(35, 75) + "vh" };
    });

    // Letras del nombre, para que suban una a una
    spring.querySelectorAll(".af-spring__name").forEach(function (h) {
      var text = h.textContent;
      h.setAttribute("aria-label", text);
      h.textContent = "";
      Array.prototype.forEach.call(text, function (c, k) {
        var s = document.createElement("span");
        s.className = "ch";
        s.setAttribute("aria-hidden", "true");
        s.style.setProperty("--k", k);
        s.textContent = c;
        h.appendChild(s);
      });
    });

    var items = spring.querySelectorAll(".af-spring__item");
    var navs = spring.querySelectorAll(".af-spring__nav button");
    var burst = spring.querySelector(".af-spring__burst");
    var current = -1;
    var flashTimer = null;

    var show = function (idx) {
      if (idx === current) return;
      current = idx;
      items.forEach(function (it, i) { it.classList.toggle("is-on", i === idx); });
      navs.forEach(function (b, i) { b.classList.toggle("is-on", i === idx); });
      burst.classList.remove("is-go");
      void burst.offsetWidth;
      burst.classList.add("is-go");
      spring.classList.add("is-flash");
      clearTimeout(flashTimer);
      flashTimer = setTimeout(function () { spring.classList.remove("is-flash"); }, 700);
    };

    if (reduce) {
      spring.classList.add("is-static");
      items.forEach(function (it) { it.classList.add("is-on"); });
    } else {
      var springTick = false;
      var springUpdate = function () {
        springTick = false;
        var r = spring.getBoundingClientRect();
        var run = r.height - window.innerHeight;
        var p = Math.min(1, Math.max(0, -r.top / run));
        var idx = Math.min(items.length - 1, Math.floor(p * items.length));
        var seg = Math.min(1, Math.max(0, p * items.length - idx));
        navs.forEach(function (b, i) {
          b.querySelector("b").style.setProperty("--p", i < idx ? 1 : i === idx ? seg.toFixed(3) : 0);
        });
        if (r.top < window.innerHeight && r.bottom > 0) show(idx);
      };
      window.addEventListener("scroll", function () {
        if (springTick) return;
        springTick = true;
        requestAnimationFrame(springUpdate);
      }, { passive: true });
      window.addEventListener("resize", springUpdate);
      springUpdate();
      navs.forEach(function (b, i) {
        b.addEventListener("click", function () {
          var run = spring.offsetHeight - window.innerHeight;
          var top = spring.getBoundingClientRect().top + window.scrollY + run * ((i + 0.08) / items.length);
          window.scrollTo({ top: top, behavior: "smooth" });
        });
      });
    }
  }

  // Filtro de packs por marca
  var filter = document.querySelector(".af-filter");
  if (filter) {
    var packs = document.querySelectorAll(".af-pack");
    filter.addEventListener("click", function (ev) {
      var btn = ev.target.closest("button[data-filter]");
      if (!btn || btn.classList.contains("is-on")) return;
      filter.querySelectorAll("button").forEach(function (b) {
        var on = b === btn;
        b.classList.toggle("is-on", on);
        b.setAttribute("aria-selected", on ? "true" : "false");
      });
      var brand = btn.getAttribute("data-filter");
      var k = 0;
      packs.forEach(function (card) {
        var show = brand === "all" || card.getAttribute("data-brand") === brand;
        card.classList.toggle("is-hidden", !show);
        card.classList.remove("af-pop");
        if (show) {
          card.classList.add("is-in");
          card.style.setProperty("--k", k++);
          void card.offsetWidth;
          card.classList.add("af-pop");
        }
      });
    });
  }
})();
