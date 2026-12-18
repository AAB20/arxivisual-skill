/* Studyvisual study reader. Vanilla JS, no server; progress lives in localStorage with JSON export/import. */
(function () {
  "use strict";
  var D = JSON.parse(document.getElementById("sv-data").textContent);
  var T = D.ui;
  var LANG = D.lang, RTL = LANG === "ar" || LANG === "ckb";
  var KEY = "studyvisual:" + D.course.course_id;
  var MODULES = (document.body.getAttribute("data-modules") || "all").split(",");
  var $ = function (sel, el) { return (el || document).querySelector(sel); };
  var $$ = function (sel, el) { return Array.prototype.slice.call((el || document).querySelectorAll(sel)); };
  function t(k, vars) {
    var s = T[k] != null ? T[k] : k;
    if (vars) Object.keys(vars).forEach(function (v) { s = s.split("{" + v + "}").join(vars[v]); });
    return s;
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c];
    });
  }
  function nowDays() { return Date.now() / 86400000; }
  function iso() { return new Date().toISOString(); }
  function h(tag, attrs, html) {
    var el = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === "class") el.className = attrs[k];
      else if (k.slice(0, 2) === "on") el.addEventListener(k.slice(2), attrs[k]);
      else if (attrs[k] != null) el.setAttribute(k, attrs[k]);
    });
    if (html != null) el.innerHTML = html;
    return el;
  }
  function shuffle(a, seed) {
    a = a.slice();
    var s = seed || 1;
    for (var i = a.length - 1; i > 0; i--) {
      s = (s * 9301 + 49297) % 233280;
      var j = Math.floor(s / 233280 * (i + 1));
      var x = a[i]; a[i] = a[j]; a[j] = x;
    }
    return a;
  }
  function hashStr(s) { var x = 7; for (var i = 0; i < s.length; i++) x = (x * 31 + s.charCodeAt(i)) % 100000; return x + 1; }

  /* ------------------------------------------------------------ progress store */
  function emptyProgress() {
    return {schema_version: "1.0", course_id: D.course.course_id, attempts: [], cards: {}, reviews: [], exams: [],
            settings: {}};
  }
  var P;
  var examTimer = null;
  try { P = JSON.parse(localStorage.getItem(KEY)) || emptyProgress(); } catch (e) { P = emptyProgress(); }
  if (P.course_id !== D.course.course_id) P = emptyProgress();
  ["attempts", "reviews", "exams"].forEach(function (k) { if (!Array.isArray(P[k])) P[k] = []; });
  if (!P.cards || typeof P.cards !== "object") P.cards = {};
  if (!P.settings) P.settings = {};
  var storageOk = true;
  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(P)); }
    catch (e) { if (storageOk) { storageOk = false; toast(t("storage_failed")); } }
  }
  function toast(msg) {
    var el = $("#sv-toast");
    el.textContent = msg; el.hidden = false;
    clearTimeout(toast._t); toast._t = setTimeout(function () { el.hidden = true; }, 3500);
  }

  /* ------------------------------------------------------------ text, math, citations */
  function inline(s) {
    // Protect math from markdown processing.
    var math = [];
    s = esc(s).replace(/\$\$([\s\S]+?)\$\$|\$([^$\n]+?)\$/g, function (m) { math.push(m); return "\u0000" + (math.length - 1) + "\u0000"; });
    s = s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/`([^`]+)`/g, "<code>$1</code>");
    return s.replace(/\u0000(\d+)\u0000/g, function (_, i) { return '<span class="math">' + math[+i] + "</span>"; });
  }
  function rich(s) {
    return String(s || "").trim().split(/\n\s*\n/).map(function (p) {
      var lines = p.split("\n");
      if (lines.every(function (l) { return /^\s*[-•*]\s+/.test(l); })) {
        return "<ul>" + lines.map(function (l) { return "<li>" + inline(l.replace(/^\s*[-•*]\s+/, "")) + "</li>"; }).join("") + "</ul>";
      }
      if (/^\s*\$\$[\s\S]+\$\$\s*$/.test(p)) return '<div class="eq">' + inline(p.trim()) + "</div>";
      return "<p>" + lines.map(inline).join("<br>") + "</p>";
    }).join("");
  }
  function renderMath(el) {
    if (window.renderMathInElement) {
      try {
        window.renderMathInElement(el, {delimiters: [{left: "$$", right: "$$", display: true}, {left: "$", right: "$", display: false}],
                                        throwOnError: false, ignoredClasses: ["no-math"]});
      } catch (e) { /* keep LaTeX source visible */ }
    }
  }
  function sourceLink(sid, page) {
    var s = D.sources[sid];
    if (!s || !s.link) return null;
    return s.link + (s.paged ? "#page=" + page : "");
  }
  /* "p. 3" / "slide 2" / "¶ 4" from the extractor, shown in the page language. */
  function locLabel(lbl, page) {
    var s = String(lbl || ""), m = /^(p\.|slide|¶|cell)\s*(\d+)$/.exec(s);
    if (m) return t({"p.": "loc_page", "slide": "loc_slide", "¶": "loc_block", "cell": "loc_cell"}[m[1]], {n: m[2]});
    if ((m = /^lines (\d+)-(\d+)$/.exec(s))) return t("loc_lines", {a: m[1], b: m[2]});
    if ((m = /^sheet:(.*):(\d+)-(\d+)$/.exec(s))) return t("loc_rows", {sheet: m[1], a: m[2], b: m[3]});
    if ((m = /^time:([\d:]+)-([\d:]+)$/.exec(s))) return t("loc_time", {a: m[1], b: m[2]});
    return t("loc_page", {n: page});
  }
  function cites(list) {
    if (!list || !list.length) return "";
    return '<span class="cites">' + list.map(function (c) {
      var s = D.sources[c.source_id] || {filename: c.source_id};
      var lbl = locLabel((D.labels[c.source_id] || {})[c.page], c.page);
      var link = sourceLink(c.source_id, c.page);
      var txt = "<bdi>" + esc(s.short || s.filename) + "</bdi>" + esc(t("list_sep")) + "<bdi>" + esc(lbl) + "</bdi>";
      var tip = esc("“" + c.quote + "”");
      var cls = "cite type-" + esc(s.type || "");
      return link ? '<a class="' + cls + '" href="' + esc(link) + '" target="_blank" rel="noopener" title="' + tip + '">' + txt + "</a>"
                  : '<span class="' + cls + '" title="' + tip + '">' + txt + "</span>";
    }).join("") + "</span>";
  }
  function prov(item) {
    var p = item && item.provenance;
    if (!p) return "";
    return '<span class="badge prov-' + p + '" title="' + esc(t("prov_help_" + p)) + '">' + esc(t("prov_" + p)) + "</span>";
  }
  function block(b) {
    return '<div class="block" id="b-' + esc(b.id) + '">' + (b.heading ? "<h4>" + esc(b.heading) + "</h4>" : "") +
           rich(b.text) + '<div class="meta-line">' + prov(b) + cites(b.citations) + "</div></div>";
  }
  function topicTitle(id) { return (D.topicIndex[id] || {}).title || id || ""; }

  /* ------------------------------------------------------------ navigation */
  var TABS = [
    ["overview", "tab_overview"], ["sources", "tab_sources"], ["summary", "tab_summary"], ["explain", "tab_explain"],
    ["mindmap", "tab_mindmap"], ["formulas", "tab_formulas"], ["practice", "tab_practice"],
    ["flashcards", "tab_flashcards"], ["planner", "tab_planner"], ["analytics", "tab_analytics"]
  ];
  var renderers = {};
  var rendered = {};
  function available(id) {
    if (MODULES[0] !== "all" && MODULES.indexOf(id) < 0) return false;
    var need = {summary: D.summaries, explain: D.explanations || (D.videos && D.videos.length), mindmap: D.mindmap,
                formulas: D.formulas, practice: D.questions, flashcards: D.cards, planner: D.topics && D.topics.length};
    return !(id in need) || !!need[id];
  }
  function buildNav() {
    var nav = $("#sv-nav");
    TABS.forEach(function (tb) {
      if (!available(tb[0])) return;
      nav.appendChild(h("a", {href: "#/" + tb[0], "data-tab": tb[0], role: "tab"}, esc(t(tb[1]))));
    });
  }
  function show(id, anchor) {
    if (!available(id)) id = MODULES[0] !== "all" ? MODULES[0] : "overview";
    $$("#sv-nav a").forEach(function (a) {
      var on = a.getAttribute("data-tab") === id;
      a.classList.toggle("active", on);
      a.setAttribute("aria-selected", on ? "true" : "false");
    });
    $$(".panel").forEach(function (p) { p.hidden = p.id !== "panel-" + id; });
    var panel = $("#panel-" + id);
    if (!rendered[id] || id === "analytics" || id === "planner" || id === "overview") {
      panel.innerHTML = "";
      renderers[id](panel);
      renderMath(panel);
      rendered[id] = true;
    }
    if (anchor) {
      var el = document.getElementById(anchor);
      if (el) {
        var d = el.closest("details"); if (d) d.open = true;
        el.scrollIntoView({block: "center"}); el.classList.add("flash");
        setTimeout(function () { el.classList.remove("flash"); }, 1600);
      }
    } else window.scrollTo(0, 0);
    $("#sv-main").focus({preventScroll: true});
  }
  function route() {
    var m = location.hash.match(/^#\/(\w+)(?:\/(.+))?/);
    show(m ? m[1] : (MODULES[0] !== "all" ? MODULES[0] : "overview"), m && m[2] ? decodeURIComponent(m[2]) : null);
  }

  /* ------------------------------------------------------------ overview */
  renderers.overview = function (el) {
    var c = D.course;
    var stats = [[D.sourcesList.length, t("stat_sources")], [D.topics.length, t("stat_topics")],
                 [(D.questions || []).length, t("stat_questions")], [(D.cards || []).length, t("stat_cards")],
                 [((D.formulas || {}).formulas || []).length, t("stat_formulas")], [(D.conflicts || []).length, t("stat_conflicts")]];
    var html = '<header class="hero"><h1>' + esc(c.title) + "</h1>" +
      '<p class="muted">' + esc(t("generated_on", {date: D.built_at.slice(0, 10)})) + "</p></header>" +
      '<div class="stats">' + stats.map(function (s) { return '<div class="stat"><b>' + s[0] + "</b><span>" + esc(s[1]) + "</span></div>"; }).join("") + "</div>";
    html += '<div class="notice">' + esc(t("disclaimer")) + "</div>";
    if (D.limitations.length) {
      html += "<h2>" + esc(t("limitations")) + '</h2><ul class="warnlist">' +
        D.limitations.map(function (l) { return "<li>" + esc(l) + "</li>"; }).join("") + "</ul>";
    }
    if (D.excluded_total) {
      html += '<p class="muted">' + esc(t("excluded_items", {n: D.excluded_total})) + "</p>";
    }
    html += "<h2>" + esc(t("topics")) + "</h2>" + topicTree();
    var due = (D.cards || []).filter(function (cd) { return FSRS.bucket(P.cards[cd.id], nowDays()) === "due"; }).length;
    html += '<div class="quick">';
    if (available("summary")) html += '<a class="btn" href="#/summary">' + esc(t("start_summary")) + "</a>";
    if (available("practice")) html += '<a class="btn" href="#/practice">' + esc(t("start_practice")) + "</a>";
    if (available("flashcards")) html += '<a class="btn" href="#/flashcards">' + esc(t("start_cards")) + (due ? " (" + due + ")" : "") + "</a>";
    html += "</div>";
    el.innerHTML = html;
  };
  function topicTree() {
    var kids = {};
    D.topics.forEach(function (tp) { (kids[tp.parent || ""] = kids[tp.parent || ""] || []).push(tp); });
    function walk(pid) {
      var list = kids[pid] || [];
      if (!list.length) return "";
      return '<ul class="tree">' + list.map(function (tp) {
        var src = (tp.sources || []).map(function (s) {
          var so = D.sources[s.source_id]; return so ? '<span class="tag type-' + so.type + '">' + esc(so.short) + "</span>" : "";
        }).join("");
        return "<li><b>" + esc(tp.title) + "</b>" + (tp.title_original && tp.title_original !== tp.title ? ' <span class="muted">(' + esc(tp.title_original) + ")</span>" : "") +
          " " + src + (tp.description ? '<div class="muted small">' + inline(tp.description) + "</div>" : "") + walk(tp.id) + "</li>";
      }).join("") + "</ul>";
    }
    return walk("");
  }

  /* ------------------------------------------------------------ sources */
  renderers.sources = function (el) {
    var html = "<h1>" + esc(t("tab_sources")) + "</h1><p class='muted'>" + esc(t("sources_intro")) + "</p>";
    html += '<div class="cards">' + D.sourcesList.map(function (s) {
      var w = (s.warnings || []).map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("");
      return '<article class="card source">' +
        '<div class="row"><span class="tag type-' + s.type + '">' + esc(t("type_" + s.type)) + "</span>" +
        '<span class="muted small">' + esc(t("priority")) + " " + s.priority + " · " + esc(s.lang) + " · " +
        esc(s.units + " " + t("units_" + s.format)) + "</span></div>" +
        "<h3>" + esc(s.filename) + "</h3><p class='small'>" + esc(t("role_" + s.type)) + "</p>" +
        "<p class='small'>" + esc(t("classified_by_" + s.type_source)) + (s.type_source === "heuristic" ? " (" + Math.round(s.confidence * 100) + "%)" : "") + "</p>" +
        '<p class="small">' + esc(t("extraction")) + ': <span class="st st-' + s.extraction + '">' + esc(t("ext_" + s.extraction)) + "</span></p>" +
        (w ? '<ul class="warnlist small">' + w + "</ul>" : "") +
        (s.link ? '<a class="btn small" target="_blank" rel="noopener" href="' + esc(s.link) + '">' + esc(t("open_source")) + "</a>" : "") +
        "</article>";
    }).join("") + "</div>";
    html += "<h2>" + esc(t("source_policy")) + "</h2><p class='small muted'>" + esc(t("policy_intro")) + "</p><ul class='small'>" +
      Object.keys(D.policy).sort(function (a, b) { return D.policy[a] - D.policy[b]; }).map(function (k) {
        return "<li><b>" + esc(t("type_" + k)) + "</b> (" + D.policy[k] + "): " + esc(t("role_" + k)) + "</li>";
      }).join("") + "</ul>";
    if (D.conflicts && D.conflicts.length) html += "<h2>" + esc(t("conflicts")) + "</h2>" + conflictsHtml();
    if (D.gaps && D.gaps.length) {
      html += "<h2>" + esc(t("gaps")) + "</h2><ul>" + D.gaps.map(function (g) {
        return '<li id="g-' + esc(g.id) + '"><span class="tag">' + esc(t("gap_" + g.kind)) + "</span> " + inline(g.description) + " " + cites(g.citations) + "</li>";
      }).join("") + "</ul>";
    }
    el.innerHTML = html;
  };
  function conflictsHtml() {
    return D.conflicts.map(function (c) {
      return '<article class="card conflict" id="c-' + esc(c.id) + '"><h3>' + esc(c.term) + ' <span class="tag">' + esc(t("ck_" + c.kind)) + "</span>" +
        (c.is_real_conflict === false ? ' <span class="tag ok">' + esc(t("not_real_conflict")) + "</span>" : "") + "</h3>" +
        '<div class="positions">' + c.positions.map(function (p) {
          var s = D.sources[p.source_id] || {};
          return '<div class="position"><span class="tag type-' + (s.type || "") + '">' + esc(t("type_" + (s.type || "SUPPLEMENTARY_MATERIAL"))) + "</span>" +
            "<p>" + inline(p.statement) + "</p>" + cites([p.citation]) + "</div>";
        }).join("") + "</div><p><b>" + esc(t("why_differ")) + ":</b> " + inline(c.explanation) + "</p>" +
        (c.recommendation ? "<p class='small'><b>" + esc(t("recommendation")) + ":</b> " + inline(c.recommendation) + "</p>" : "") + "</article>";
    }).join("");
  }

  /* ------------------------------------------------------------ summary */
  renderers.summary = function (el) {
    var S = D.summaries;
    var parts = [["quick", t("sum_quick")], ["exam_focused", t("sum_exam_focused")], ["comprehensive", t("sum_comprehensive")]];
    var html = "<h1>" + esc(t("tab_summary")) + "</h1>";
    html += '<div class="seg" role="tablist">' + parts.filter(function (p) { return (S[p[0]] || []).length; }).map(function (p, i) {
      return '<button role="tab" data-sum="' + p[0] + '" class="' + (i ? "" : "on") + '">' + esc(p[1]) + "</button>";
    }).join("") + "</div>";
    parts.forEach(function (p, i) {
      if (!(S[p[0]] || []).length) return;
      html += '<section class="sumpart" data-part="' + p[0] + '"' + (i ? " hidden" : "") + ">" + S[p[0]].map(block).join("") + "</section>";
    });
    if ((S.chapters || []).length) {
      html += "<h2>" + esc(t("chapters")) + "</h2>" + S.chapters.map(function (ch) {
        return '<details class="chapter" id="ch-' + esc(ch.id) + '"><summary>' + esc(ch.title) + "</summary>" + ch.blocks.map(block).join("") + "</details>";
      }).join("");
    }
    if ((S.definitions || []).length) {
      html += "<h2>" + esc(t("definitions")) + '</h2><dl class="defs">' + S.definitions.map(function (d) {
        return '<div id="d-' + esc(d.id) + '"><dt>' + esc(d.term) + (d.term_original && d.term_original !== d.term ? ' <span class="orig" dir="auto">' + esc(d.term_original) + "</span>" : "") +
          "</dt><dd>" + rich(d.text) + '<div class="meta-line">' + prov(d) + cites(d.citations) + "</div></dd></div>";
      }).join("") + "</dl>";
    }
    if ((D.terminology || []).length) {
      html += "<h2>" + esc(t("terminology")) + '</h2><table class="tbl"><thead><tr><th>' + esc(t("term")) + "</th><th>" + esc(t("original_term")) +
        "</th><th>" + esc(t("note")) + "</th></tr></thead><tbody>" + D.terminology.map(function (x) {
          return "<tr><td>" + esc(x.term) + '</td><td dir="auto">' + esc(x.original) + "</td><td>" + inline(x.note || "") + " " + cites(x.citations) + "</td></tr>";
        }).join("") + "</tbody></table>";
    }
    (S.comparisons || []).forEach(function (c) {
      html += '<h2 id="cmp-' + esc(c.id) + '">' + esc(c.title) + '</h2><div class="tblwrap"><table class="tbl"><thead><tr>' +
        c.columns.map(function (x) { return "<th>" + inline(x) + "</th>"; }).join("") + "</tr></thead><tbody>" +
        c.rows.map(function (r) { return "<tr><th>" + inline(r.label) + "</th>" + r.cells.map(function (x) { return "<td>" + inline(x) + "</td>"; }).join("") + "</tr>"; }).join("") +
        '</tbody></table></div><div class="meta-line">' + prov(c) + cites(c.citations) + "</div>";
    });
    if ((S.examples || []).length) html += "<h2>" + esc(t("examples")) + "</h2>" + S.examples.map(block).join("");
    if ((S.misconceptions || []).length) {
      html += "<h2>" + esc(t("misconceptions")) + "</h2>" + S.misconceptions.map(function (m) {
        return '<div class="block miscon" id="m-' + esc(m.id) + '"><p class="wrong">✗ ' + inline(m.wrong) + '</p><p class="right">✓ ' + inline(m.right) +
          '</p><div class="meta-line">' + prov(m) + cites(m.citations) + "</div></div>";
      }).join("");
    }
    if (D.conflicts && D.conflicts.length) html += "<h2>" + esc(t("conflicts")) + "</h2>" + conflictsHtml();
    el.innerHTML = html;
    $$(".seg button", el).forEach(function (b) {
      b.addEventListener("click", function () {
        $$(".seg button", el).forEach(function (x) { x.classList.toggle("on", x === b); });
        $$(".sumpart", el).forEach(function (s) { s.hidden = s.getAttribute("data-part") !== b.getAttribute("data-sum"); });
      });
    });
  };

  /* ------------------------------------------------------------ explanations */
  renderers.explain = function (el) {
    var html = "<h1>" + esc(t("tab_explain")) + "</h1>";
    var level = P.settings.level || "intermediate";
    html += '<div class="seg" id="lvl">' + ["beginner", "intermediate", "advanced"].map(function (l) {
      return '<button data-level="' + l + '" class="' + (l === level ? "on" : "") + '">' + esc(t("lvl_" + l)) + "</button>";
    }).join("") + "</div>";
    ((D.explanations || {}).concepts || []).forEach(function (c) {
      html += '<article class="card concept" id="x-' + esc(c.id) + '"><h2>' + esc(c.title) +
        (c.title_original && c.title_original !== c.title ? ' <span class="orig" dir="auto">' + esc(c.title_original) + "</span>" : "") + "</h2>" +
        (c.topic_id ? '<p class="muted small">' + esc(topicTitle(c.topic_id)) + "</p>" : "");
      ["beginner", "intermediate", "advanced"].forEach(function (l) {
        html += '<div class="lvl" data-level="' + l + '"' + (l === level ? "" : " hidden") + ">" + block(c.levels[l]) + "</div>";
      });
      if (c.steps && c.steps.length) html += "<h3>" + esc(t("steps")) + "</h3><ol>" + c.steps.map(function (s) { return "<li>" + inline(s) + "</li>"; }).join("") + "</ol>";
      [["real_world_example", "real_example"], ["technical_example", "tech_example"], ["analogy", "analogy"], ["derivation", "derivation"]].forEach(function (k) {
        if (c[k[0]]) html += '<details><summary>' + esc(t(k[1])) + "</summary>" + block(c[k[0]]) + "</details>";
      });
      html += "</article>";
    });
    if (D.videos && D.videos.length) {
      html += "<h2>" + esc(t("videos")) + "</h2>" + D.videos.map(function (v) {
        return '<figure class="viz"><video controls preload="metadata" src="' + esc(v.src) + '">' +
          (v.captions ? '<track kind="captions" srclang="' + esc(v.captions_lang || "") + '" label="' + esc(v.captions_lang || "") +
            '" src="' + URL.createObjectURL(new Blob([v.captions], {type: "text/vtt"})) + '">' : "") +
          '</video><figcaption>▶ ' + esc(v.title) +
          (v.topic_id ? " · " + esc(topicTitle(v.topic_id)) : "") + "</figcaption></figure>";
      }).join("");
    }
    el.innerHTML = html;
    $$("#lvl button", el).forEach(function (b) {
      b.addEventListener("click", function () {
        var l = b.getAttribute("data-level");
        P.settings.level = l; save();
        $$("#lvl button", el).forEach(function (x) { x.classList.toggle("on", x === b); });
        $$(".lvl", el).forEach(function (x) { x.hidden = x.getAttribute("data-level") !== l; });
      });
    });
  };

  /* ------------------------------------------------------------ mind map */
  renderers.mindmap = function (el) {
    var M = D.mindmap;
    var nodes = {}, kids = {};
    M.nodes.forEach(function (n) { nodes[n.id] = n; (kids[n.parent || ""] = kids[n.parent || ""] || []).push(n.id); });
    var rels = {};
    (M.relations || []).forEach(function (r) {
      (rels[r.from] = rels[r.from] || []).push({dir: "out", r: r});
      (rels[r.to] = rels[r.to] || []).push({dir: "in", r: r});
    });
    var html = "<h1>" + esc(t("tab_mindmap")) + '</h1><div class="toolbar">' +
      '<button class="btn small" id="mm-expand">' + esc(t("expand_all")) + "</button>" +
      '<button class="btn small" id="mm-collapse">' + esc(t("collapse_all")) + "</button>" +
      '<button class="btn small" id="mm-svg">' + esc(t("diagram_view")) + "</button>" +
      Object.keys(D.mindmapFiles || {}).map(function (k) { return '<a class="btn small" download href="' + esc(D.mindmapFiles[k]) + '">' + esc(k.toUpperCase()) + "</a>"; }).join("") +
      "</div>";
    function branch(id, depth) {
      var n = nodes[id], ch = kids[id] || [];
      var label = '<span class="mm-node kind-' + n.kind + '" tabindex="0" data-node="' + esc(id) + '">' + esc(n.label) +
        ((rels[id] || []).length ? ' <span class="relcount" title="' + esc(t("relations")) + '">⇄' + rels[id].length + "</span>" : "") + "</span>";
      if (!ch.length) return '<li class="leaf">' + label + "</li>";
      return '<li><details ' + (depth < 2 ? "open" : "") + "><summary>" + label + "</summary><ul>" +
        ch.map(function (c) { return branch(c, depth + 1); }).join("") + "</ul></details></li>";
    }
    html += '<div class="mm-wrap"><ul class="mm-tree" role="tree">' + branch(M.root, 0) + '</ul><aside class="mm-detail" id="mm-detail"><p class="muted">' +
      esc(t("mm_click")) + "</p></aside></div>";
    html += '<div id="mm-svgbox" class="svgbox" hidden>' + (D.mindmapSvg || "") + "</div>";
    if ((M.relations || []).length) {
      html += "<h2>" + esc(t("relations")) + '</h2><ul class="rels">' + M.relations.map(function (r) {
        return "<li><b>" + esc((nodes[r.from] || {}).label) + "</b> <span class='tag'>" + esc(r.label || t("rel_" + r.type)) + "</span> <b>" + esc((nodes[r.to] || {}).label) + "</b></li>";
      }).join("") + "</ul>";
    }
    el.innerHTML = html;
    function detail(id) {
      var n = nodes[id];
      var rl = (rels[id] || []).map(function (x) {
        var other = nodes[x.dir === "out" ? x.r.to : x.r.from] || {};
        return "<li>" + (x.dir === "out" ? "→ " : "← ") + esc(x.r.label || t("rel_" + x.r.type)) + ": <a href='#' data-goto='" + esc(other.id) + "'>" + esc(other.label) + "</a></li>";
      }).join("");
      $("#mm-detail").innerHTML = "<h3>" + esc(n.label) + "</h3>" + (n.label_original && n.label_original !== n.label ? '<p class="orig" dir="auto">' + esc(n.label_original) + "</p>" : "") +
        '<p class="tag">' + esc(t("kind_" + n.kind)) + "</p>" + (n.latex ? '<div class="eq"><span class="math">$$' + esc(n.latex) + "$$</span></div>" : "") +
        (n.detail ? rich(n.detail) : "") + (rl ? "<h4>" + esc(t("relations")) + "</h4><ul>" + rl + "</ul>" : "") + '<div class="meta-line">' + cites(n.citations) + "</div>";
      renderMath($("#mm-detail"));
      $$("#mm-detail [data-goto]").forEach(function (a) {
        a.addEventListener("click", function (e) {
          e.preventDefault();
          var target = $('.mm-node[data-node="' + a.getAttribute("data-goto") + '"]', el);
          if (target) {
            var d = target.parentElement; while (d && d !== el) { if (d.tagName === "DETAILS") d.open = true; d = d.parentElement; }
            target.focus(); target.click();
          }
        });
      });
    }
    $$(".mm-node", el).forEach(function (n) {
      n.addEventListener("click", function (e) {
        e.preventDefault();
        $$(".mm-node.sel", el).forEach(function (x) { x.classList.remove("sel"); });
        n.classList.add("sel");
        detail(n.getAttribute("data-node"));
      });
      n.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); n.click(); } });
    });
    $("#mm-expand", el).addEventListener("click", function () { $$("details", $(".mm-tree", el)).forEach(function (d) { d.open = true; }); });
    $("#mm-collapse", el).addEventListener("click", function () { $$("details", $(".mm-tree", el)).forEach(function (d, i) { d.open = i === 0; }); });
    $("#mm-svg", el).addEventListener("click", function () {
      var box = $("#mm-svgbox", el); box.hidden = !box.hidden;
      $(".mm-wrap", el).hidden = !box.hidden;
      this.textContent = box.hidden ? t("diagram_view") : t("outline_view");
    });
  };

  /* ------------------------------------------------------------ formulas */
  renderers.formulas = function (el) {
    var F = D.formulas;
    var html = "<h1>" + esc(t("tab_formulas")) + "</h1>";
    html += '<div class="cards">' + (F.formulas || []).map(function (f) {
      var body;
      if (f.status === "damaged") {
        body = '<div class="warn">⚠ ' + esc(t("formula_damaged")) + "</div><pre class='no-math'>" + esc(f.source_text || "") + "</pre>";
      } else {
        body = '<div class="eq"><span class="math">$$' + esc(f.latex) + "$$</span></div>" +
          (f.status === "reconstructed" ? '<div class="warn">⚠ ' + esc(t("formula_reconstructed")) + ": " + inline(f.notes || "") + "</div>" : "");
      }
      var vars = (f.variables || []).length ? '<table class="tbl small"><tbody>' + f.variables.map(function (v) {
        return '<tr><td class="ltr"><span class="math">$' + esc(v.symbol) + "$</span></td><td>" + inline(v.meaning) + "</td><td>" + esc(v.unit || "") + "</td></tr>";
      }).join("") + "</tbody></table>" : "";
      return '<article class="card formula" id="f-' + esc(f.id) + '"><h3>' + esc(f.name) + "</h3>" + body + vars +
        (f.application ? "<p><b>" + esc(t("application")) + ":</b> " + inline(f.application) + "</p>" : "") +
        (f.example ? "<p><b>" + esc(t("example")) + ":</b> " + inline(f.example) + "</p>" : "") +
        '<div class="meta-line">' + cites(f.citations) + "</div></article>";
    }).join("") + "</div>";
    if ((F.code || []).length) {
      html += "<h2>" + esc(t("code_ref")) + "</h2>" + F.code.map(function (c) {
        return '<article class="card code" id="code-' + esc(c.id) + '"><div class="row"><h3>' + esc(c.title) + '</h3><button class="btn small copy">' + esc(t("copy")) + "</button></div>" +
          '<pre class="no-math" dir="ltr"><code>' + esc(c.code) + "</code></pre>" + (c.explanation ? rich(c.explanation) : "") +
          '<div class="meta-line">' + prov(c) + cites(c.citations) + "</div></article>";
      }).join("");
    }
    if ((F.symbols || []).length) {
      html += "<h2>" + esc(t("symbols")) + '</h2><table class="tbl"><tbody>' + F.symbols.map(function (s) {
        return '<tr><td class="ltr"><span class="math">$' + esc(s.symbol) + "$</span></td><td>" + inline(s.meaning) + "</td><td>" + esc(s.unit || "") + "</td><td>" + cites(s.citations) + "</td></tr>";
      }).join("") + "</tbody></table>";
    }
    el.innerHTML = html;
    $$(".copy", el).forEach(function (b) {
      b.addEventListener("click", function () {
        var code = $("code", b.closest(".code")).textContent;
        (navigator.clipboard ? navigator.clipboard.writeText(code) : Promise.reject()).then(
          function () { toast(t("copied")); }, function () { toast(t("copy_failed")); });
      });
    });
  };

  /* ------------------------------------------------------------ practice tests */
  // Same letter, different code points (Arabic / Persian / Kurdish keyboards): ي ی ى, ك ک, ه ە ھ ة; ZWNJ dropped.
  function normAns(s) { return String(s).toLocaleLowerCase(LANG === "tr" ? "tr" : undefined).replace(/[ً-ٟ]/g, "")
    .replace(/[یى]/g, "ي").replace(/ک/g, "ك").replace(/[ەھة]/g, "ه").replace(/[أإآ]/g, "ا").replace(/\u200c/g, "").replace(/\s+/g, " ").replace(/[.,;:!?؟]+$/, "").trim(); }
  function qAuto(q) {
    if (q.type === "mcq" || q.type === "true_false" || q.type === "fill_blank" || q.type === "matching") return true;
    if (q.type === "code_analysis") return !!(q.options && q.options.length);
    if (q.type === "calculation") return typeof q.answer === "number" || (q.answer && typeof q.answer.value === "number");
    return false;
  }
  function qHtml(q, i, mode) {
    var id = "q-" + q.id, body = "";
    var name = "ans-" + q.id;
    if (q.type === "mcq" || (q.type === "code_analysis" && q.options && q.options.length)) {
      body = q.options.map(function (o) {
        return '<label class="opt"><input type="radio" name="' + name + '" value="' + esc(o.id) + '"> <span>' + inline(o.text) + "</span></label>";
      }).join("");
    } else if (q.type === "true_false") {
      body = '<label class="opt"><input type="radio" name="' + name + '" value="true"> ' + esc(t("true")) + "</label>" +
             '<label class="opt"><input type="radio" name="' + name + '" value="false"> ' + esc(t("false")) + "</label>";
    } else if (q.type === "matching") {
      var rights = shuffle(q.pairs.map(function (p) { return p.right; }), hashStr(q.id));
      body = '<table class="tbl match">' + q.pairs.map(function (p, k) {
        return "<tr><td>" + inline(p.left) + '</td><td><select data-k="' + k + '"><option value="">—</option>' +
          rights.map(function (r) { return '<option value="' + esc(r) + '">' + esc(r) + "</option>"; }).join("") + "</select></td></tr>";
      }).join("") + "</table>";
    } else if (q.type === "fill_blank") {
      body = '<div class="blanks">' + q.answer.map(function (_, k) {
        return '<label>' + esc(t("blank")) + " " + (k + 1) + ': <input type="text" data-k="' + k + '" autocomplete="off"></label>';
      }).join("") + "</div>";
    } else if (q.type === "calculation" && qAuto(q)) {
      body = '<label>' + esc(t("your_answer")) + ': <input type="number" step="any" class="num"></label>' + (q.answer.unit ? " " + esc(q.answer.unit) : "");
    } else {
      body = '<textarea rows="' + (q.type === "essay" || q.type === "long_answer" ? 7 : 3) + '" placeholder="' + esc(t("write_answer")) + '"></textarea>';
    }
    var stem = q.type === "fill_blank" ? inline(q.stem).replace(/_{3,}/g, function () { return '<span class="blank">____</span>'; }) : inline(q.stem);
    return '<article class="card question" id="' + id + '" data-qid="' + esc(q.id) + '">' +
      '<div class="row small"><span class="tag">' + (i + 1) + "</span><span class='tag'>" + esc(t("qt_" + q.type)) + "</span><span class='tag diff-" + q.difficulty + "'>" +
      esc(t("diff_" + q.difficulty)) + '</span><span class="tag origin-' + q.origin + '" title="' + esc(t("origin_help_" + q.origin)) + '">' + esc(t("origin_" + q.origin)) +
      "</span><span class='muted'>" + esc(topicTitle(q.topic_id)) + "</span></div>" +
      '<div class="stem">' + stem + "</div>" + (q.code ? '<pre class="no-math" dir="ltr"><code>' + esc(q.code) + "</code></pre>" : "") +
      '<div class="answer-area">' + body + "</div>" +
      (mode === "practice" ? '<button class="btn check">' + esc(t("check")) + "</button>" : "") +
      '<div class="feedback" hidden></div></article>';
  }
  function grade(q, card) {
    // Returns {score: 0..1 | null (needs self-grading), given}.
    var name = "ans-" + q.id;
    if (q.type === "mcq" || (q.type === "code_analysis" && q.options && q.options.length)) {
      var r = $('input[name="' + name + '"]:checked', card);
      return {score: r ? (r.value === q.answer ? 1 : 0) : 0, given: r ? r.value : null};
    }
    if (q.type === "true_false") {
      var r2 = $('input[name="' + name + '"]:checked', card);
      return {score: r2 ? ((r2.value === "true") === q.answer ? 1 : 0) : 0, given: r2 ? r2.value : null};
    }
    if (q.type === "matching") {
      var sels = $$("select", card), ok = 0;
      sels.forEach(function (s) { if (s.value === q.pairs[+s.getAttribute("data-k")].right) ok++; });
      return {score: ok / q.pairs.length, given: sels.map(function (s) { return s.value; })};
    }
    if (q.type === "fill_blank") {
      var ins = $$("input[data-k]", card), good = 0;
      ins.forEach(function (inp) {
        var acc = q.answer[+inp.getAttribute("data-k")];
        acc = Array.isArray(acc) ? acc : [acc];
        if (acc.some(function (a) { return normAns(a) === normAns(inp.value); })) good++;
      });
      return {score: good / q.answer.length, given: ins.map(function (i) { return i.value; })};
    }
    if (q.type === "calculation" && qAuto(q)) {
      var v = parseFloat($("input.num", card).value);
      var target = typeof q.answer === "number" ? q.answer : q.answer.value;
      var tol = q.answer && q.answer.tolerance != null ? q.answer.tolerance : Math.max(Math.abs(target) * 0.01, 1e-9);
      return {score: !isNaN(v) && Math.abs(v - target) <= tol ? 1 : 0, given: v};
    }
    return {score: null, given: ($("textarea", card) || {}).value || ""};
  }
  function modelAnswer(q) {
    var a = q.answer;
    if (q.type === "mcq" || (q.type === "code_analysis" && q.options && q.options.length)) {
      var o = q.options.filter(function (x) { return x.id === a; })[0];
      return o ? inline(o.text) : esc(a);
    }
    if (q.type === "true_false") return esc(t(a ? "true" : "false"));
    if (q.type === "fill_blank") return a.map(function (x) { return esc(Array.isArray(x) ? x.join(" / ") : x); }).join("; ");
    if (q.type === "matching") return q.pairs.map(function (p) { return inline(p.left) + " → " + inline(p.right); }).join("<br>");
    if (q.type === "calculation" && a && typeof a === "object") return esc(a.value + " " + (a.unit || "")) + (a.tolerance ? " (± " + esc(a.tolerance) + ")" : "");
    return rich(String(a));
  }
  function feedbackHtml(q, res) {
    var verdict = res.score == null ? "" : res.score >= 0.999 ? '<p class="ok">✓ ' + esc(t("correct")) + "</p>"
      : res.score > 0 ? '<p class="partial">◐ ' + esc(t("partly_correct")) + " (" + Math.round(res.score * 100) + "%)</p>" : '<p class="bad">✗ ' + esc(t("incorrect")) + "</p>";
    var html = verdict + "<div><b>" + esc(t("answer")) + ":</b> " + modelAnswer(q) + "</div>" +
      (q.rubric ? "<div><b>" + esc(t("rubric")) + ":</b><ul>" + q.rubric.map(function (r) { return "<li>" + inline(r.criterion) + " (" + r.points + ")</li>"; }).join("") + "</ul></div>" : "") +
      (q.keywords ? '<div class="small"><b>' + esc(t("keywords")) + ":</b> " + q.keywords.map(esc).join(", ") + "</div>" : "") +
      "<div><b>" + esc(t("explanation")) + ":</b> " + rich(q.explanation) + "</div>" +
      '<div class="small muted">' + esc(t("objective")) + ": " + esc(q.learning_objective) + "</div>" + '<div class="meta-line">' + cites(q.citations) + "</div>";
    if (res.score == null) {
      html += '<div class="selfgrade"><span>' + esc(t("self_grade")) + "</span>" +
        '<button class="btn small" data-s="1">' + esc(t("correct")) + '</button><button class="btn small" data-s="0.5">' + esc(t("partly_correct")) +
        '</button><button class="btn small" data-s="0">' + esc(t("incorrect")) + "</button></div>";
    }
    return html;
  }
  function record(q, score, selfGraded, mode) {
    P.attempts.push({qid: q.id, topic_id: q.topic_id, correct: score == null ? null : score >= 0.999, score: score,
                     at: iso(), mode: mode, self_graded: !!selfGraded});
    save();
  }
  renderers.practice = function (el) {
    var Q = D.questions;
    var topics = {}, types = {};
    Q.forEach(function (q) { topics[q.topic_id] = 1; types[q.type] = 1; });
    var html = "<h1>" + esc(t("tab_practice")) + '</h1><p class="notice small">' + esc(t("exam_note")) + "</p>";
    html += '<form class="card setup" id="pt-setup"><div class="grid2">' +
      "<label>" + esc(t("topic")) + '<select name="topic"><option value="">' + esc(t("all")) + "</option>" +
      Object.keys(topics).map(function (k) { return '<option value="' + esc(k) + '">' + esc(topicTitle(k)) + "</option>"; }).join("") + "</select></label>" +
      "<label>" + esc(t("type")) + '<select name="type"><option value="">' + esc(t("all")) + "</option>" +
      Object.keys(types).map(function (k) { return '<option value="' + k + '">' + esc(t("qt_" + k)) + "</option>"; }).join("") + "</select></label>" +
      "<label>" + esc(t("difficulty")) + '<select name="diff"><option value="">' + esc(t("all")) + "</option>" +
      ["easy", "medium", "hard", "advanced"].map(function (k) { return '<option value="' + k + '">' + esc(t("diff_" + k)) + "</option>"; }).join("") + "</select></label>" +
      "<label>" + esc(t("origin")) + '<select name="origin"><option value="">' + esc(t("all")) + "</option>" +
      ["source_based", "ai_application", "exam_pattern"].map(function (k) { return '<option value="' + k + '">' + esc(t("origin_" + k)) + "</option>"; }).join("") + "</select></label>" +
      "<label>" + esc(t("count")) + '<input type="number" name="count" min="1" max="' + Q.length + '" value="' + Math.min(10, Q.length) + '"></label>' +
      "<label>" + esc(t("mode")) + '<select name="mode"><option value="practice">' + esc(t("mode_practice")) + '</option><option value="exam">' + esc(t("mode_exam")) + "</option></select></label>" +
      "<label>" + esc(t("minutes")) + '<input type="number" name="minutes" min="1" max="600" value="30"></label>' +
      '<label class="chk"><input type="checkbox" name="weak"> ' + esc(t("focus_weak")) + "</label>" +
      '</div><div class="row"><button class="btn primary" type="submit">' + esc(t("start")) + "</button>" +
      (D.exams || []).map(function (e) { return '<button class="btn" type="button" data-exam="' + esc(e.id) + '">' + esc(e.title) + "</button>"; }).join("") +
      '</div></form><div id="pt-run"></div>';
    el.innerHTML = html;
    var form = $("#pt-setup", el);
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var f = new FormData(form);
      var pool = Q.filter(function (q) {
        return (!f.get("topic") || q.topic_id === f.get("topic")) && (!f.get("type") || q.type === f.get("type")) &&
               (!f.get("diff") || q.difficulty === f.get("diff")) && (!f.get("origin") || q.origin === f.get("origin"));
      });
      if (f.get("weak")) {
        var acc = topicAccuracy();
        pool.sort(function (a, b) { return (acc[a.topic_id] == null ? 0.5 : acc[a.topic_id]) - (acc[b.topic_id] == null ? 0.5 : acc[b.topic_id]); });
      } else pool = shuffle(pool, Date.now() % 100000);
      var n = Math.max(1, Math.min(+f.get("count") || 10, pool.length));
      if (!pool.length) { $("#pt-run", el).innerHTML = '<p class="warn">' + esc(t("no_questions")) + "</p>"; return; }
      runTest(pool.slice(0, n), f.get("mode"), +f.get("minutes") || 30, null);
    });
    $$("[data-exam]", el).forEach(function (b) {
      b.addEventListener("click", function () {
        var ex = D.exams.filter(function (x) { return x.id === b.getAttribute("data-exam"); })[0];
        var byId = {}; Q.forEach(function (q) { byId[q.id] = q; });
        runTest(ex.question_ids.map(function (i) { return byId[i]; }).filter(Boolean), "exam", ex.duration_minutes || 60, ex);
      });
    });
    function runTest(qs, mode, minutes, exam) {
      var run = $("#pt-run", el);
      var started = Date.now();
      var head = '<div class="runhead row"><b>' + esc(exam ? exam.title : t(mode === "exam" ? "mode_exam" : "mode_practice")) + "</b>" +
        '<span class="progress-text" id="pt-progress"></span>' + (mode === "exam" ? '<span class="timer" id="pt-timer"></span>' : "") + "</div>" +
        (exam && exam.instructions ? '<p class="small">' + inline(exam.instructions) + "</p>" : "");
      run.innerHTML = head + qs.map(function (q, i) { return qHtml(q, i, mode); }).join("") +
        (mode === "exam" ? '<button class="btn primary" id="pt-submit">' + esc(t("submit_exam")) + "</button>" : "") + '<div id="pt-result"></div>';
      renderMath(run);
      run.scrollIntoView({block: "start"});
      var done = {};
      function updateProgress() { $("#pt-progress", run).textContent = t("answered_of", {n: Object.keys(done).length, total: qs.length}); }
      updateProgress();
      function attachSelf(q, card, fb, m) {
        $$(".selfgrade button", fb).forEach(function (b) {
          b.addEventListener("click", function () {
            var s = parseFloat(b.getAttribute("data-s"));
            record(q, s, true, m); done[q.id] = s;
            $(".selfgrade", fb).innerHTML = "<span>" + esc(t("self_graded_as")) + ": " + esc(b.textContent) + "</span>";
            updateProgress(); if (m === "exam") showResult();
          });
        });
      }
      if (mode === "practice") {
        $$(".question", run).forEach(function (card, i) {
          var q = qs[i];
          $(".check", card).addEventListener("click", function () {
            var res = grade(q, card);
            var fb = $(".feedback", card);
            fb.innerHTML = feedbackHtml(q, res); fb.hidden = false;
            renderMath(fb);
            $(".check", card).disabled = true;
            $$("input,select,textarea", card).forEach(function (x) { x.disabled = true; });
            if (res.score != null) { record(q, res.score, false, "practice"); done[q.id] = res.score; updateProgress(); }
            else attachSelf(q, card, fb, "practice");
          });
        });
        return;
      }
      var timerEl = $("#pt-timer", run), deadline = started + minutes * 60000, submitted = false;
      if (examTimer) clearInterval(examTimer);   // a new test replaces any running one
      var iv = examTimer = setInterval(function () {
        var left = Math.max(0, deadline - Date.now());
        timerEl.textContent = "⏱ " + Math.floor(left / 60000) + ":" + ("0" + Math.floor(left / 1000) % 60).slice(-2);
        if (!left) submit();
      }, 500);
      $("#pt-submit", run).addEventListener("click", submit);
      var results = [];
      function submit() {
        if (submitted) return;
        submitted = true; clearInterval(iv);
        $("#pt-submit", run).disabled = true;
        $$(".question", run).forEach(function (card, i) {
          var q = qs[i], res = grade(q, card), fb = $(".feedback", card);
          $$("input,select,textarea", card).forEach(function (x) { x.disabled = true; });
          fb.innerHTML = feedbackHtml(q, res); fb.hidden = false; renderMath(fb);
          results.push({q: q, score: res.score});
          if (res.score != null) { record(q, res.score, false, "exam"); done[q.id] = res.score; }
          else attachSelf(q, card, fb, "exam");
        });
        updateProgress(); showResult(true);
      }
      function showResult(first) {
        var graded = results.filter(function (r) { return r.score != null || done[r.q.id] != null; });
        var total = 0;
        graded.forEach(function (r) { total += r.score != null ? r.score : done[r.q.id]; });
        var pending = results.length - graded.length;
        var byTopic = {};
        graded.forEach(function (r) {
          var s = r.score != null ? r.score : done[r.q.id];
          var b = byTopic[r.q.topic_id] = byTopic[r.q.topic_id] || {n: 0, s: 0};
          b.n++; b.s += s;
        });
        var pct = graded.length ? Math.round(total / graded.length * 100) : 0;
        $("#pt-result", run).innerHTML = '<div class="card result"><h2>' + esc(t("result")) + ": " + pct + "%</h2><p>" +
          esc(t("result_detail", {graded: graded.length, total: results.length, minutes: Math.round((Date.now() - started) / 60000)})) + "</p>" +
          (pending ? '<p class="warn small">' + esc(t("pending_self", {n: pending})) + "</p>" : "") +
          '<table class="tbl small"><tbody>' + Object.keys(byTopic).map(function (k) {
            return "<tr><td>" + esc(topicTitle(k)) + "</td><td>" + Math.round(byTopic[k].s / byTopic[k].n * 100) + "%</td></tr>";
          }).join("") + "</tbody></table><p class='small muted'>" + esc(t("analytics_disclaimer")) + "</p></div>";
        if (first || !pending) {
          var rec = {exam_id: exam ? exam.id : null, at: iso(), questions: results.length, graded: graded.length,
                     score: graded.length ? total / graded.length : null, minutes: Math.round((Date.now() - started) / 60000)};
          if (first) P.exams.push(rec); else P.exams[P.exams.length - 1] = rec;
          save();
        }
      }
    }
  };
  function topicAccuracy() {
    var agg = {};
    P.attempts.forEach(function (a) {
      if (a.score == null) return;
      var b = agg[a.topic_id] = agg[a.topic_id] || {n: 0, s: 0};
      b.n++; b.s += a.score;
    });
    var out = {};
    Object.keys(agg).forEach(function (k) { out[k] = agg[k].s / agg[k].n; });
    return out;
  }

  /* ------------------------------------------------------------ flashcards */
  renderers.flashcards = function (el) {
    var C = D.cards;
    var now = nowDays();
    function counts() {
      var c = {new: 0, learning: 0, due: 0, difficult: 0, mastered: 0, review: 0};
      C.forEach(function (cd) { c[FSRS.bucket(P.cards[cd.id], nowDays())]++; });
      return c;
    }
    var topics = {}; C.forEach(function (c) { if (c.topic_id) topics[c.topic_id] = 1; });
    el.innerHTML = "<h1>" + esc(t("tab_flashcards")) + '</h1><div class="stats" id="fc-stats"></div>' +
      '<div class="toolbar"><label>' + esc(t("topic")) + ' <select id="fc-topic"><option value="">' + esc(t("all")) + "</option>" +
      Object.keys(topics).map(function (k) { return '<option value="' + esc(k) + '">' + esc(topicTitle(k)) + "</option>"; }).join("") + "</select></label>" +
      '<label>' + esc(t("new_per_session")) + ' <input id="fc-new" type="number" min="0" max="200" value="' + (P.settings.newPerSession || 20) + '"></label>' +
      '<button class="btn primary" id="fc-start">' + esc(t("study_now")) + '</button><button class="btn" id="fc-browse">' + esc(t("browse")) + "</button></div>" +
      '<div id="fc-area"></div><p class="small muted">' + esc(t("fsrs_note")) + "</p>";
    function stats() {
      var c = counts();
      $("#fc-stats", el).innerHTML = ["new", "learning", "review", "due", "difficult", "mastered"].map(function (k) {
        return '<div class="stat b-' + k + '"><b>' + c[k] + "</b><span>" + esc(t("fc_" + k)) + "</span></div>";
      }).join("");
    }
    stats();
    function queue() {
      var tp = $("#fc-topic", el).value, n = nowDays();
      var pool = C.filter(function (c) { return !tp || c.topic_id === tp; });
      var due = pool.filter(function (c) { var b = FSRS.bucket(P.cards[c.id], n); var st = P.cards[c.id]; return st && st.state !== "new" && st.due <= n; })
        .sort(function (a, b) { return P.cards[a.id].due - P.cards[b.id].due; });
      var limit = Math.max(0, +$("#fc-new", el).value || 0);
      P.settings.newPerSession = limit; save();
      var fresh = pool.filter(function (c) { return !P.cards[c.id] || P.cards[c.id].state === "new"; }).slice(0, limit);
      return due.concat(fresh);
    }
    var keyHandler = null;
    function study() {
      var q = queue(), area = $("#fc-area", el);
      if (keyHandler) document.removeEventListener("keydown", keyHandler);
      if (!q.length) { area.innerHTML = '<div class="card"><p>' + esc(t("nothing_due")) + "</p></div>"; return; }
      var i = 0;
      function next() {
        if (keyHandler) { document.removeEventListener("keydown", keyHandler); keyHandler = null; }
        if (i >= q.length) {
          // Learning cards (due within minutes) come back in the same session.
          var again = q.filter(function (c) { var s = P.cards[c.id]; return s && (s.state === "learning" || s.state === "relearning"); });
          if (again.length) { q = again; i = 0; }
          else { area.innerHTML = '<div class="card"><p>' + esc(t("session_done")) + "</p></div>"; stats(); return; }
        }
        var c = q[i], st = P.cards[c.id] || FSRS.newCard(), pv = FSRS.preview(st, nowDays());
        area.innerHTML = '<div class="flash-wrap"><div class="muted small">' + (i + 1) + " / " + q.length + " · " + esc(t("fcf_" + c.format)) +
          (c.topic_id ? " · " + esc(topicTitle(c.topic_id)) : "") + '</div><button class="flashcard" id="fc-card" aria-live="polite"><div class="face front">' + rich(c.front) +
          '</div><div class="face back" hidden>' + rich(c.back) + '<div class="meta-line">' + prov(c) + cites(c.citations) + "</div></div></button>" +
          '<p class="small muted" id="fc-hint">' + esc(t("flip_hint")) + '</p><div class="rate" hidden>' + [1, 2, 3, 4].map(function (g) {
            return '<button class="btn r' + g + '" data-g="' + g + '">' + esc(t("rate_" + g)) + "<small>" + fmtIvl(pv[g]) + "</small></button>";
          }).join("") + "</div></div>";
        renderMath(area);
        var card = $("#fc-card", area);
        function flip() {
          var back = $(".back", card); back.hidden = !back.hidden; $(".front", card).classList.toggle("dim", !back.hidden);
          $(".rate", area).hidden = back.hidden; $("#fc-hint", area).hidden = !back.hidden;
        }
        card.addEventListener("click", flip);
        $$(".rate button", area).forEach(function (b) { b.addEventListener("click", function () { rate(+b.getAttribute("data-g")); }); });
        function rate(g) {
          P.cards[c.id] = FSRS.review(P.cards[c.id] || FSRS.newCard(), g, nowDays());
          P.reviews.push({cid: c.id, rating: g, at: iso()});
          save(); stats(); i++; next();
        }
        keyHandler = function (e) {
          if (/INPUT|SELECT|TEXTAREA/.test((e.target || {}).tagName)) return;
          if (e.key === " " && e.target !== card) { e.preventDefault(); flip(); }
          if (!$(".rate", area).hidden && /^[1-4]$/.test(e.key)) rate(+e.key);
        };
        document.addEventListener("keydown", keyHandler);
        card.focus();   // Space must flip the card, not re-press the button that started the session
      }
      next();
    }
    function fmtIvl(d) {
      if (d < 1 / 24) return Math.max(1, Math.round(d * 1440)) + " " + t("u_min");
      if (d < 1) return Math.round(d * 24) + " " + t("u_hour");
      if (d < 31) return Math.round(d) + " " + t("u_day");
      return Math.round(d / 30) + " " + t("u_month");
    }
    function browse() {
      var tp = $("#fc-topic", el).value, n = nowDays();
      $("#fc-area", el).innerHTML = '<div class="cards">' + C.filter(function (c) { return !tp || c.topic_id === tp; }).map(function (c) {
        var b = FSRS.bucket(P.cards[c.id], n);
        return '<details class="card"><summary><span class="tag b-' + b + '">' + esc(t("fc_" + b)) + "</span> " + inline(c.front) + "</summary>" + rich(c.back) +
          '<div class="meta-line">' + prov(c) + cites(c.citations) + "</div></details>";
      }).join("") + "</div>";
      renderMath($("#fc-area", el));
    }
    $("#fc-start", el).addEventListener("click", study);
    $("#fc-browse", el).addEventListener("click", browse);
    $("#fc-topic", el).addEventListener("change", stats);
    void now;
  };

  /* ------------------------------------------------------------ revision planner */
  function planDays(examDate, minutes) {
    var start = new Date(); start.setHours(0, 0, 0, 0);
    var end = new Date(examDate + "T00:00:00");
    var days = Math.round((end - start) / 86400000);
    if (!(days > 0)) return null;
    var acc = topicAccuracy();
    var leafs = D.topics.filter(function (tp) { return !D.topics.some(function (o) { return o.parent === tp.id; }); });
    var tps = leafs.map(function (tp) {
      var a = acc[tp.id];
      var weight = a == null ? 0.7 : 1 - a; // unpractised topics count as fairly weak
      return {id: tp.id, title: tp.title, weight: Math.max(0.15, weight), acc: a};
    }).sort(function (x, y) { return y.weight - x.weight; });
    var nDays = Math.min(days, 60), plan = [];
    var slots = Math.max(1, Math.floor(minutes / 25));
    var credit = {}; tps.forEach(function (x) { credit[x.id] = 0; });
    for (var d = 0; d < nDays; d++) {
      var date = new Date(start.getTime() + d * 86400000);
      var dayEnd = (date.getTime() + 86400000) / 86400000;
      var dueCards = (D.cards || []).filter(function (c) { var s = P.cards[c.id]; return s && s.due != null && s.due < dayEnd && (d === 0 || s.due >= dayEnd - 1); }).length;
      tps.forEach(function (x) { credit[x.id] += x.weight; });
      var chosen = tps.slice().sort(function (x, y) { return credit[y.id] - credit[x.id]; }).slice(0, Math.min(slots, tps.length));
      chosen.forEach(function (x) { credit[x.id] -= 1.5; });
      var last = d === nDays - 1 && nDays === days;
      plan.push({date: date, topics: last ? [] : chosen, dueCards: dueCards, final: last});
    }
    return {days: days, plan: plan, topics: tps};
  }
  renderers.planner = function (el) {
    var def = P.settings.examDate || new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 10);
    el.innerHTML = "<h1>" + esc(t("tab_planner")) + '</h1><form class="card setup row" id="pl-form"><label>' + esc(t("exam_date")) +
      ' <input type="date" name="date" value="' + esc(def) + '" required></label><label>' + esc(t("minutes_per_day")) +
      ' <input type="number" name="min" min="15" max="600" value="' + (P.settings.minutesPerDay || 60) + '"></label><button class="btn primary">' +
      esc(t("make_plan")) + '</button></form><div id="pl-out"></div><p class="small muted">' + esc(t("planner_note")) + "</p>";
    function draw() {
      var f = new FormData($("#pl-form", el));
      P.settings.examDate = f.get("date"); P.settings.minutesPerDay = +f.get("min") || 60; save();
      var r = planDays(P.settings.examDate, P.settings.minutesPerDay);
      var out = $("#pl-out", el);
      if (!r) { out.innerHTML = '<p class="warn">' + esc(t("date_in_past")) + "</p>"; return; }
      var fmt = new Intl.DateTimeFormat(LANG, {weekday: "short", day: "numeric", month: "short"});
      out.innerHTML = "<p>" + esc(t("days_left", {n: r.days})) + "</p>" + '<ol class="plan">' + r.plan.map(function (d) {
        return "<li><b>" + esc(fmt.format(d.date)) + "</b> " + (d.final ? esc(t("plan_final")) : d.topics.map(function (x) {
          return '<span class="tag ' + (x.acc == null ? "" : x.acc < 0.6 ? "bad" : x.acc < 0.8 ? "partial" : "ok") + '">' + esc(x.title) +
            (x.acc == null ? "" : " " + Math.round(x.acc * 100) + "%") + "</span>";
        }).join(" ")) + (d.dueCards ? ' <span class="muted small">· ' + esc(t("cards_due_n", {n: d.dueCards})) + "</span>" : "") + "</li>";
      }).join("") + "</ol>" + (r.days > 60 ? '<p class="small muted">' + esc(t("plan_truncated")) + "</p>" : "");
    }
    $("#pl-form", el).addEventListener("submit", function (e) { e.preventDefault(); draw(); });
    draw();
  };

  /* ------------------------------------------------------------ analytics */
  renderers.analytics = function (el) {
    var acc = {}, n = nowDays();
    P.attempts.forEach(function (a) {
      var b = acc[a.topic_id] = acc[a.topic_id] || {n: 0, g: 0, s: 0};
      b.n++; if (a.score != null) { b.g++; b.s += a.score; }
    });
    var graded = P.attempts.filter(function (a) { return a.score != null; });
    var tot = graded.reduce(function (s, a) { return s + a.score; }, 0);
    var buckets = {new: 0, learning: 0, due: 0, difficult: 0, mastered: 0, review: 0}, rets = [];
    (D.cards || []).forEach(function (c) {
      var s = P.cards[c.id]; buckets[FSRS.bucket(s, n)]++;
      if (s && s.last_review != null && s.stability) rets.push(FSRS.retrievability(n - s.last_review, s.stability));
    });
    var html = "<h1>" + esc(t("tab_analytics")) + '</h1><p class="notice small">' + esc(t("analytics_disclaimer")) + "</p>";
    html += '<div class="stats"><div class="stat"><b>' + new Set(P.attempts.map(function (a) { return a.qid; })).size + "</b><span>" + esc(t("answered")) + "</span></div>" +
      '<div class="stat"><b>' + (graded.length ? Math.round(tot / graded.length * 100) + "%" : "–") + "</b><span>" + esc(t("accuracy")) + "</span></div>" +
      '<div class="stat"><b>' + P.reviews.length + "</b><span>" + esc(t("reviews")) + "</span></div>" +
      '<div class="stat"><b>' + (rets.length ? Math.round(rets.reduce(function (a, b) { return a + b; }, 0) / rets.length * 100) + "%" : "–") + "</b><span>" + esc(t("retention_est")) + "</span></div></div>";
    var rows = D.topics.map(function (tp) {
      var b = acc[tp.id]; var a = b && b.g ? b.s / b.g : null;
      var status = !b ? "not_practised" : b.g < 3 ? "insufficient_data" : a < 0.6 ? "weak" : a < 0.8 ? "developing" : "strong";
      return {tp: tp, b: b, a: a, status: status};
    }).filter(function (r) { return !D.topics.some(function (o) { return o.parent === r.tp.id; }) || r.b; });
    rows.sort(function (x, y) { return (x.a == null ? 2 : x.a) - (y.a == null ? 2 : y.a); });
    html += "<h2>" + esc(t("by_topic")) + '</h2><div class="bars">' + rows.map(function (r) {
      var pct = r.a == null ? 0 : Math.round(r.a * 100);
      return '<div class="bar-row"><span class="bar-label">' + esc(r.tp.title) + '</span><span class="bar"><span class="fill st-' + r.status + '" style="width:' + pct + '%"></span></span>' +
        '<span class="bar-val">' + (r.a == null ? "–" : pct + "%") + " · " + (r.b ? r.b.n : 0) + " · " + esc(t("st_" + r.status)) + "</span></div>";
    }).join("") + "</div>";
    html += "<h2>" + esc(t("tab_flashcards")) + '</h2><div class="stats">' + ["new", "learning", "review", "due", "difficult", "mastered"].map(function (k) {
      return '<div class="stat b-' + k + '"><b>' + buckets[k] + "</b><span>" + esc(t("fc_" + k)) + "</span></div>";
    }).join("") + "</div>";
    if (P.exams.length) {
      html += "<h2>" + esc(t("exam_history")) + '</h2><table class="tbl small"><tbody>' + P.exams.slice(-15).reverse().map(function (e) {
        return "<tr><td>" + esc(e.at.slice(0, 16).replace("T", " ")) + "</td><td>" + esc(e.exam_id || t("custom_test")) + "</td><td>" +
          (e.score == null ? "–" : Math.round(e.score * 100) + "%") + "</td><td>" + e.graded + "/" + e.questions + "</td><td>" + e.minutes + " min</td></tr>";
      }).join("") + "</tbody></table>";
    }
    var weak = rows.filter(function (r) { return r.status === "weak" || r.status === "developing"; });
    html += "<h2>" + esc(t("weakness_report")) + "</h2>" + (weak.length ? "<ul>" + weak.map(function (r) {
      return "<li>" + esc(t("rec_weak", {topic: r.tp.title, acc: Math.round(r.a * 100)})) + "</li>";
    }).join("") + "</ul>" : '<p class="muted">' + esc(t("no_weak")) + "</p>");
    html += '<h2>' + esc(t("your_data")) + '</h2><p class="small">' + esc(t("data_note")) + '</p><div class="row">' +
      '<button class="btn" id="an-export">' + esc(t("export_progress")) + '</button><label class="btn">' + esc(t("import_progress")) +
      ' <input type="file" id="an-import" accept="application/json,.json" hidden></label><button class="btn danger" id="an-reset">' + esc(t("reset_progress")) + "</button></div>";
    el.innerHTML = html;
    $("#an-export", el).addEventListener("click", function () {
      var data = JSON.parse(JSON.stringify(P)); data.exported_at = iso();
      var blob = new Blob([JSON.stringify(data, null, 2)], {type: "application/json"});
      var a = h("a", {href: URL.createObjectURL(blob), download: "progress-" + D.course.course_id + ".json"});
      document.body.appendChild(a); a.click(); a.remove();
    });
    $("#an-import", el).addEventListener("change", function () {
      var file = this.files[0]; if (!file) return;
      file.text().then(function (txt) {
        var data = JSON.parse(txt);
        if (!data || data.course_id !== D.course.course_id || !Array.isArray(data.attempts) || typeof data.cards !== "object") throw new Error("shape");
        if (!confirm(t("import_confirm"))) return;
        P = Object.assign(emptyProgress(), data); save(); toast(t("imported")); show("analytics");
      }).catch(function () { toast(t("import_failed")); });
    });
    $("#an-reset", el).addEventListener("click", function () {
      if (confirm(t("reset_confirm"))) { P = emptyProgress(); save(); show("analytics"); }
    });
  };

  /* ------------------------------------------------------------ search */
  var INDEX = null;
  function low(s) { return String(s).toLocaleLowerCase(LANG === "tr" ? "tr" : undefined); }
  function plainTitle(s) { return String(s).replace(/\$+([^$]*)\$+/g, "$1").replace(/\\([a-zA-Z]+)/g, "$1").replace(/[{}]/g, ""); }
  function buildIndex() {
    var idx = [];
    function add(tab, anchor, title, text) { idx.push({tab: tab, anchor: anchor, title: title, text: low(title + " " + (text || ""))}); }
    var S = D.summaries || {};
    ["quick", "exam_focused", "comprehensive"].forEach(function (k) { (S[k] || []).forEach(function (b) { add("summary", "b-" + b.id, b.heading || t("sum_" + k), b.text); }); });
    (S.chapters || []).forEach(function (c) { add("summary", "ch-" + c.id, c.title, c.blocks.map(function (b) { return b.text; }).join(" ")); });
    (S.definitions || []).forEach(function (d) { add("summary", "d-" + d.id, d.term + (d.term_original ? " (" + d.term_original + ")" : ""), d.text); });
    (S.misconceptions || []).forEach(function (m) { add("summary", "m-" + m.id, m.wrong, m.right); });
    ((D.explanations || {}).concepts || []).forEach(function (c) { add("explain", "x-" + c.id, c.title, [c.title_original, c.levels.intermediate.text].join(" ")); });
    ((D.formulas || {}).formulas || []).forEach(function (f) { add("formulas", "f-" + f.id, f.name, (f.latex || "") + " " + (f.application || "")); });
    ((D.formulas || {}).code || []).forEach(function (c) { add("formulas", "code-" + c.id, c.title, c.code); });
    (D.conflicts || []).forEach(function (c) { add("sources", "c-" + c.id, c.term, c.explanation); });
    (D.cards || []).forEach(function (c) { add("flashcards", "", c.front, c.back); });
    (D.questions || []).forEach(function (q) { add("practice", "", q.stem.slice(0, 90), q.explanation); });
    return idx.filter(function (x) { return available(x.tab); });
  }
  function setupSearch() {
    var inp = $("#sv-search"), box = $("#sv-results");
    inp.addEventListener("input", function () {
      INDEX = INDEX || buildIndex();
      var q = low(inp.value.trim());
      if (q.length < 2) { box.hidden = true; return; }
      var words = q.split(/\s+/);
      var hits = INDEX.filter(function (x) { return words.every(function (w) { return x.text.indexOf(w) >= 0; }); }).slice(0, 12);
      box.innerHTML = hits.length ? hits.map(function (x) {
        return '<a href="#/' + x.tab + (x.anchor ? "/" + encodeURIComponent(x.anchor) : "") + '"><span class="tag">' + esc(t("tab_" + x.tab)) + "</span> " + esc(plainTitle(x.title)) + "</a>";
      }).join("") : '<p class="muted small">' + esc(t("no_results")) + "</p>";
      box.hidden = false;
    });
    box.addEventListener("click", function () { box.hidden = true; inp.value = ""; });
    document.addEventListener("keydown", function (e) {
      if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) { e.preventDefault(); inp.focus(); }
      if (e.key === "Escape") box.hidden = true;
    });
  }

  /* ------------------------------------------------------------ theme + boot */
  function setTheme(th) {
    document.documentElement.setAttribute("data-theme", th);
    P.settings.theme = th; save();
    $("#sv-theme").textContent = th === "dark" ? "☀" : "☾";
    $("#sv-theme").setAttribute("aria-label", t(th === "dark" ? "light_mode" : "dark_mode"));
  }
  function boot() {
    buildNav();
    var th = P.settings.theme || (window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    setTheme(th);
    $("#sv-theme").addEventListener("click", function () { setTheme(document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark"); });
    $("#sv-menu").addEventListener("click", function () { document.body.classList.toggle("nav-open"); });
    $("#sv-nav").addEventListener("click", function () { document.body.classList.remove("nav-open"); });
    setupSearch();
    window.addEventListener("hashchange", route);
    route();
    // KaTeX loads after us (defer); render visible math once it arrives.
    var tries = 0, iv = setInterval(function () {
      if (window.renderMathInElement || ++tries > 40) {
        clearInterval(iv);
        if (window.renderMathInElement) renderMath($("#sv-main"));
        else document.body.classList.add("no-katex");
      }
    }, 250);
  }
  window.StudyvisualApp = {progress: function () { return P; }, grade: grade, planDays: planDays, show: show};
  boot();
})();
