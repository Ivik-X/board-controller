import tkinter as tk
from tkinter import ttk, scrolledtext
import serial
import serial.tools.list_ports
import time
import threading
import queue

class ChessBoardSimulator:
    def __init__(self, root):
        self.root = root
        self.root.title("Chess Board Simulator (Color Control)")
        
        # --- Настройки матрицы ---
        self.rows = 8
        self.cols = 8
        self.matrix_state = ['0'] * 64 
        self.prev_matrix_state = "".join(self.matrix_state)
        
        # Визуальные настройки
        self.led_colors = ["#333333"] * 64
        self.default_colors = []           
        self.piece_colors = ["#2e7d32"] * 64 
        
        # Текущий цвет для "клика" мышкой (по умолчанию зеленый)
        self.brush_color = tk.StringVar(value="#2e7d32")
        
        # Логика
        self.ser = None
        self.auto_report = True
        self.button_pressed_time = 0
        self.is_button_pressed = False
        
        # Очереди и потоки
        self.serial_queue = queue.Queue()
        self.stop_event = threading.Event()
        self.serial_thread = None
        
        self.create_gui()
        self.process_queue()

    def create_gui(self):
        main_frame = ttk.Frame(self.root, padding="5")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # === ЛЕВАЯ ЧАСТЬ: ДОСКА ===
        left_panel = ttk.Frame(main_frame)
        left_panel.pack(side=tk.LEFT, padx=5)
        
        board_frame = ttk.Frame(left_panel)
        board_frame.pack()

        self.cells = []
        for r in range(self.rows):
            for c in range(self.cols):
                idx = r * self.cols + c
                is_white = (r + c) % 2 == 0
                base_color = "#F0D9B5" if is_white else "#B58863"
                self.default_colors.append(base_color)
                
                cell = tk.Canvas(board_frame, width=40, height=40, bg=base_color, highlightthickness=1, highlightbackground="#444")
                cell.grid(row=r, column=c)
                
                # ЛЕВЫЙ КЛИК - Вкл/Выкл сенсор
                cell.bind("<Button-1>", lambda event, i=idx: self.toggle_sensor(i))
                # ПРАВЫЙ КЛИК - Сменить цвет фигуры (только визуально)
                cell.bind("<Button-3>", lambda event, i=idx: self.cycle_piece_color(i))
                
                piece = cell.create_oval(6, 6, 34, 34, fill="#2e7d32", state=tk.HIDDEN, outline="black", width=2)
                self.cells.append({'canvas': cell, 'piece': piece, 'idx': idx})

        # Инструменты: Выбор цвета кисти
        brush_frame = ttk.LabelFrame(left_panel, text="Цвет новой фигуры (ЛКМ)")
        brush_frame.pack(fill=tk.X, pady=5)
        
        # Радиокнопки для выбора цвета
        ttk.Radiobutton(brush_frame, text="Зеленый (Тест)", variable=self.brush_color, value="#2e7d32").pack(side=tk.LEFT, padx=5)
        ttk.Radiobutton(brush_frame, text="Белый (Игрок)", variable=self.brush_color, value="#f0f0f0").pack(side=tk.LEFT, padx=5)
        ttk.Radiobutton(brush_frame, text="Черный (Враг)", variable=self.brush_color, value="#424242").pack(side=tk.LEFT, padx=5)

        # Инструменты: Кнопки расстановки
        tools_frame = ttk.LabelFrame(left_panel, text="Быстрая расстановка")
        tools_frame.pack(fill=tk.X, pady=5)
        
        ttk.Button(tools_frame, text="Очистить", command=self.clear_pieces).grid(row=0, column=0, sticky="ew", padx=2, pady=2)
        ttk.Button(tools_frame, text="Шахматы", command=self.set_chess_pieces).grid(row=0, column=1, sticky="ew", padx=2, pady=2)
        ttk.Button(tools_frame, text="Шашки", command=self.set_checkers_pieces).grid(row=0, column=2, sticky="ew", padx=2, pady=2)
        
        tools_frame.columnconfigure(0, weight=1)
        tools_frame.columnconfigure(1, weight=1)
        tools_frame.columnconfigure(2, weight=1)

        # === ПРАВАЯ ЧАСТЬ: НАСТРОЙКИ ===
        right_panel = ttk.Frame(main_frame)
        right_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=5)

        # Порт
        conn_frame = ttk.LabelFrame(right_panel, text="Connection")
        conn_frame.pack(fill=tk.X, pady=5)
        self.port_combo = ttk.Combobox(conn_frame, values=self.get_ports())
        self.port_combo.pack(side=tk.LEFT, padx=5, expand=True, fill=tk.X)
        self.port_combo.bind("<Button-1>", self.refresh_ports)
        self.btn_connect = ttk.Button(conn_frame, text="Открыть", command=self.toggle_serial)
        self.btn_connect.pack(side=tk.RIGHT, padx=5)

        # Reset
        reset_frame = ttk.Frame(right_panel)
        reset_frame.pack(fill=tk.X, pady=2)
        ttk.Button(reset_frame, text="REBOOT (Arduino Reset)", command=self.simulate_arduino_reset).pack(fill=tk.X)

        # Кнопка
        btn_frame = ttk.LabelFrame(right_panel, text="Button (Pin 13)")
        btn_frame.pack(fill=tk.X, pady=5)
        self.sim_button = tk.Button(btn_frame, text="HOLD BUTTON", bg="#ddd")
        self.sim_button.pack(fill=tk.X, padx=5, pady=5)
        self.sim_button.bind("<ButtonPress-1>", self.on_phys_btn_down)
        self.sim_button.bind("<ButtonRelease-1>", self.on_phys_btn_up)

        # Лог
        log_frame = ttk.LabelFrame(right_panel, text="Serial Log")
        log_frame.pack(fill=tk.BOTH, expand=True)
        self.log_text = scrolledtext.ScrolledText(log_frame, height=10, width=30, state='disabled', font=("Consolas", 8), bg="black", fg="white")
        self.log_text.pack(fill=tk.BOTH, expand=True)

    # --- ЛОГИКА СИМУЛЯЦИИ ---

    def simulate_arduino_reset(self):
        if self.ser and self.ser.is_open:
            self.log("--- ARDUINO RESET ---", "SYS")
            self.send_packet("INIT", "OK")
            self.root.after(100, self._send_initial_state)
        else:
            self.log("Connect port first!", "SYS")

    def _send_initial_state(self):
        self.prev_matrix_state = "".join(self.matrix_state)
        self.send_packet("STATE", self.prev_matrix_state)

    def toggle_sensor(self, idx):
        """ЛКМ: Вкл/Выкл сенсор"""
        current = self.matrix_state[idx]
        new_val = '1' if current == '0' else '0'
        self.matrix_state[idx] = new_val
        
        # Если ставим фигуру - берем цвет из выбранного RadioButton
        if new_val == '1':
            self.piece_colors[idx] = self.brush_color.get()
            
        self.refresh_gui_pieces()
        if self.auto_report and self.ser and self.ser.is_open:
            self._send_change()

    def cycle_piece_color(self, idx):
        """ПКМ: Сменить цвет существующей фигуры (визуально)"""
        if self.matrix_state[idx] == '0':
            return # Нет фигуры - нечего менять
            
        current_color = self.piece_colors[idx]
        # Цикл: Зеленый -> Белый -> Черный -> Зеленый
        if current_color == "#2e7d32": new_color = "#f0f0f0" # Green -> White
        elif current_color == "#f0f0f0": new_color = "#424242" # White -> Black
        else: new_color = "#2e7d32" # Black -> Green
        
        self.piece_colors[idx] = new_color
        self.refresh_gui_pieces()
        # Данные в порт не шлем, т.к. состояние сенсора (1) не изменилось

    def _send_change(self):
        current_str = "".join(self.matrix_state)
        if current_str != self.prev_matrix_state:
            data = f"{self.prev_matrix_state}|{current_str}"
            self.send_packet("CHANGE", data)
            self.prev_matrix_state = current_str

    # --- ЛОГИКА РАССТАНОВКИ ФИГУР ---

    def refresh_gui_pieces(self):
        for idx in range(64):
            # 1. Видимость
            state = tk.NORMAL if self.matrix_state[idx] == '1' else tk.HIDDEN
            # 2. Цвет
            color = self.piece_colors[idx]
            self.cells[idx]['canvas'].itemconfigure(self.cells[idx]['piece'], state=state, fill=color)

    def clear_pieces(self):
        self.matrix_state = ['0'] * 64
        self.refresh_gui_pieces()
        if self.auto_report and self.ser: self._send_change()

    def set_chess_pieces(self):
        self.matrix_state = ['0'] * 64
        self.piece_colors = ["#2e7d32"] * 64 # Все зеленые
        for r in [0, 1, 6, 7]:
            for c in range(8): 
                self.matrix_state[r*8+c] = '1'
        self.refresh_gui_pieces()
        if self.auto_report and self.ser: self._send_change()

    def set_checkers_pieces(self):
        self.matrix_state = ['0'] * 64
        
        # Автоматически выбираем "Белый" как активную кисть, раз мы играем за белых
        self.brush_color.set("#f0f0f0") 
        
        for r in range(3):
            for c in range(8):
                if (r + c) % 2 != 0:
                    idx = r * 8 + c
                    self.matrix_state[idx] = '1'
                    self.piece_colors[idx] = "#424242" # Черный
        
        for r in range(5, 8):
            for c in range(8):
                if (r + c) % 2 != 0:
                    idx = r * 8 + c
                    self.matrix_state[idx] = '1'
                    self.piece_colors[idx] = "#f0f0f0" # Белый

        self.refresh_gui_pieces()
        if self.auto_report and self.ser: self._send_change()

    # --- SERIAL CORE ---

    def get_ports(self):
        return [p.device for p in serial.tools.list_ports.comports()]

    def refresh_ports(self, event=None):
        self.port_combo['values'] = self.get_ports()

    def toggle_serial(self):
        if self.ser and self.ser.is_open:
            self.stop_event.set()
            if self.ser:
                try: self.ser.close() 
                except: pass
            self.btn_connect.config(text="Открыть")
            self.log("Port Closed", "SYS")
        else:
            port = self.port_combo.get()
            if not port: return
            self.stop_event.clear()
            threading.Thread(target=self.serial_worker, args=(port,), daemon=True).start()

    def serial_worker(self, port):
        try:
            self.ser = serial.Serial(port, 9600, timeout=0.1, write_timeout=0, rtscts=False, dsrdtr=False)
            self.serial_queue.put(("UI_CONNECTED", True))
            self.serial_queue.put(("SYS", f"Connected to {port}"))
            
            self.safe_write("<INIT>OK</>")
            time.sleep(0.1) 
            self.safe_write(f"<STATE>{''.join(self.matrix_state)}</>")
            
            while not self.stop_event.is_set() and self.ser.is_open:
                try:
                    if self.ser.in_waiting > 0:
                        line = self.ser.readline()
                        try:
                            line_str = line.decode('utf-8').strip()
                            if line_str: self.serial_queue.put(("RX", line_str))
                        except: pass
                    else: time.sleep(0.01)
                except Exception as e:
                    self.serial_queue.put(("SYS", f"Read Error: {e}"))
                    break
        except Exception as e:
            self.serial_queue.put(("SYS", f"Connection Error: {e}"))
            self.serial_queue.put(("UI_CONNECTED", False))

    def safe_write(self, data):
        if self.ser and self.ser.is_open:
            try:
                msg = f"{data}\r\n".encode('utf-8')
                self.ser.write(msg)
                self.serial_queue.put(("TX", data))
            except: pass

    def send_packet(self, type_str, data_str):
        self.safe_write(f"<{type_str}>{data_str}</>")

    def process_queue(self):
        count = 0
        while not self.serial_queue.empty() and count < 20:
            msg_type, content = self.serial_queue.get()
            if msg_type == "RX":
                self.log(content, "RX")
                self.process_incoming_command(content)
            elif msg_type == "TX": self.log(content, "TX")
            elif msg_type == "SYS": self.log(content, "SYS")
            elif msg_type == "UI_CONNECTED":
                if content: self.btn_connect.config(text="Закрыть")
                else: self.btn_connect.config(text="Открыть")
            count += 1
        self.root.after(20, self.process_queue)

    def log(self, msg, tag):
        self.log_text.config(state='normal')
        self.log_text.insert(tk.END, f"{tag}: {msg}\n", tag)
        if tag == "RX": self.log_text.tag_config(tag, foreground="#00ff00")
        elif tag == "TX": self.log_text.tag_config(tag, foreground="#00ccff")
        else: self.log_text.tag_config(tag, foreground="#888")
        self.log_text.see(tk.END)
        self.log_text.config(state='disabled')

    def on_phys_btn_down(self, event):
        if not self.is_button_pressed:
            self.is_button_pressed = True
            self.button_pressed_time = int(time.time() * 1000)
            if self.auto_report: self.send_packet("BTN_PRESS", "1")

    def on_phys_btn_up(self, event):
        if self.is_button_pressed:
            duration = int(time.time() * 1000) - self.button_pressed_time
            self.is_button_pressed = False
            if self.auto_report: self.send_packet("BTN_RELEASE", str(duration))

    def set_led(self, idx, r, g, b):
        if 0 <= idx < 64:
            if r==0 and g==0 and b==0: color = self.default_colors[idx]
            else: color = f"#{r:02x}{g:02x}{b:02x}"
            self.cells[idx]['canvas'].config(bg=color)

    def process_incoming_command(self, data):
        data = data.strip()
        if data == "GET_STATE": self.send_packet("STATE", "".join(self.matrix_state))
        elif data == "PING": self.send_packet("PONG", "OK")
        elif data == "GET_CONFIG": self.send_packet("CONFIG", f"8,8,{self.rows},100,{self.rows*self.cols}")
        elif data == "AUTO_ON": 
            self.auto_report = True
            self.send_packet("AUTO", "ON")
        elif data == "AUTO_OFF": 
            self.auto_report = False
            self.send_packet("AUTO", "OFF")
        elif data == "FORCE_READ":
            curr = "".join(self.matrix_state)
            self.send_packet("STATE", curr)
            self.prev_matrix_state = curr
        elif data == "GET_BUTTON": self.send_packet("BUTTON", "1" if self.is_button_pressed else "0")
        elif data.startswith("SET_PIXEL:"):
            try:
                parts = data.split(":")[1].split(",")
                self.set_led(int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3]))
                self.send_packet("PIXEL_SET", parts[0])
            except: pass
        elif data.startswith("SET_ALL:"):
            try:
                parts = data.split(":")[1].split(",")
                r,g,b = int(parts[0]), int(parts[1]), int(parts[2])
                for i in range(64): self.set_led(i, r, g, b)
                self.send_packet("ALL_SET", "OK")
            except: pass
        elif data == "CLEAR":
            for i in range(64): self.set_led(i, 0, 0, 0)
            self.send_packet("CLEARED", "OK")
        elif data.startswith("SET_XY:"):
             try:
                parts = data.split(":")[1].split(",")
                x, y = int(parts[0]), int(parts[1])
                r, g, b = int(parts[2]), int(parts[3]), int(parts[4])
                idx = y * 8 + x
                self.set_led(idx, r, g, b)
                self.send_packet("XY_SET", f"{x},{y}")
             except: pass

if __name__ == "__main__":
    root = tk.Tk()
    app = ChessBoardSimulator(root)
    root.mainloop()