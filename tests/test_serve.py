import io, json, threading, urllib.request, zipfile
from milaan.serve import serve, parse_form

def test_parse_multipart_form():
    b = "XX"; body = (f"--{b}\r\nContent-Disposition: form-data; name=\"folder\"\r\n\r\n/tmp/dpr\r\n--{b}\r\nContent-Disposition: form-data; name=\"zip\"; filename=\"a.zip\"\r\n"
                      f"Content-Type: application/zip\r\n\r\nPK\r\n--{b}--\r\n").encode()
    f = parse_form(f"multipart/form-data; boundary={b}", body)
    assert f["folder"] == ("", b"/tmp/dpr") and f["zip"] == ("a.zip", b"PK")

def _post(url, fields):
    b = "----milaantest"; body = b""
    for k, (fn, data) in fields.items():
        body += f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"".encode() + (f"; filename=\"{fn}\"".encode() if fn else b"") + b"\r\n\r\n" + data + b"\r\n"
    body += f"--{b}--\r\n".encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    with urllib.request.urlopen(req) as r: return r.status, r.read().decode()

def test_web_page_handles_bad_input_without_crashing(tmp_path):
    box = {}
    t = threading.Thread(target=serve, args=(0, str(tmp_path / "runs")), kwargs={"ready": lambda s: box.setdefault("srv", s)}, daemon=True); t.start()
    while "srv" not in box: pass
    url = f"http://127.0.0.1:{box['srv'].server_address[1]}"
    try:
        with urllib.request.urlopen(url) as r: assert r.status == 200 and "Reviews so far" in r.read().decode()
        assert "Choose a zip file" in _post(url + "/run", {"folder": ("", b"/no/such/folder")})[1]
        assert "not a zip archive" in _post(url + "/run", {"zip": ("x.zip", b"hello")})[1]
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as zz: zz.writestr("../escape.txt", "x"); zz.writestr("notes.txt", "x")
        assert "No DPR documents were recognised" in _post(url + "/run", {"zip": ("dpr.zip", z.getvalue())})[1]
        assert not (tmp_path / "escape.txt").exists() and not (tmp_path / "runs" / "escape.txt").exists()
        try: urllib.request.urlopen(url + "/runs/../../etc/passwd"); assert False
        except urllib.error.HTTPError as e: assert e.code == 404
    finally:
        box["srv"].shutdown()
