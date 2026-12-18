"""Build a static, click-through preview of QBank (sample data, nothing saved).

Renders the real pages from a throwaway database, then writes them as plain files with a
small script standing in for the server. Usage: python scripts/build_preview.py OUT_DIR
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["QBANK_DATA_DIR"] = tempfile.mkdtemp(prefix="qbank-preview-")
os.environ.setdefault("QBANK_SECRET_KEY", "preview")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402

SHIM = r"""
// Preview only: stands in for the server so the real pages can be clicked through.
(function () {
  "use strict";
  var DATA = window.QBANK_PREVIEW;
  window.confirm = function () { return true; };

  function toast(text) {
    var el = document.getElementById("pv-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "pv-toast";
      el.setAttribute("role", "status");
      el.style.cssText = "position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:99;max-width:min(92vw,520px);" +
        "background:#f6ecc9;color:#161614;font:500 14px/1.4 'Instrument Sans',sans-serif;padding:12px 16px;border-radius:8px;" +
        "box-shadow:0 12px 40px -12px rgba(0,0,0,.5);transition:opacity .2s;pointer-events:none";
      document.body.appendChild(el);
    }
    el.textContent = text;
    el.style.opacity = "1";
    clearTimeout(toast.t);
    toast.t = setTimeout(function () { el.style.opacity = "0"; }, 3200);
  }
  var SAVED = "This is a preview with sample data, so that isn't saved. It works in the real app.";

  function target(href) {
    var url = new URL(href, "http://qbank.local" + (window.QBANK_PATH || "/"));
    var path = url.pathname, tab = url.searchParams.get("tab");
    if (path === "/") return "home.html";
    if (path === "/login") return "login.html";
    if (path === "/signup") return "signup.html";
    if (path === "/new") return "new.html";
    if (path.indexOf("/courses/") === 0) return "course-" + (tab || "material") + ".html";
    if (path === "/study") return url.searchParams.get("course") || url.searchParams.get("lecture") ? "study-course.html" : "study.html";
    if (path === "/tests") return url.searchParams.get("course") || url.searchParams.get("lecture") ? "tests-course.html" : "tests.html";
    if (path === "/library") return "library.html";
    if (path.indexOf("/library/") === 0) return "library-course.html";
    if (/^\/tests\/\d+$/.test(path)) return "result.html";
    if (path.indexOf("/lectures/") === 0) return "lecture.html";
    return null;
  }
  function go(file) {
    try { parent.postMessage({ qbankView: file.replace(".html", "") }, "*"); } catch (e) {}
    location.href = file;
  }

  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a[href]");
    if (!a) return;
    var href = a.getAttribute("href");
    if (href.charAt(0) === "#") return;
    e.preventDefault();
    if (/\.html/.test(href)) return location.reload();
    var file = target(href);
    if (file) go(file); else toast(SAVED);
  }, true);

  function handleForm(form, e) {
    if (e) e.preventDefault();
    var action = form.getAttribute("action") || "";
    if (action === "/logout") return go("login.html");
    if (action === "/login" || action === "/signup") return go("home.html");
    if (action === "/tests" || /\/redo$/.test(action)) return go("test.html");
    if (action === "/library") return go("library.html");
    if (action === "/new") return go("course-material.html");
    toast(SAVED);
    var busy = document.getElementById("drop-busy");
    if (busy && !busy.hidden) setTimeout(function () { location.reload(); }, 1600);
  }
  document.addEventListener("submit", function (e) {
    if (e.defaultPrevented) return;
    handleForm(e.target, e);
  });
  HTMLFormElement.prototype.submit = function () { handleForm(this); };

  // A much-simplified scheduler: enough to make a session feel right.
  var seen = {};
  function review(id, body) {
    var items = DATA.due.items;
    var item = items.filter(function (i) { return i.id === id; })[0];
    var correct = body.choice === item.payload.answer;
    var rating = !correct ? 1 : body.unsure ? 2 : 3;
    if (body.practice) return { correct: correct, rating: rating, requeue: false, next: null, preview: null };
    var step = seen[id] || 0;
    var done = rating === 4 || (rating === 3 && step >= 1);
    seen[id] = rating === 1 ? 0 : step + 1;
    return {
      correct: correct, rating: rating, requeue: !done,
      next: done ? (rating === 4 ? "8 days" : "2 days") : "10 min",
      preview: { 1: "1 min", 2: "6 min", 3: step >= 0 && rating !== 1 ? "2 days" : "10 min", 4: "8 days" }
    };
  }
  function json(data) {
    return Promise.resolve({ ok: true, status: 200, json: function () { return Promise.resolve(data); } });
  }
  window.fetch = function (url, options) {
    url = String(url);
    var m;
    if (/^\/api\/events\/\d+\/delete/.test(url)) return json({ ok: true });
    if (url === "/api/events") {
      var made = JSON.parse((options && options.body) || "{}");
      made.id = Date.now();
      return json(made);
    }
    if (url === "/api/home") return json({ ok: true });
    if (url.indexOf("/api/queue") === 0) {
      var queue = JSON.parse(JSON.stringify(DATA.due));
      var only = url.match(/[?&]course=(\d+)/);
      if (only || /[?&]lecture=/.test(url)) {
        var cid = only ? Number(only[1]) : 1;
        queue.items = queue.items.filter(function (i) { return i.courseId === cid; });
      }
      return json(queue);
    }
    if (/^\/api\/tests\/\d+\/finish/.test(url)) return json({ url: "/tests/1" });
    if (/^\/api\/tests\/\d+\/answer/.test(url)) return json({ ok: true });
    if (/^\/api\/tests\/\d+$/.test(url)) {
      var test = JSON.parse(JSON.stringify(DATA.test));
      if (window.QBANK_PATH === "/tests/timed") { test.mode = "timed"; test.secondsLeft = test.items.length * 90; }
      return json(test);
    }
    if ((m = url.match(/^\/api\/items\/(\d+)\/review/))) {
      return json(review(Number(m[1]), JSON.parse((options && options.body) || "{}")));
    }
    if (/^\/api\/items\/\d+\/delete/.test(url)) return json({ ok: true });
    if ((m = url.match(/^\/api\/items\/(\d+)$/))) {
      var edit = JSON.parse((options && options.body) || "{}");
      var payload = edit.front != null
        ? { front: edit.front, back: edit.back }
        : { stem: edit.stem, choices: edit.choices, answer: edit.answer, explanation: edit.explanation };
      var known = DATA.due.items.filter(function (i) { return i.id === Number(m[1]); })[0];
      if (known && known.payload.difficulty) payload.difficulty = known.payload.difficulty;
      if (known && known.payload.figure) payload.figure = known.payload.figure;
      toast("Edited for this preview only; in the real app the change is saved.");
      return json({ ok: true, payload: payload, topic: edit.topic });
    }
    return json({ sources: [] });
  };
})();
"""

SHELL = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>QBank preview</title>
<style>
  html,body{margin:0;height:100%;background:#0d0d0c}
  body{display:flex;flex-direction:column;font:500 12px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
  .bar{flex:none;display:flex;flex-wrap:wrap;gap:4px 16px;justify-content:space-between;align-items:center;padding:7px 14px;
    background:#000;color:#a39c88;letter-spacing:.02em}
  .bar b{color:#fff;font-weight:600}
  .bar nav,.bar .looks{display:flex;flex-wrap:wrap;align-items:center;gap:4px}
  .bar .looks{gap:6px}
  .bar button{font:inherit;color:#fff;background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.2);border-radius:6px;
    padding:4px 9px;cursor:pointer}
  .bar button:hover{background:rgba(255,255,255,.2)}
  .bar button[aria-current="true"]{background:#f6ecc9;color:#161614;border-color:#f6ecc9}
  iframe{flex:1;width:100%;border:0;background:#0d0d0c}
</style>
</head>
<body>
<div class="bar">
  <span><b>QBank preview</b> · sample data, nothing is saved</span>
  <nav aria-label="Screens">
    <button type="button" data-view="home">Home</button>
    <button type="button" data-view="new">New material</button>
    <button type="button" data-view="course-material">Course</button>
    <button type="button" data-view="lecture">Lecture</button>
    <button type="button" data-view="study">Review</button>
    <button type="button" data-view="tests">Test builder</button>
    <button type="button" data-view="test">Tutor test</button>
    <button type="button" data-view="test-timed">Timed test</button>
    <button type="button" data-view="result">Result</button>
    <button type="button" data-view="library">Library</button>
    <button type="button" data-view="library-course">Shared course</button>
    <button type="button" data-view="login">Sign in</button>
  </nav>
  <span class="looks" role="group" aria-label="Look">Look
    <button type="button" data-set-look="lab" aria-current="true">Lab</button>
    <button type="button" data-set-look="paper" aria-current="false">Notebook</button>
  </span>
</div>
<iframe id="app" title="QBank"></iframe>
<script>
(function () {
  var VIEWS = __VIEWS__;
  var frame = document.getElementById("app");
  var buttons = document.querySelectorAll("[data-view]");
  // Two looks of the same screens. The bar and the menu inside the page both switch it.
  var look = "lab";
  var lookButtons = document.querySelectorAll("[data-set-look]");
  function markLook() {
    lookButtons.forEach(function (b) { b.setAttribute("aria-current", String(b.dataset.setLook === look)); });
  }
  function sendLook() {
    try { frame.contentWindow.postMessage({ setQbankLook: look }, "*"); } catch (e) {}
  }
  lookButtons.forEach(function (b) {
    b.addEventListener("click", function () { look = b.dataset.setLook; markLook(); sendLook(); });
  });
  frame.addEventListener("load", function () { if (look === "paper") sendLook(); });
  function mark(view) {
    buttons.forEach(function (b) {
      var on = b.dataset.view === view ||
        (b.dataset.view === "course-material" && view.indexOf("course-") === 0);
      b.setAttribute("aria-current", String(on));
    });
    if (location.hash.slice(1) !== view) { try { history.replaceState(null, "", "#" + view); } catch (e) {} }
  }
  function show(view) {
    if (VIEWS.indexOf(view) < 0) view = "home";
    frame.src = view + ".html";
    mark(view);
  }
  buttons.forEach(function (b) { b.addEventListener("click", function () { show(b.dataset.view); }); });
  window.addEventListener("message", function (e) {
    if (e.source === frame.contentWindow && e.data && typeof e.data.qbankLook === "string") {
      look = e.data.qbankLook === "paper" ? "paper" : "lab";
      markLook();
    }
    if (e.source === frame.contentWindow && e.data && typeof e.data.qbankView === "string" && VIEWS.indexOf(e.data.qbankView) >= 0) {
      mark(e.data.qbankView);
    }
  });
  window.addEventListener("hashchange", function () {
    var view = location.hash.slice(1);
    if (VIEWS.indexOf(view) >= 0 && frame.src.indexOf(view + ".html") < 0) show(view);
  });
  show(location.hash.slice(1) || "home");
})();
</script>
</body>
</html>
"""


# (stem, options, index of the answer, explanation, topic)
QUESTIONS_EXTRA = {
    "Cardiology: heart failure": [
        ("A 68-year-old man has breathlessness lying flat and bibasal crackles. Which finding best fits left-sided heart failure?",
         ["Raised JVP", "Pulmonary oedema on chest X-ray", "Ankle oedema", "Hepatomegaly"], 1,
         "Left-sided failure raises pulmonary venous pressure, giving pulmonary oedema. The others are signs of right-sided failure.", "Left heart failure"),
        ("Which drug relieves congestion in heart failure but has not been shown to improve survival?",
         ["Bisoprolol", "Ramipril", "Furosemide", "Spironolactone"], 2,
         "Loop diuretics treat symptoms of fluid overload. The other three improve survival in HFrEF.", "Treatment"),
        ("A 72-year-old woman with ankle swelling has a raised JVP and a tender, enlarged liver. Her lungs are clear. Which chamber is most likely failing?",
         ["Left atrium", "Left ventricle", "Right ventricle", "Both ventricles equally"], 2,
         "Raised JVP, peripheral oedema and hepatomegaly with clear lungs are the signs of right heart failure.", "Right heart failure"),
        ("A 60-year-old man is breathless on exertion. His BNP is markedly raised. What does this result most directly reflect?",
         ["Myocardial necrosis", "Ventricular wall stretch", "Systemic inflammation", "Renal impairment"], 1,
         "BNP is released by ventricular myocytes in response to stretch, as in heart failure. Troponin, not BNP, marks necrosis.", "Investigations"),
        ("An echocardiogram in a 58-year-old man with breathlessness shows an ejection fraction of 32%. How is his heart failure classified?",
         ["Heart failure with preserved ejection fraction", "Heart failure with reduced ejection fraction", "High-output heart failure", "Isolated diastolic dysfunction"], 1,
         "An ejection fraction of 40% or below defines HFrEF, the group in which ACE inhibitors, beta blockers, MRAs and SGLT2 inhibitors improve survival.", "Definitions"),
    ],
    "Renal physiology": [
        ("A drug blocks NKCC2. In which part of the nephron does it act?",
         ["Proximal tubule", "Thick ascending limb", "Distal convoluted tubule", "Collecting duct"], 1,
         "NKCC2 is the sodium-potassium-chloride transporter of the thick ascending limb, the target of loop diuretics.", "Diuretics"),
        ("ADH increases water reabsorption mainly by which mechanism?",
         ["Inserting aquaporin-2 in the collecting duct", "Raising GFR", "Blocking ENaC", "Stimulating renin release"], 0,
         "ADH acts on V2 receptors to insert aquaporin-2 channels into the collecting duct's luminal membrane.", "Water balance"),
        ("In a healthy adult, where is the largest share of filtered sodium reabsorbed?",
         ["Proximal convoluted tubule", "Thick ascending limb", "Distal convoluted tubule", "Collecting duct"], 0,
         "About two thirds of filtered sodium is reabsorbed in the proximal convoluted tubule, with water following.", "Tubular function"),
        ("A fall in sodium chloride delivery to the distal tubule is sensed by which structure?",
         ["Juxtaglomerular cells", "Macula densa", "Mesangial cells", "Podocytes"], 1,
         "The macula densa senses tubular sodium chloride and signals the afferent arteriole and the renin-releasing juxtaglomerular cells.", "Tubuloglomerular feedback"),
        ("A healthy 25-year-old kidney donor has his filtration measured before surgery. Which result is expected?",
         ["About 30 mL/min", "About 60 mL/min", "About 110 mL/min", "About 250 mL/min"], 2,
         "Normal GFR in a healthy young adult is roughly 100 to 125 mL/min.", "Filtration"),
    ],
    "Pharmacology: antibiotics": [
        ("A 30-year-old runner develops Achilles tendon pain a week after starting an antibiotic for a urinary infection. Which class is most likely responsible?",
         ["Macrolides", "Fluoroquinolones", "Penicillins", "Tetracyclines"], 1,
         "Fluoroquinolones are associated with tendinopathy and tendon rupture.", "Adverse effects"),
        ("Clavulanic acid is added to amoxicillin for which reason?",
         ["It widens tissue penetration", "It inhibits beta-lactamase", "It slows renal excretion", "It blocks efflux pumps"], 1,
         "Clavulanic acid inhibits bacterial beta-lactamase, protecting amoxicillin from being broken down.", "Beta-lactams"),
        ("Penicillins kill bacteria by which mechanism?",
         ["Blocking the 30S ribosomal subunit", "Inhibiting DNA gyrase", "Binding penicillin-binding proteins to block cell wall synthesis", "Disrupting folate synthesis"], 2,
         "Beta-lactams bind penicillin-binding proteins and stop peptidoglycan cross-linking.", "Beta-lactams"),
        ("A 26-year-old pregnant woman has a chlamydial infection. Which antibiotic class should be avoided because it stains fetal teeth?",
         ["Macrolides", "Penicillins", "Cephalosporins", "Tetracyclines"], 3,
         "Tetracyclines deposit in developing teeth and bone and are avoided in pregnancy and young children.", "Adverse effects"),
        ("A patient with MRSA bacteraemia is started on intravenous vancomycin. What should be monitored during treatment?",
         ["Trough drug levels and renal function", "Liver enzymes only", "INR", "Serum potassium only"], 0,
         "Vancomycin has a narrow therapeutic range and can injure the kidney, so trough levels and renal function are followed.", "Glycopeptides"),
        ("Azithromycin stops bacterial protein synthesis by binding which target?",
         ["30S ribosomal subunit", "50S ribosomal subunit", "RNA polymerase", "Topoisomerase IV"], 1,
         "Macrolides bind the 50S ribosomal subunit and block translocation.", "Protein synthesis"),
    ],
    "Neuroanatomy: brainstem": [
        ("Which cranial nerve nuclei lie in the midbrain?",
         ["III and IV", "V and VI", "VII and VIII", "IX and X"], 0,
         "The oculomotor and trochlear nuclei are in the midbrain.", "Cranial nerves"),
        ("A 64-year-old man has sudden vertigo, hoarseness, loss of pain and temperature on the left face and right body, and normal limb strength. Which artery is most likely occluded?",
         ["Anterior spinal artery", "Basilar artery", "Posterior inferior cerebellar artery", "Posterior cerebral artery"], 2,
         "This is lateral medullary (Wallenberg) syndrome, usually from occlusion of the posterior inferior cerebellar artery.", "Blood supply"),
        ("Why is limb strength preserved in lateral medullary syndrome?",
         ["The corticospinal tracts lie medially", "The corticospinal tracts have already crossed", "Motor fibres run in the cerebellar peduncles", "Strength is supplied from the opposite hemisphere"], 0,
         "The pyramids, carrying the corticospinal tracts, sit in the medial medulla and are spared by a lateral lesion.", "Wallenberg syndrome"),
        ("A lesion of the facial nerve nucleus would be found in which part of the brainstem?",
         ["Midbrain", "Pons", "Upper medulla", "Lower medulla"], 1,
         "The facial motor nucleus lies in the pons, with nerves V, VI and VIII.", "Cranial nerves"),
    ],
}


def localise(html: str, path: str) -> str:
    """Make a rendered page work as a plain file next to its assets."""
    html = html.replace("<!doctype html>", "<!DOCTYPE html>", 1)
    html = re.sub(r"<script>document\.cookie.*?</script>\n?", "", html)
    html = html.replace('"/static/', '"static/')
    inject = (
        f"<script>window.QBANK_PATH = {json.dumps(path)};</script>"
        '<script src="preview-data.js"></script><script src="preview.js"></script>'
    )
    return html.replace("</head>", inject + "\n</head>", 1)


def main(out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "app" / "static", out / "static")
    css = out / "static" / "css" / "app.css"
    css.write_text(css.read_text().replace('url("/static/fonts/', 'url("../fonts/'))

    db_url = f"sqlite:///{Path(os.environ['QBANK_DATA_DIR']) / 'preview.db'}"
    app = create_app(db_url)
    views: dict[str, str] = {}
    with TestClient(app) as client:
        views["login"] = localise(client.get("/login").text, "/login")
        views["signup"] = localise(client.get("/signup").text, "/signup")
        client.post("/signup", data={"name": "Sabo", "email": "sabo@example.com", "password": "preview-only"})
        # The built-in sample can't be shared; unmark it here so the share panel shows in the preview.
        from sqlalchemy import text as sql

        from app.models import make_engine as _engine

        with _engine(db_url).begin() as conn:
            conn.execute(sql("UPDATE courses SET is_sample = 0"))
        # A few weeks of study history, so the calendar and the home widgets have something to show.
        import random as _random
        from datetime import datetime as _dt, timedelta as _td, timezone as _tz

        from sqlalchemy.orm import Session as _Session

        from app import srs as _srs
        from app.models import Item as _Item, Review as _Review

        _random.seed(4)
        with _Session(_engine(db_url)) as db:
            now = _dt.now(_tz.utc)
            items = list(db.query(_Item).order_by(_Item.id))
            for back in range(1, 24):
                if back in (5, 6, 13, 19):
                    continue  # days off
                for _ in range(_random.randint(4, 14)):
                    item = _random.choice(items)
                    right = _random.random() > (0.5 if item.topic in ("Sciatic nerve", "Gluteal muscles") else 0.12)
                    db.add(_Review(
                        user_id=1, item_id=item.id, rating=3 if right else 1, practice=True,
                        correct=right, reviewed_at=now - _td(days=back, hours=2),
                    ))
            for n, item in enumerate(items[:4]):  # some already learned, falling due over the coming days
                _srs.apply_review(item, _srs.GOOD, now - _td(days=6))
                _srs.apply_review(item, _srs.GOOD, now - _td(days=5))
                item.due = now + _td(days=[0, 1, 3, 8][n], hours=3)
            # More courses, so the home widget and the menu show what a term's worth looks like.
            from app.models import Course as _Course, Source as _Source
            # name: (week, how many questions are already learned, how many of those are due, days since opened)
            extra = {
                "Cardiology: heart failure": (3, 5, 4, 1),
                "Renal physiology": (4, 4, 4, 3),
                "Pharmacology: antibiotics": (5, 5, 4, 6),
                "Neuroanatomy: brainstem": (6, 3, 3, 9),
            }
            for name, (week, learned_n, due_n, days_ago) in extra.items():
                course = _Course(user_id=1, name=name, color=(1 + list(extra).index(name)) % 4,
                                 touched_at=now - _td(days=days_ago, hours=1))
                lecture = _Source(course=course, title=name.split(": ")[-1].capitalize() + " lecture", text="", status="ready", week=week)
                lecture.created_at = now - _td(days=days_ago + 3)
                for n, (stem, choices, answer, why, topic) in enumerate(QUESTIONS_EXTRA[name]):
                    q = _Item(source=lecture, kind="question", topic=topic, payload={
                        "stem": stem, "choices": [{"text": c, "why": ""} for c in choices], "answer": answer,
                        "explanation": why, "difficulty": ["easy", "medium", "medium", "hard"][n % 4]})
                    course.items.append(q)
                    if n < learned_n:
                        _srs.apply_review(q, _srs.GOOD, now - _td(days=7))
                        _srs.apply_review(q, _srs.GOOD, now - _td(days=6))
                        q.due = now + (_td(hours=-3) if n < due_n else _td(days=4 + n))
                db.add(course)
            db.flush()
            for q in db.query(_Item).filter(_Item.kind == "question", _Item.course_id > 1):
                right = q.id % 3 != 0
                db.add(_Review(user_id=1, item_id=q.id, rating=3 if right else 1, practice=True, correct=right,
                               reviewed_at=now - _td(days=2)))
            sample_course = db.get(_Course, 1)
            sample_course.touched_at = now
            from app.models import Event as _Event
            for title, kind, ahead in (("Anatomy practical", "exam", 12), ("Case write-up", "deadline", 5), ("MSK block final", "exam", 38)):
                db.add(_Event(user_id=1, title=title, kind=kind, day=(now + _td(days=ahead)).date().isoformat()))
            db.commit()
        for tab in ("material", "outline", "questions"):
            views[f"course-{tab}"] = localise(client.get(f"/courses/1?tab={tab}").text, "/courses/1")
        views["new"] = localise(client.get("/new").text, "/new")
        views["study"] = localise(client.get("/study").text, "/study")
        views["study-course"] = localise(client.get("/study?course=1").text, "/study?course=1")
        views["lecture"] = localise(client.get("/lectures/1").text, "/lectures/1")
        data = {"due": client.get("/api/queue").json()}
        # One open tutor test to click through, and one finished timed test for the result page.
        client.post("/tests", data={"scope": ["1:1"], "count": "0", "mode": "tutor"})
        views["test"] = localise(client.get("/tests/1").text, "/tests/1")
        data["test"] = client.get("/api/tests/1").json()
        client.post("/tests", data={"scope": ["1:1"], "count": "0", "mode": "timed"})
        views["test-timed"] = localise(client.get("/tests/2").text, "/tests/timed")
        sat = client.get("/api/tests/2").json()["items"]
        client.post("/api/tests/2/answer", json={"item": sat[0]["id"], "choice": sat[0]["payload"]["answer"]})
        client.post("/api/tests/2/answer", json={"item": sat[1]["id"], "choice": (sat[1]["payload"]["answer"] + 1) % 5})
        client.post("/api/tests/2/answer", json={"item": sat[2]["id"], "choice": sat[2]["payload"]["answer"]})
        client.post("/api/tests/2/finish")
        views["result"] = localise(client.get("/tests/2").text, "/tests/2")
        # A term's worth of test history, so the All tests tab and its trend have something to show.
        from datetime import datetime, timedelta, timezone

        from sqlalchemy.orm import Session as _S2

        from app.models import Item as _I2, Test as _T2

        with _S2(_engine(db_url)) as db:
            qs = [i for i in db.query(_I2).filter(_I2.kind == "question").order_by(_I2.id)]
            past_tests = [("Mixed block", "tutor", 11, 5, 24), ("Cardiology: heart failure", "timed", 6, 3, 20),
                          ("Missed questions", "tutor", 5, 3, 16), ("Renal physiology · Week 4", "timed", 8, 6, 11),
                          ("Mixed block", "timed", 11, 8, 7), ("Pharmacology: antibiotics", "tutor", 6, 5, 3)]
            for label, mode, n, right, ago in past_tests:
                picked = qs[:n]
                answers = {str(q.id): (q.payload["answer"] if k < right else (q.payload["answer"] + 1) % len(q.payload["choices"]))
                           for k, q in enumerate(picked)}
                when = datetime.now(timezone.utc) - timedelta(days=ago)
                db.add(_T2(user_id=1, label=label, mode=mode, seconds=n * 90 if mode == "timed" else None,
                           item_ids=[q.id for q in picked], answers=answers, total=n, correct=right,
                           started_at=when, finished_at=when + timedelta(minutes=n)))
            db.commit()
        views["tests"] = localise(client.get("/tests").text, "/tests")
        views["tests-course"] = localise(client.get("/tests?course=1").text, "/tests?course=1")
        # Stock the library with courses shared by a few other students.
        from datetime import datetime, timedelta, timezone

        from sqlalchemy.orm import Session

        from app import sample
        from app.models import Course, User, make_engine

        shelves = [
            ("Maya", "Lower limb: gluteal region and hip", "Year 1 MSK block, week 4. Nerves, muscles and the clinical signs.", 12),
            ("Omar", "Gluteal region for anatomy finals", "Short set I made before the practical exam.", 5),
            ("Priya", "MSK block: posterior hip", None, 0),
        ]
        with Session(make_engine(db_url)) as db:
            for n, (name, title, about, copies) in enumerate(shelves):
                other = User(name=name, email=f"{name.lower()}@example.com", password_hash="x")
                db.add(other)
                db.flush()
                course = sample.create_sample_course(db, other)
                course.name, course.is_sample, course.description = title, False, about
                course.shared_at = datetime.now(timezone.utc) - timedelta(days=n)
                db.flush()
                for _ in range(copies):
                    db.add(Course(user_id=other.id, name=title, copied_from_id=course.id))
            db.commit()
            first = db.query(Course).filter(Course.shared_at.is_not(None)).order_by(Course.id).first().id
        views["library"] = localise(client.get("/library").text, "/library")
        views["library-course"] = localise(client.get(f"/library/{first}").text, f"/library/{first}")
        views["home"] = localise(client.get("/").text, "/")  # last, so its widgets see the tests and the library
    for name, html in views.items():
        (out / f"{name}.html").write_text(html)
    (out / "preview-data.js").write_text("window.QBANK_PREVIEW = " + json.dumps(data) + ";\n")
    (out / "preview.js").write_text(SHIM.lstrip())
    (out / "index.html").write_text(SHELL.replace("__VIEWS__", json.dumps(sorted(views))))
    print(f"Wrote {len(views)} screens to {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
