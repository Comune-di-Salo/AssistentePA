import json, urllib.request, zipfile, io, sys
from pathlib import Path
import pymupdf
BASE='http://127.0.0.1:8765'
DEMO=Path(__file__).resolve().parents[1]/'tests'/'fixtures'/'ESEMPIO_15_PAGINE_SENZA_DATI.pdf'
def request(path, data=None, contenttype='application/json', filename=''):
 headers={'Content-Type':contenttype}
 if filename: headers['X-Pdf-Name']=filename
 r=urllib.request.urlopen(urllib.request.Request(BASE+path,data=data,headers=headers,method='POST' if data is not None else 'GET'),timeout=100)
 return r.read(),r.headers
raw=DEMO.read_bytes()
x,_=request('/api/upload',raw,'application/pdf','Demo_15p.pdf')
print('UPLOAD',x)
analysis,_=request('/api/analyze',json.dumps({'mode':'moduli'}).encode())
parsed=json.loads(analysis)
groups=parsed['segments']
print('ANALYZE',[(x['label'],x['start'],x['end']) for x in groups]);assert len(groups)==5
assert [(x['start'],x['end']) for x in groups]==[(1,2),(3,3),(4,9),(10,13),(14,15)]
img,h=request('/api/page/3');assert img[:8]==b'\x89PNG\r\n\x1a\n';print('PAGE PNG',len(img))
content,_=request('/api/export',json.dumps({'groups':groups,'csv':True}).encode())
with zipfile.ZipFile(io.BytesIO(content)) as z:
 names=z.namelist();print('EXPORTED',names)
 assert len(names)==6
 with pymupdf.open(stream=z.read(names[0]),filetype='pdf') as d:
  assert d.page_count==2
assert len(content)>500_000
print('ALL API TESTS PASSED')
