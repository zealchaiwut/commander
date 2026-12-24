/* Mobile Create screen (issue #2939), design ref: M-Create.html. Mobile only (<768px) on
 * /project/<slug>/bulk-create; on desktop the container is display:none and the page is untouched.
 *   m.create-target  m.create-input  m.create-drafts  m.create-rejected  m.create-post
 * Drafting and feasibility are the existing /api/tickets/bulk job (BA drafts, rejected_human gate);
 * this file only splits the paste, renders the job and posts the checked drafts through
 * /api/tickets/bulk/{id}/post-selected. No timers: job progress arrives over the job's SSE stream
 * and each event re-reads the job through the shared poller's limitedFetch (window.commanderStatus, #2922).
 * Project list comes from the shared status snapshot. Write calls go through commanderMobileToken (#2936). */
(function () {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  /* Split on lines containing '---'; trim; drop empty segments. */
  function splitPrompts(text) {
    return String(text || "").split(/\r?\n/).reduce(function (acc, line) {
      if (line.indexOf("---") !== -1) acc.push([]); else acc[acc.length - 1].push(line);
      return acc;
    }, [[]]).map(function (seg) { return seg.join("\n").trim(); }).filter(Boolean);
  }

  /* Split drafts into postable and rejected, keeping server indexes. */
  function classify(tickets) {
    var ready = [], rejected = [], other = [];
    (tickets || []).forEach(function (t, i) {
      var idx = t.index != null ? t.index : i;
      if (t.state === "rejected_human") rejected.push({ index: idx, t: t });
      else if (t.state === "draft_ready") ready.push({ index: idx, t: t });
      else other.push({ index: idx, t: t });
    });
    return { ready: ready, rejected: rejected, other: other };
  }

  function checkedCount(ready, unchecked) {
    return ready.filter(function (d) { return !unchecked[d.index]; }).length;
  }

  function postLabel(n, target) {
    return "Post " + n + " tickets to " + (target === "sprint" ? "new sprint" : "Backlog");
  }

  function draftsHtml(c, unchecked) {
    var h = "";
    if (c.ready.length) {
      h += '<section data-ref="m.create-drafts" class="mc-sec"><div class="mc-h">READY TO POST · ' + c.ready.length + '</div><div class="mc-card">' +
        c.ready.map(function (d, i) {
          var labels = (d.t.suggested_labels || []).join(" · ");
          return '<label class="mc-draft' + (i ? "" : " mc-first") + '"><input type="checkbox" data-index="' + d.index + '"' + (unchecked[d.index] ? "" : " checked") + ">" +
            '<span class="mc-grow"><b>' + esc(d.t.title || d.t.prompt) + "</b>" + (labels ? '<span class="mc-sub">' + esc(labels) + "</span>" : "") + "</span></label>";
        }).join("") + "</div></section>";
    }
    if (c.rejected.length) {
      h += '<section data-ref="m.create-rejected" class="mc-sec"><div class="mc-h mc-red">NEEDS YOU · NOT TICKETED · ' + c.rejected.length + "</div>" +
        c.rejected.map(function (d) {
          var steps = (d.t.human_steps || []).map(function (s) { return "<div class=\"mc-step\">" + esc(s) + "</div>"; }).join("");
          return '<div class="mc-card mc-rej"><b>' + esc(d.t.title || d.t.prompt) + '</b><div class="mc-reason">' + esc(d.t.human_reason || d.t.error || "Needs a human") + "</div>" + steps + "</div>";
        }).join("") + "</section>";
    }
    return h;
  }

  function resultHtml(job) {
    var made = (job.tickets || []).filter(function (t) { return t.state === "created"; });
    var bad = (job.tickets || []).filter(function (t) { return t.state === "failed" || t.state === "size_warning"; });
    var h = "";
    if (made.length) {
      h += '<section class="mc-card mc-ok" data-ref="m.create-success"><b>Created ' + made.length + " ticket" + (made.length === 1 ? "" : "s") +
        (job.sprint_label ? " in " + esc(job.sprint_label) : "") + "</b>" +
        made.map(function (t) { return '<div class="mc-step">#' + esc(t.issue_num) + " " + esc(t.title) + "</div>"; }).join("") + "</section>";
    }
    bad.forEach(function (t) { h += '<div class="mc-card mc-rej"><b>' + esc(t.title || t.prompt) + '</b><div class="mc-reason">' + esc(t.error || "Not created") + "</div></div>"; });
    return h;
  }

  var CSS = ".mc-root{display:none}@media (max-width:767px){" +
    "body.mc-active>*:not(.ms-keep):not(.mds-toast):not(.mc-root){display:none!important}" +
    "body.mc-active .mc-root{display:flex;flex-direction:column;gap:14px;padding:4px 16px 150px;box-sizing:border-box;max-width:100vw;font:14px/1.4 Inter,system-ui,sans-serif;color:var(--text,#18181b)}" +
    ".mc-target{display:flex;gap:8px}.mc-target select{flex:1;min-width:0;min-height:44px;border:1px solid #d4d4d8;border-radius:10px;padding:0 10px;font:600 14px Inter,sans-serif;background:#fff}" +
    ".mc-seg{flex:1.3;display:flex;background:#e4e4e7;border-radius:10px;padding:4px}.mc-seg button{flex:1;min-height:36px;border:0;background:transparent;border-radius:8px;font:600 13px Inter,sans-serif;color:#52525b}" +
    ".mc-seg button.on{background:#fff;color:#18181b;box-shadow:0 1px 2px rgba(0,0,0,.08)}" +
    ".mc-card{background:#fff;border:1px solid #e4e4e7;border-radius:14px;padding:12px 14px;overflow:hidden}" +
    ".mc-input textarea{width:100%;box-sizing:border-box;min-height:140px;border:1px solid #d4d4d8;border-radius:10px;padding:10px;font:16px/1.4 Inter,system-ui,sans-serif;resize:vertical}" +
    ".mc-meta{display:flex;gap:8px;align-items:center;margin-bottom:8px}.mc-sub{display:block;font-size:12px;color:#71717a}.mc-grow{flex:1;min-width:0}" +
    ".mc-h{font-size:12px;font-weight:700;color:#52525b;letter-spacing:.04em;margin-bottom:8px}.mc-red{color:#991b1b}.mc-sec{display:flex;flex-direction:column}" +
    ".mc-sec .mc-card{padding:0}.mc-draft{display:flex;gap:12px;align-items:flex-start;padding:12px 14px;border-top:1px solid #f0f0f2;min-height:44px;box-sizing:border-box}.mc-draft.mc-first{border-top:0}" +
    ".mc-draft input{width:20px;height:20px;margin-top:2px;accent-color:#18181b}" +
    ".mc-card.mc-rej{padding:12px 14px;border-color:#fca5a5;background:#fef2f2;margin-bottom:8px}.mc-reason{font-size:13px;color:#991b1b;margin-top:4px}.mc-step{font-size:13px;color:#3f3f46;margin-top:6px}" +
    ".mc-card.mc-ok{padding:12px 14px;border-color:#86efac;background:#f0fdf4}" +
    ".mc-err{color:#b91c1c;font-size:13px}.mc-err[hidden]{display:none}" +
    ".mc-btn{width:100%;min-height:44px;border-radius:10px;border:1px solid #d4d4d8;background:#fff;color:#18181b;font:600 14px Inter,sans-serif}.mc-btn.pri{background:#18181b;border-color:#18181b;color:#fff}.mc-btn[disabled]{opacity:.45}" +
    ".mc-post{position:fixed;left:0;right:0;bottom:calc(56px + env(safe-area-inset-bottom,0px));z-index:999;padding:10px 16px;background:#fff;border-top:1px solid #e4e4e7;box-sizing:border-box}}";

  function mount(doc, win) {
    var loc = win.location;
    if (!/^\/project\/[^/]+\/bulk-create\/?$/.test(loc.pathname)) return null;
    var slug = decodeURIComponent(/^\/project\/([^/]+)/.exec(loc.pathname)[1]);
    var cs = win.commanderStatus;
    var tok = win.commanderMobileToken;

    var style = doc.createElement("style"); style.textContent = CSS; doc.head.appendChild(style);
    var host = doc.createElement("div");
    host.className = "mc-root"; host.setAttribute("data-ref", "m.create");
    host.innerHTML = '<div class="mc-target" data-ref="m.create-target"><label class="mc-grow"><span style="position:absolute;left:-9999px">Project</span><select class="mc-proj"></select></label>' +
      '<div class="mc-seg" role="group" aria-label="Put tickets in"><button type="button" data-target="backlog" class="on">Backlog</button><button type="button" data-target="sprint">New sprint</button></div></div>' +
      '<section class="mc-card mc-input" data-ref="m.create-input"><div class="mc-meta"><b class="mc-count">0 requirements</b><span class="mc-sub">split by ---</span></div>' +
      '<textarea class="mc-text" aria-label="Paste requirements" placeholder="Paste requirements. Separate tickets with a --- line."></textarea>' +
      '<div class="mc-err" role="alert" hidden></div><button type="button" class="mc-btn mc-draftbtn" style="margin-top:10px" disabled>Draft tickets</button></section>' +
      '<div class="mc-out"></div>' +
      '<div class="mc-post" data-ref="m.create-post"><button type="button" class="mc-btn pri mc-postbtn" disabled>Post 0 tickets to Backlog</button></div>';
    doc.body.appendChild(host); doc.body.classList.add("mc-active");

    var q = function (s) { return host.querySelector(s); };
    var st = { repo: null, target: "backlog", jobId: null, job: null, unchecked: {}, busy: false, posted: false, es: null };

    function setErr(msg) { var e = q(".mc-err"); e.textContent = msg || ""; e.hidden = !msg; }
    function readFetch() { return cs && cs.limitedFetch ? cs.limitedFetch : win.fetch.bind(win); }
    function writer() { return tok ? tok.write : win.fetch.bind(win); }
    function errText(e) { return e && e.message ? e.message : String(e); }
    function httpErr(r) {
      return r.text().then(function (t) {
        var d = t; try { var j = JSON.parse(t); d = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail || j); } catch (_) { /* raw */ }
        throw new Error("HTTP " + r.status + (d ? ": " + d : ""));
      });
    }

    function paint() {
      var prompts = splitPrompts(q(".mc-text").value);
      q(".mc-count").textContent = prompts.length + " requirement" + (prompts.length === 1 ? "" : "s");
      q(".mc-draftbtn").disabled = st.busy || !prompts.length || !st.repo;
      var c = classify(st.job && st.job.tickets);
      var html = st.posted ? resultHtml(st.job) : draftsHtml(c, st.unchecked);
      if (st.job && !st.posted && !c.ready.length && !c.rejected.length && st.job.status !== "running" && st.job.tickets.length) {
        html += '<div class="mc-card mc-rej"><div class="mc-reason">' + esc(st.job.tickets[0].error || "No drafts were produced.") + "</div></div>";
      }
      q(".mc-out").innerHTML = html;
      var n = st.posted ? 0 : checkedCount(c.ready, st.unchecked);
      var pb = q(".mc-postbtn");
      pb.textContent = st.busy && st.posted ? "Posting…" : postLabel(n, st.target);
      pb.disabled = st.busy || n === 0;
      host.querySelectorAll(".mc-seg button").forEach(function (b) { b.classList.toggle("on", b.getAttribute("data-target") === st.target); });
    }

    function fillProjects(status) {
      var sel = q(".mc-proj");
      var repos = ((status && status.projects) || []).map(function (p) { return p.project; }).filter(Boolean);
      if (!repos.length) return;
      if (!st.repo) {
        st.repo = repos.filter(function (r) { return r.split("/").pop() === slug; })[0] || repos[0];
      }
      sel.innerHTML = repos.map(function (r) {
        return '<option value="' + esc(r) + '"' + (r === st.repo ? " selected" : "") + ">" + esc(r.split("/").pop()) + "</option>";
      }).join("");
      paint();
    }

    function closeStream() { if (st.es) { st.es.close(); st.es = null; } }
    function refresh() {
      return readFetch()("/api/tickets/bulk/" + encodeURIComponent(st.jobId)).then(function (r) { return r.ok ? r.json() : null; }).then(function (job) {
        if (!job) return null;
        st.job = job;
        var active = job.tickets.some(function (t) { return t.state === "pending" || t.state === "drafting"; });
        if (!active && job.status !== "running") { st.busy = false; closeStream(); }
        paint();
        return job;
      }).catch(function () { /* keep last good */ });
    }
    function watch() {
      closeStream();
      if (!win.EventSource) { return refresh(); }
      var es = new win.EventSource("/api/tickets/bulk/" + encodeURIComponent(st.jobId) + "/stream");
      st.es = es;
      es.addEventListener("snapshot", function () { refresh(); });
      es.addEventListener("update", function () { refresh(); });
      es.onerror = function () { refresh(); };
      return refresh();
    }

    function draft() {
      var prompts = splitPrompts(q(".mc-text").value);
      if (!prompts.length || !st.repo) return;
      setErr(""); st.busy = true; st.posted = false; st.unchecked = {}; st.job = null; paint();
      var fd = new win.FormData();
      fd.append("repo", st.repo);
      fd.append("prompts", JSON.stringify(prompts));
      fd.append("sprint_label", st.target === "sprint" ? "NEW" : "");
      writer()("/api/tickets/bulk", { method: "POST", body: fd }).then(function (r) {
        if (!r.ok) return httpErr(r);
        return r.json();
      }).then(function (j) { st.jobId = j.job_id; return watch(); })
        .catch(function (e) { st.busy = false; setErr("Could not draft: " + errText(e)); paint(); });
    }

    function post() {
      var c = classify(st.job && st.job.tickets);
      var picks = c.ready.filter(function (d) { return !st.unchecked[d.index]; });
      if (!picks.length || st.busy) return;
      setErr(""); st.busy = true; st.posted = true; paint();
      var body = { tickets: picks.map(function (d) { return { index: d.index }; }), sprint_label: st.target === "sprint" ? "NEW" : "" };
      if (st.job && st.job.sprint_label && st.target === "sprint") body.sprint_label = st.job.sprint_label;
      writer()("/api/tickets/bulk/" + encodeURIComponent(st.jobId) + "/post-selected", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
      }).then(function (r) { if (!r.ok) return httpErr(r); return watch(); })
        .catch(function (e) { st.busy = false; st.posted = false; setErr("Could not post: " + errText(e)); paint(); });
    }

    host.addEventListener("click", function (ev) {
      var seg = ev.target.closest && ev.target.closest(".mc-seg button");
      if (seg) { st.target = seg.getAttribute("data-target"); paint(); return; }
      if (ev.target.closest && ev.target.closest(".mc-draftbtn")) { draft(); return; }
      if (ev.target.closest && ev.target.closest(".mc-postbtn")) post();
    });
    host.addEventListener("change", function (ev) {
      var t = ev.target;
      if (t.classList && t.classList.contains("mc-proj")) { st.repo = t.value; paint(); return; }
      var idx = t.getAttribute && t.getAttribute("data-index");
      if (idx != null) { if (t.checked) delete st.unchecked[idx]; else st.unchecked[idx] = true; paint(); }
    });
    host.addEventListener("input", function (ev) { if (ev.target.classList && ev.target.classList.contains("mc-text")) paint(); });

    if (cs) { cs.subscribe(fillProjects); cs.start(); }
    paint();
    return host;
  }

  var api = { splitPrompts: splitPrompts, classify: classify, checkedCount: checkedCount, postLabel: postLabel,
    draftsHtml: draftsHtml, resultHtml: resultHtml, mount: mount, CSS: CSS };
  if (typeof window !== "undefined" && typeof document !== "undefined" && document.querySelector) {
    window.commanderMobileCreate = api;
    var go = function () { mount(document, window); };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", go); else go();
  }
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
