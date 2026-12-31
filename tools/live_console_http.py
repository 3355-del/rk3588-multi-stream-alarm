"""HTTP routes and response headers for the live console."""
from http.server import BaseHTTPRequestHandler
import ipaddress
import json
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs, urlsplit

ASSETS = Path(__file__).with_name('live_console')


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass

    def send(self, status, data, kind='application/json; charset=utf-8'):
        if not isinstance(data,bytes): data = json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status)
        for key,value in [('Content-Type',kind),('Content-Length',str(len(data))),('Cache-Control','no-store'),
                          ('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY'),
                          ('Content-Security-Policy',"default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'")]:
            self.send_header(key,value)
        self.end_headers()
        try: self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError): pass

    def valid_host(self):
        try:
            hostname=urlsplit('http://'+self.headers.get('Host','')).hostname
            if hostname != 'localhost': ipaddress.ip_address(hostname)
            return True
        except (ValueError,TypeError): return False

    def do_GET(self):
        if not self.valid_host(): self.send(403,{'error':'请使用 localhost 或 IP 地址访问'}); return
        target = urlsplit(self.path)
        controller = self.server.controller
        try:
            if target.path in ('/','/app.js','/app.css'):
                name = 'index.html' if target.path == '/' else target.path[1:]
                kind = {'index.html':'text/html; charset=utf-8','app.js':'text/javascript; charset=utf-8','app.css':'text/css; charset=utf-8'}[name]
                self.send(200,(ASSETS/name).read_bytes(),kind)
            elif target.path == '/api/config': self.send(200,controller.config_response())
            elif target.path == '/api/status':
                stream = parse_qs(target.query, keep_blank_values=True).get('alarm_stream')
                self.send(200,controller.status(int(stream[0]) if stream else None))
            elif target.path == '/api/frame': self.send(200,controller.frame(int(parse_qs(target.query).get('stream',['0'])[0])))
            elif target.path == '/api/shot': self.send(200,controller.shot(parse_qs(target.query).get('event',[''])[0]),'image/png')
            else: self.send(404,{'error':'路径不存在'})
        except (ValueError,OSError,KeyError,sqlite3.Error) as error: self.send(409,{'error':str(error)})

    def do_POST(self):
        controller = self.server.controller
        origin = self.headers.get('Origin')
        if (not self.valid_host() or self.headers.get('X-Editor-Token') != controller.token
                or (origin and urlsplit(origin).netloc != self.headers.get('Host'))):
            self.send(403,{'error':'请在本服务页面操作，拒绝跨站请求'}); return
        try:
            size = int(self.headers.get('Content-Length','0'))
            if not 0 < size <= 1024*1024: raise ValueError('请求体大小无效')
            body = json.loads(self.rfile.read(size))
            if not isinstance(body,dict): raise ValueError('请求格式错误')
            if self.path == '/api/start': result = controller.start(body.get('mode'))
            elif self.path == '/api/stop': result = controller.stop()
            elif self.path == '/api/save': result = controller.save(body)
            else: self.send(404,{'error':'路径不存在'}); return
            self.send(200,result)
        except (ValueError,OSError,KeyError,TypeError) as error: self.send(409,{'error':str(error)})
