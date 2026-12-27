// UAPdate site search. Reads search/index.json (written by build.py) and searches it in the browser.
(function () {
  var q = document.getElementById("sx-q"), out = document.getElementById("sx-r"), note = document.getElementById("sx-n");
  if (!q || !out) return;
  var form = q.form, chips = document.querySelectorAll(".sxk button");
  var ROOT = "../", IDX = null, kind = "", t = 0, startNote = note.textContent;
  var LABEL = { news: "News", episode: "Podcast episode", explainer: "Explainer", story: "Running story", topic: "Topic", guest: "Guest", person: "Person", show: "Show" };
  var BOOST = { explainer: 3, story: 2, topic: 2, guest: 2, person: 2, show: 2, news: 1, episode: 1 };
  var MORE = { topic: 1, guest: 1, person: 1, show: 1 };

  // lower case, no accents, plain quotes and dashes, so "Grusch's" finds "grusch's"
  function norm(s) {
    return (s || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
      .replace(/[\u2018\u2019]/g, "'").replace(/[\u201c\u201d]/g, '"').replace(/[\u2013\u2014]/g, "-");
  }
  function esc(s) { return s.replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function count(hay, w) { var n = 0, i = hay.indexOf(w); while (i > -1) { n++; i = hay.indexOf(w, i + w.length); } return n; }
  function terms(s) {
    return norm(s).replace(/[^\w'\- ]+/g, " ").split(/\s+/).filter(function (w) { return w.length > 1 || /\d/.test(w); });
  }
  // wrap matched words in <mark>; works on the original text so accents and capitals survive
  function mark(s, ws) {
    if (!ws.length) return esc(s);
    var n = norm(s), hits = [];
    ws.forEach(function (w) { var i = n.indexOf(w); while (i > -1) { hits.push([i, i + w.length]); i = n.indexOf(w, i + w.length); } });
    if (!hits.length) return esc(s);
    hits.sort(function (a, b) { return a[0] - b[0]; });
    var html = "", at = 0;
    hits.forEach(function (h) { if (h[0] < at) return; html += esc(s.slice(at, h[0])) + "<mark>" + esc(s.slice(h[0], h[1])) + "</mark>"; at = h[1]; });
    return html + esc(s.slice(at));
  }
  // when the summary doesn't show the match, show the sentence that has it
  function excerpt(r, ws) {
    var ns = norm(r.s);
    if (ws.some(function (w) { return ns.indexOf(w) > -1; }) || !r.x) return r.s;
    var nx = norm(r.x), best = -1;
    ws.forEach(function (w) { var i = nx.indexOf(w); if (i > -1 && (best < 0 || i < best)) best = i; });
    if (best < 0) return r.s;
    var a = r.x.lastIndexOf(". ", best), b = r.x.indexOf(". ", best);
    a = a < 0 ? 0 : a + 2;
    if (best - a > 140) a = r.x.indexOf(" ", best - 120) + 1;
    b = b < 0 || b - a > 240 ? r.x.lastIndexOf(" ", a + 220) : b + 1;
    if (b <= best) b = Math.min(r.x.length, a + 220);
    return (a > 0 ? "… " : "") + r.x.slice(a, b).trim() + (b < r.x.length ? " …" : "");
  }
  function fd(d) {
    if (!d) return "";
    var x = new Date(d + "T12:00:00");
    return x.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
  }

  function run(push) {
    var raw = q.value.trim(), ws = terms(raw);
    if (push !== false) {
      var u = new URL(location.href);
      if (raw) u.searchParams.set("q", raw); else u.searchParams.delete("q");
      history.replaceState(null, "", u);
    }
    if (!ws.length) { out.innerHTML = ""; note.textContent = startNote; return; }
    if (!IDX) { note.textContent = "Loading…"; return; }
    var phrase = norm(raw), res = [];
    IDX.forEach(function (r) {
      if (kind && (kind === "more" ? !MORE[r.k] : r.k !== kind)) return;
      var h = r._h, s = r._s, x = r._x, sc = 0;
      for (var i = 0; i < ws.length; i++) {
        var w = ws[i], ch = count(h, w), cs = count(s, w), cx = count(x, w);
        if (!ch && !cs && !cx) return;  // every word has to be somewhere
        sc += ch * 10 + cs * 4 + Math.min(cx, 6);
      }
      if (ws.length > 1 && (h + " " + s).indexOf(phrase) > -1) sc += 15;
      if (h === phrase) sc += 40;
      res.push([sc * (r.k in MORE ? 1.5 : 1) + BOOST[r.k], r]);
    });
    res.sort(function (a, b) { return b[0] - a[0] || ((b[1].d || "") > (a[1].d || "") ? 1 : -1); });
    note.textContent = res.length ? (res.length === 1 ? "1 result" : res.length + " results") + " for \u201c" + raw + "\u201d"
      : "Nothing found for \u201c" + raw + "\u201d" + (kind ? " here. Try All, or" : ". Try") + " fewer words, or a name like Grusch or Skinwalker.";
    out.innerHTML = res.slice(0, 60).map(function (x) {
      var r = x[1], meta = [LABEL[r.k], r.m, fd(r.d)].filter(Boolean).join(" · ");
      return '<li><div class="kick">' + esc(meta) + '</div><h2><a href="' + ROOT + esc(r.u) + '">' + mark(r.h, ws) + "</a></h2><p>" + mark(excerpt(r, ws), ws) + "</p></li>";
    }).join("");
  }

  q.addEventListener("input", function () { clearTimeout(t); t = setTimeout(run, 120); });
  form.addEventListener("submit", function (e) { e.preventDefault(); clearTimeout(t); run(); });
  Array.prototype.forEach.call(chips, function (b) {
    b.addEventListener("click", function () {
      kind = b.getAttribute("data-k");
      Array.prototype.forEach.call(chips, function (c) { c.setAttribute("aria-pressed", c === b ? "true" : "false"); });
      run(false);
    });
  });

  var start = new URLSearchParams(location.search).get("q");
  if (start) q.value = start;
  fetch(ROOT + "search/index.json").then(function (r) { return r.json(); }).then(function (d) {
    IDX = d.map(function (r) { r.s = r.s || ""; r._h = norm(r.h); r._s = norm(r.s + " " + (r.m || "")); r._x = norm(r.x); return r; });
    run(false);
  }).catch(function () { note.textContent = "Search could not load. Please refresh the page."; });
})();
