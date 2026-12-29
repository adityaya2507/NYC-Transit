import socket, threading, time
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("127.0.0.1", 5433)); s.listen(64)
held = []
while True:
    c, _ = s.accept(); held.append(c)  # accept and say nothing: a database that connects but never answers
