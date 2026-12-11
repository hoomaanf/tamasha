"""Opening a file while Tamasha is running sends it to the running instance."""
from __future__ import annotations

import json

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket


class SingleInstance(QObject):
    message = pyqtSignal(list)  # list of paths/urls

    def __init__(self, name: str):
        super().__init__()
        self.name = name
        self.server: QLocalServer | None = None

    def try_send(self, paths: list[str]) -> bool:
        sock = QLocalSocket()
        sock.connectToServer(self.name)
        if not sock.waitForConnected(300):
            return False
        sock.write(json.dumps({"paths": paths}).encode("utf-8"))
        sock.waitForBytesWritten(1000)
        sock.disconnectFromServer()
        return True

    def listen(self) -> None:
        QLocalServer.removeServer(self.name)  # clears a stale socket after a crash
        self.server = QLocalServer(self)
        self.server.listen(self.name)
        self.server.newConnection.connect(self._on_connection)

    def _on_connection(self) -> None:
        while self.server and self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            sock.readyRead.connect(lambda s=sock: self._read(s))
            sock.disconnected.connect(sock.deleteLater)

    def _read(self, sock) -> None:
        try:
            data = json.loads(bytes(sock.readAll()).decode("utf-8"))
            self.message.emit(list(data.get("paths", [])))
        except Exception as e:
            print(f"[single-instance] bad message: {e}")
