"""Minimal Cloud Run service: POST /render {handout, brand} -> application/pdf.
Brand photo: pass photo_url; the service downloads it to a temp file (allow-list your storage host)."""
import io, json, os, tempfile, urllib.request
from flask import Flask, request, send_file, abort
from renderer import build

app = Flask(__name__)
ALLOWED_PHOTO_HOSTS = [h for h in os.environ.get('ALLOWED_PHOTO_HOSTS', '').split(',') if h]

@app.post('/render')
def render():
    if request.headers.get('X-Internal-Token') != os.environ.get('INTERNAL_TOKEN'):
        abort(401)
    data = request.get_json(force=True)
    handout, brand = data['handout'], dict(data['brand'])
    with tempfile.TemporaryDirectory() as tmp:
        url = brand.get('photo_url')
        if url and any(url.startswith('https://' + h + '/') for h in ALLOWED_PHOTO_HOSTS):
            p = os.path.join(tmp, 'photo.png'); urllib.request.urlretrieve(url, p); brand['photo_path'] = p
        out = os.path.join(tmp, 'out.pdf')
        pages = build(handout, brand, out)
        buf = io.BytesIO(open(out, 'rb').read())
    resp = send_file(buf, mimetype='application/pdf', download_name=f"{handout['keyword']}.pdf")
    resp.headers['X-Pages'] = str(pages)
    return resp

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)))
