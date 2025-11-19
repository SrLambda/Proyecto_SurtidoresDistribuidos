import socket

import json

class SocketServer:
    def __init__(self, host, port, handler):
        self.host = host
        self.port = port
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.handler = handler

    def start(self):
        self.socket.bind((self.host, self.port))
        self.socket.listen()
        print(f"Server listening on {self.host}:{self.port}")
        while True:
            conn, addr = self.socket.accept()
            print(f"Connected by {addr}")
            import threading
            thread = threading.Thread(target=self.handle_client, args=(conn, addr))
            thread.start()

    def handle_client(self, conn, addr):
        with conn:
            while True:
                data = conn.recv(1024)
                if not data:
                    break
                message = json.loads(data.decode('utf-8'))
                print(f"Received from {addr}: {message}")
                response = self.handler(message)
                conn.sendall(json.dumps(response).encode('utf-8'))
        print(f"Connection with {addr} closed")

class SocketClient:
    def __init__(self, host, port):
        self.host = host
        self.port = port
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def connect(self):
        self.socket.connect((self.host, self.port))

    def send_dict(self, data):
        self.socket.sendall(json.dumps(data).encode('utf-8'))
        response = self.socket.recv(1024)
        return json.loads(response.decode('utf-8'))

    def close(self):
        self.socket.close()
