"""Loopback-only controlled portal for browser tests; never forwards applications."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading


@contextmanager
def portal():
    content=Path(__file__).with_name('mock_form.html').read_bytes()
    class Handler(BaseHTTPRequestHandler):
        submissions=0
        def log_message(self,*args):pass
        def do_GET(self):
            self.send_response(200);self.send_header('Content-Type','text/html');self.end_headers();self.wfile.write(content)
        def do_POST(self):
            if self.path != '/submit':
                self.send_error(404);return
            Handler.submissions+=1
            self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers()
            self.wfile.write(b'{"receipt":"Controlled mock receipt 001"}')
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:yield f'http://127.0.0.1:{server.server_port}',Handler
    finally:server.shutdown();server.server_close();thread.join()
