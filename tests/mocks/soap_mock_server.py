from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        if "SendMessageRequest" in body:
            payload = "<SendMessageResponse><MessageId>scale-message</MessageId></SendMessageResponse>"
        else:
            payload = "<GetMessageResponse><ProcessingStatus>PROCESSING</ProcessingStatus></GetMessageResponse>"
        data = ("<Envelope><Body>" + payload + "</Body></Envelope>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/xml")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args) -> None:
        pass


HTTPServer(("0.0.0.0", 9999), Handler).serve_forever()
