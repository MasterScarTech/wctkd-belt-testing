#!/usr/bin/env python3
"""Serve site/ locally on http://127.0.0.1:8790 (no build step)."""
import http.server, os, socketserver, sys
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'site'))
class H(http.server.SimpleHTTPRequestHandler):
    def end_headers(self): self.send_header('Cache-Control', 'no-store'); super().end_headers()
    def log_message(self, *a): pass
socketserver.TCPServer.allow_reuse_address = True
socketserver.TCPServer(('127.0.0.1', int(sys.argv[1]) if len(sys.argv) > 1 else 8790), H).serve_forever()
