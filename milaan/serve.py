"""A small local web page for people who will not use a command line: choose a folder or upload a zip, get the review.
Standard library only. It listens on 127.0.0.1 and is meant for one user on their own machine."""
import html, io, os, re, time, zipfile, urllib.parse
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .cli import review

PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Milaan</title>
<style>body{margin:0;background:#f6f5f1;color:#1c1d1f;font:15px/1.5 "Segoe UI",system-ui,sans-serif}main{max-width:760px;margin:0 auto;padding:36px 24px}
h1{font:600 26px Georgia,serif;margin:0 0 4px}p.s{color:#5d6168;margin:0 0 22px}form{background:#fff;border:1px solid #dedcd5;border-radius:6px;padding:16px 18px;margin:14px 0}
label{display:block;font-weight:600;margin-bottom:6px}input[type=text],input[type=file]{width:100%;font:inherit;padding:7px 9px;border:1px solid #cfcdc6;border-radius:6px;box-sizing:border-box}
button{font:inherit;margin-top:12px;padding:8px 16px;border:0;border-radius:6px;background:#0b5d5a;color:#fff;cursor:pointer}small{color:#5d6168}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #dedcd5}td,th{padding:7px 10px;border-bottom:1px solid #eceae4;text-align:left;font-size:14px}
.err{background:#fdecea;border:1px solid #f1b5ae;padding:10px 12px;border-radius:6px}a{color:#0b5d5a}</style></head><body><main>
<h1>Milaan: DPR consistency review</h1><p class="s">Give it the DPR as submitted. It finds the schedules, report, estimate and presentation, and lists where they disagree. Nothing leaves this computer.</p>
__MSG__
<form method="post" action="/run" enctype="multipart/form-data"><label for="z">Upload the DPR as a zip file</label><input id="z" type="file" name="zip" accept=".zip">
<small>Sub-folders are fine. Large drawing sets can be left out; they are not read.</small><br><button>Review this DPR</button></form>
<form method="post" action="/run" enctype="multipart/form-data"><label for="f">Or give the path of a folder on this computer</label><input id="f" type="text" name="folder" placeholder="/path/to/DPR folder">
<label for="p" style="margin-top:12px">Compare with an earlier review (optional)</label><input id="p" type="text" name="previous" placeholder="name of an earlier review from the list below">
<br><button>Review this folder</button></form>
<h2 style="font:600 17px Georgia,serif;margin-top:28px">Reviews so far</h2>__RUNS__</main></body></html>"""

def parse_form(content_type, body):
    """multipart/form-data -> {field: (filename or '', bytes)}"""
    msg = BytesParser().parsebytes(b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + body)
    out = {}
    for part in (msg.get_payload() if msg.is_multipart() else []):
        name = part.get_param("name", header="content-disposition")
        if name: out[name] = (part.get_filename() or "", part.get_payload(decode=True) or b"")
    return out

def serve(port, runs, ready=None):
    os.makedirs(runs, exist_ok=True)
    runs = os.path.abspath(runs)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, code, body, ctype="text/html; charset=utf-8", extra=None):
            self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body)))
            for k, v in (extra or {}).items(): self.send_header(k, v)
            self.end_headers(); self.wfile.write(body)
        def _home(self, msg=""):
            rows = ""
            for r in sorted(os.listdir(runs), reverse=True):
                if os.path.exists(os.path.join(runs, r, "review.html")):
                    rows += f"<tr><td>{html.escape(r)}</td><td><a href='/runs/{r}/review.html'>Open review</a></td><td><a href='/runs/{r}/observations.xlsx'>Excel</a></td></tr>"
            table = f"<table><tr><th>Review</th><th></th><th></th></tr>{rows}</table>" if rows else "<p class='s'>None yet.</p>"
            self._send(200, PAGE.replace("__MSG__", msg).replace("__RUNS__", table).encode())
        def do_GET(self):
            path = urllib.parse.unquote(self.path.split("?")[0])
            if path == "/": return self._home()
            m = re.fullmatch(r"/runs/([\w.-]+)/(review\.html|observations\.xlsx|findings\.json)", path)
            if m and os.path.exists(os.path.join(runs, m[1], m[2])):
                with open(os.path.join(runs, m[1], m[2]), "rb") as fh: body = fh.read()
                ctype = {"l": "text/html; charset=utf-8", "x": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "n": "application/json"}[m[2][-1]]
                return self._send(200, body, ctype)
            self._send(404, b"Not found")
        def do_POST(self):
            if self.path != "/run": return self._send(404, b"Not found")
            form = parse_form(self.headers.get("Content-Type", ""), self.rfile.read(int(self.headers.get("Content-Length", "0"))))
            text = lambda k: form.get(k, ("", b""))[1].decode("utf-8", "replace").strip()
            base = time.strftime("review-%Y%m%d-%H%M%S"); name, n = base, 1
            while os.path.exists(os.path.join(runs, name)): n += 1; name = f"{base}-{n}"
            out = os.path.join(runs, name); folder = text("folder")
            fail = lambda t: self._home(f"<div class='err'>{html.escape(t)}</div>")
            if form.get("zip", ("", b""))[0]:
                folder = os.path.join(out, "input"); os.makedirs(folder)
                try:
                    with zipfile.ZipFile(io.BytesIO(form["zip"][1])) as z:
                        for i in z.infolist():
                            dest = os.path.realpath(os.path.join(folder, i.filename))
                            if not dest.startswith(os.path.realpath(folder) + os.sep) or i.is_dir(): continue      # no paths outside the folder
                            os.makedirs(os.path.dirname(dest), exist_ok=True)
                            with z.open(i) as src, open(dest, "wb") as dst: dst.write(src.read())
                except zipfile.BadZipFile: return fail("That file is not a zip archive.")
            elif not folder or not os.path.isdir(folder): return fail("Choose a zip file, or give the path of an existing folder.")
            prev = text("previous"); prev = os.path.join(runs, os.path.basename(prev), "findings.json") if prev else None
            if prev and not os.path.exists(prev): return fail("The earlier review named was not found in the list.")
            log = []
            try: code, _ = review(folder, out, previous=prev, say=log.append)
            except Exception as e: return fail(f"The review stopped with an error: {type(e).__name__}: {e}")
            if code: return fail(" ".join(log) or "No DPR documents were recognised.")
            self._send(303, b"", extra={"Location": f"/runs/{name}/review.html"})

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    if ready: ready(srv)
    print(f"Milaan is running. Open http://127.0.0.1:{port} in a browser. Press Ctrl+C to stop.")
    try: srv.serve_forever()
    except KeyboardInterrupt: print("Stopped.")
    return 0
