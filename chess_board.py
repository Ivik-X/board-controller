import serial
import time
import re
import threading
from queue import Queue


class SmartChessBoard:
    """
    Дебаунс: новое состояние принимается только если оно
    не менялось DEBOUNCE_FRAMES кадров подряд.

    Состояние запрашивается активно через GET_STATE каждые POLL_INTERVAL секунд,
    т.к. контроллер сам отправляет только при изменениях.
    """

    DEBOUNCE_FRAMES = 15      # 15 одинаковых ответов подряд → принимаем
    POLL_INTERVAL   = 0.08    # Как часто опрашивать контроллер (секунды)
                              # 80мс = ~12.5 опросов в секунду
                              # 15 кадров × 80мс = 1.2с стабильности

    def __init__(self, port, baud_rate=9600):
        self.port = port
        self.baud = baud_rate
        self.ser  = None
        self.is_running = False

        self._stable_state  = "0" * 64   # Принятое стабильное состояние
        self._pending_state = "0" * 64   # Кандидат на принятие
        self._pending_count = 0          # Сколько кадров подряд кандидат не меняется
        self._raw_state     = "0" * 64   # Последний сырой кадр

        self._lock  = threading.Lock()
        self.events = Queue()

        # Лог для окна отладки
        self.comm_log      = []
        self.comm_log_lock = threading.Lock()
        self.max_comm_log  = 500

        # Статистика
        self.stats = {
            "total_raw":     0,
            "state_changes": 0,
            "last_raw_time": 0,
            "poll_count":    0,
        }

        self._reconnect_attempts = 0
        self._max_reconnect      = 5

        self.connect()

    # ─── Подключение ──────────────────────────────────────────────────────────

    def connect(self):
        try:
            self.ser = serial.Serial(self.port, self.baud, timeout=0.1)
            time.sleep(2)
            self.ser.reset_input_buffer()
            self.is_running = True
            self._reconnect_attempts = 0

            # Поток чтения входящих данных
            self._reader_thread_obj = threading.Thread(
                target=self._reader_thread, daemon=True)
            self._reader_thread_obj.start()

            # Поток активного опроса контроллера
            self._poller_thread_obj = threading.Thread(
                target=self._poller_thread, daemon=True)
            self._poller_thread_obj.start()

            self._log("SYS", f"Подключено к {self.port}")
        except serial.SerialException as e:
            self._log("ERR", f"Ошибка подключения: {e}")
            self.ser = None

    def _try_reconnect(self):
        if self._reconnect_attempts >= self._max_reconnect:
            return False
        self._reconnect_attempts += 1
        self._log("SYS", f"Переподключение {self._reconnect_attempts}/{self._max_reconnect}")
        time.sleep(2)
        try:
            if self.ser:
                self.ser.close()
            self.ser = serial.Serial(self.port, self.baud, timeout=0.1)
            time.sleep(2)
            self.ser.reset_input_buffer()
            self._reconnect_attempts = 0
            self._log("SYS", "Переподключение успешно")
            return True
        except serial.SerialException as e:
            self._log("ERR", f"Переподключение не удалось: {e}")
            return False

    def close(self):
        self.is_running = False
        if self.ser and self.ser.is_open:
            self.ser.close()

    # ─── Команды ──────────────────────────────────────────────────────────────

    def send_command(self, command):
        if self.ser and self.ser.is_open:
            try:
                self.ser.write(f"{command}\n".encode("utf-8"))
                # GET_STATE слишком частый — не спамим лог
                if command != "GET_STATE":
                    self._log("TX", command)
            except Exception as e:
                self._log("ERR", f"Ошибка отправки '{command}': {e}")

    def get_latest_state(self):
        with self._lock:
            return self._stable_state

    def get_raw_state(self):
        with self._lock:
            return self._raw_state

    def get_pending_state(self):
        with self._lock:
            return self._pending_state, self._pending_count

    def get_counters(self):
        """Для совместимости с окном отладки."""
        with self._lock:
            result = []
            for i in range(64):
                if self._pending_state[i] != self._stable_state[i]:
                    result.append(self._pending_count)
                else:
                    result.append(0)
            return result

    def set_debounce_frames(self, frames):
        with self._lock:
            self.DEBOUNCE_FRAMES = int(max(3, min(60, frames)))
            self._pending_count = min(self._pending_count, self.DEBOUNCE_FRAMES)
        self._log("SYS", f"DEBOUNCE_FRAMES={self.DEBOUNCE_FRAMES}")

    def wait_for_change(self, timeout=None):
        try:
            return self.events.get(block=True, timeout=timeout)
        except Exception:
            return None

    def force_read_state(self, timeout=0.7):
        """
        Запрашивает у контроллера свежий STATE и возвращает
        последнее стабильное состояние после короткого ожидания.
        """
        if not (self.ser and self.ser.is_open):
            return None
        before = self.get_latest_state()
        self.send_command("FORCE_READ")
        self.send_command("GET_STATE")
        t0 = time.time()
        while time.time() - t0 < timeout:
            now = self.get_latest_state()
            if now != before:
                return now
            time.sleep(0.03)
        return self.get_latest_state()

    # ─── Лог ──────────────────────────────────────────────────────────────────

    def _log(self, direction, message):
        ts = time.strftime("%H:%M:%S") + f".{int(time.time()*1000)%1000:03d}"
        with self.comm_log_lock:
            self.comm_log.append((ts, direction, message))
            if len(self.comm_log) > self.max_comm_log:
                self.comm_log.pop(0)

    def get_comm_log(self):
        with self.comm_log_lock:
            return list(self.comm_log)

    # ─── Дебаунс ──────────────────────────────────────────────────────────────

    def _apply_debounce(self, new_raw):
        """
        Простой дебаунс по N одинаковым кадрам подряд.
        Возвращает True если стабильное состояние изменилось.
        """
        with self._lock:
            self._raw_state = new_raw
            self.stats["total_raw"] += 1
            self.stats["last_raw_time"] = time.time()

            if new_raw == self._pending_state:
                # Кандидат не изменился — увеличиваем счётчик
                self._pending_count += 1
            else:
                # Новый кандидат — начинаем счёт заново
                self._pending_state = new_raw
                self._pending_count = 1

            # Достигли порога и состояние действительно изменилось
            if (self._pending_count >= self.DEBOUNCE_FRAMES
                    and self._pending_state != self._stable_state):
                self._stable_state = self._pending_state
                self.stats["state_changes"] += 1
                self._log("DBG",
                    f"ПРИНЯТО: фигур={self._stable_state.count('1')} "
                    f"(счётчик={self._pending_count})")
                return True

            return False

    # ─── Поток активного опроса ───────────────────────────────────────────────

    def _poller_thread(self):
        """
        Периодически запрашивает GET_STATE у контроллера.
        Контроллер сам шлёт CHANGE только при изменениях,
        поэтому без опроса мы бы не знали текущего состояния.
        """
        # Небольшая начальная задержка чтобы reader_thread успел запуститься
        time.sleep(0.5)

        while self.is_running:
            if self.ser and self.ser.is_open:
                try:
                    self.ser.write(b"GET_STATE\n")
                    self.stats["poll_count"] += 1
                except Exception as e:
                    self._log("ERR", f"Ошибка опроса: {e}")

            time.sleep(self.POLL_INTERVAL)

    # ─── Поток чтения ─────────────────────────────────────────────────────────

    def _reader_thread(self):
        """Читает все входящие сообщения от контроллера."""
        buffer = ""
        while self.is_running:
            try:
                if not self.ser or not self.ser.is_open:
                    if not self._try_reconnect():
                        time.sleep(5)
                    continue

                if self.ser.in_waiting > 0:
                    data = self.ser.read(
                        self.ser.in_waiting).decode("utf-8", errors="ignore")
                    buffer += data

                    while "</>" in buffer:
                        start = buffer.find("<")
                        end   = buffer.find("</>")
                        if 0 <= start < end:
                            self._parse_message(buffer[start:end + 3])
                            buffer = buffer[end + 3:]
                        else:
                            next_open = buffer.find("<", 1)
                            buffer = buffer[next_open:] if next_open > 0 else ""
                            break

            except serial.SerialException as e:
                self._log("ERR", f"Потеря связи: {e}")
                self.ser = None
            except Exception as e:
                self._log("ERR", f"Ошибка потока: {e}")

            time.sleep(0.002)

    def _parse_message(self, raw_msg):
        match = re.search(r"<(\w+)>(.*?)</", raw_msg)
        if not match:
            return
        tag  = match.group(1)
        data = match.group(2)

        # Логируем (STATE очень частый — только в отладку без засорения)
        if tag == "STATE":
            # Пишем в лог только если состояние отличается от последнего сырого
            with self._lock:
                last_raw = self._raw_state
            if data != last_raw:
                self._log("RX", f"<STATE> ones={data.count('1')}")
        elif tag == "CHANGE":
            parts = data.split("|")
            if len(parts) == 2:
                diff = sum(1 for a, b in zip(parts[0], parts[1]) if a != b)
                self._log("RX",
                    f"<CHANGE> diff={diff} "
                    f"{parts[0].count('1')}->{parts[1].count('1')}")
        elif tag == "INIT":
            self._log("RX", "<INIT> OK")
        elif tag in ("PONG","CLEARED","AUTO","PIXEL_SET","XY_SET",
                     "ALL_SET","FILLED","BRIGHTNESS","CONFIG"):
            self._log("RX", f"<{tag}> {data[:20]}")
        elif tag in ("BTN_PRESS","BTN_RELEASE"):
            self._log("RX", f"<{tag}> {data}")
        else:
            self._log("RX", f"<{tag}> {data[:20]}")

        # Извлекаем состояние матрицы
        new_state = None
        if tag == "STATE":
            new_state = data
        elif tag == "CHANGE":
            parts = data.split("|")
            if len(parts) == 2:
                new_state = parts[1]

        if (new_state
                and len(new_state) == 64
                and all(c in "01" for c in new_state)):
            changed = self._apply_debounce(new_state)
            if changed:
                with self._lock:
                    stable = self._stable_state
                self.events.put(stable)

    # ─── LED ──────────────────────────────────────────────────────────────────

    def set_pixel_index(self, index, r, g, b):
        self.send_command(f"SET_PIXEL:{index},{r},{g},{b}")

    def set_pixel_xy(self, x, y, r, g, b):
        self.send_command(f"SET_XY:{x},{y},{r},{g},{b}")

    def set_all(self, r, g, b):
        self.send_command(f"SET_ALL:{r},{g},{b}")

    def clear_leds(self):
        self.send_command("CLEAR")

    def highlight_cells(self, cells, r, g, b):
        for cell in cells:
            idx = (cell[0]*8+cell[1]
                   if isinstance(cell, (list, tuple)) else cell)
            self.set_pixel_index(idx, r, g, b)

    def flash_all(self, r, g, b, times=3, interval=0.3):
        for _ in range(times):
            self.set_all(r, g, b)
            time.sleep(interval)
            self.clear_leds()
            time.sleep(interval)
