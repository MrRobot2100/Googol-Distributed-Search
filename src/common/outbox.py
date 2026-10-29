
import threading
import time
from collections import deque

import grpc

RETRY_MIN = 0.5  # 1.ª espera antes de reenviar
RETRY_MAX = 5    # espera máxima entre reenvios


# ---- Elemento A: outbox (multicast fiável) ----
class Outbox:
    # fichas por entregar

    def __init__(self, barrel_id, stub):
        # cria pasta e thread
        self.barrel_id = barrel_id
        self.stub = stub
        self.pending = deque()
        self.lock = threading.Lock()
        threading.Thread(target=self._resend_loop, daemon=True).start()

    def add(self, update):
        # guarda uma ficha
        with self.lock:
            self.pending.append(update)

    def _resend_loop(self):
        # reenvia até ao ACK
        delay = RETRY_MIN
        while True:
            with self.lock:
                update = self.pending[0] if self.pending else None  # espreita a 1.ª, sem a tirar
            if update is None:  # nada por entregar
                time.sleep(RETRY_MIN)
                continue
            try:
                self.stub.Apply(update, timeout=5)
                with self.lock:
                    self.pending.popleft()  # recibo recebido: sai da pasta
                print(f"  outbox {self.barrel_id}: entregue #{update.id.seq}")
                delay = RETRY_MIN
            except grpc.RpcError:
                time.sleep(delay)
                delay = min(delay * 2, RETRY_MAX)  # 0,5 → 1 → 2 → 4 → 5 → 5...
