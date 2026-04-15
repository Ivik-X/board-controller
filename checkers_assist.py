"""
Режим помощи слабовидящим для игры в шашки
Подсвечивает возможные ходы, рубки и сигнализирует о неправильных ходах
"""

import sys
import time
from chess_board import SmartChessBoard

# Цвета для подсветки
COLOR_POSSIBLE_MOVE = (0, 50, 0)      # Зеленый - обычный ход
COLOR_CAPTURE_MOVE = (50, 20, 0)      # Оранжевый - рубка
COLOR_SELECTED = (0, 0, 50)           # Синий - выбранная фигура
COLOR_ERROR = (50, 0, 0)              # Красный - ошибка
COLOR_OFF = (0, 0, 0)                 # Выключено

class CheckersGame:
    def __init__(self, board):
        self.board = board
        self.current_player = 1  # 1 = белые (внизу), 2 = черные (вверху)
        self.game_state = self.parse_board_state(board.get_latest_state())
        self.selected_pos = None
        self.possible_moves = []
        self.last_state_string = board.get_latest_state()
        self.waiting_for_placement = False
        self.picked_from = None
        
    def parse_board_state(self, state_string):
        """Преобразует строку состояния в игровую доску"""
        # state_string - это строка из 64 символов '0' и '1'
        # '1' = есть фигура, '0' = нет фигуры
        
        # Создаем игровую доску
        # 0 = пусто, 1 = белая шашка, 2 = черная шашка
        # 3 = белая дамка, 4 = черная дамка
        board = []
        for i in range(64):
            has_piece = (state_string[i] == '1')
            if has_piece:
                y = i // 8
                x = i % 8
                # Белые стартуют на строках 5-7 (снизу)
                # Черные стартуют на строках 0-2 (сверху)
                if y <= 2:
                    board.append(2)  # Черная шашка
                elif y >= 5:
                    board.append(1)  # Белая шашка
                else:
                    board.append(0)  # Это не должно быть в начале игры
            else:
                board.append(0)
        
        return board
    
    def update_from_sensors(self, new_state_string):
        """Обновляет состояние на основе данных с датчиков"""
        old_pieces = sum(1 for c in self.last_state_string if c == '1')
        new_pieces = sum(1 for c in new_state_string if c == '1')
        
        if new_pieces < old_pieces:
            # Фигура поднята
            self.on_piece_lifted(new_state_string)
        elif new_pieces > old_pieces and self.waiting_for_placement:
            # Фигура поставлена
            self.on_piece_placed(new_state_string)
        
        self.last_state_string = new_state_string
    
    def on_piece_lifted(self, new_state_string):
        """Обработка поднятия фигуры"""
        # Находим позицию, откуда подняли
        for i in range(64):
            if self.last_state_string[i] == '1' and new_state_string[i] == '0':
                y, x = i // 8, i % 8
                piece = self.game_state[i]
                
                # Проверяем, что это фигура текущего игрока
                if (self.current_player == 1 and piece in [1, 3]) or \
                   (self.current_player == 2 and piece in [2, 4]):
                    self.selected_pos = (x, y)
                    self.picked_from = i
                    self.possible_moves = self.get_possible_moves(x, y, piece)
                    self.highlight_moves(x, y, self.possible_moves)
                    self.waiting_for_placement = True
                    print(f"{'Белые' if self.current_player == 1 else 'Черные'} подняли фигуру с ({x}, {y})")
                else:
                    # Подняли чужую фигуру
                    self.show_error("Это не ваша фигура!")
                break
    
    def on_piece_placed(self, new_state_string):
        """Обработка постановки фигуры"""
        if not self.waiting_for_placement or self.picked_from is None:
            return
        
        # Находим позицию, куда поставили
        placed_at = None
        for i in range(64):
            if self.last_state_string[i] == '0' and new_state_string[i] == '1':
                placed_at = i
                break
        
        if placed_at is None:
            return
        
        to_y, to_x = placed_at // 8, placed_at % 8
        from_y, from_x = self.picked_from // 8, self.picked_from % 8
        
        # Проверяем, есть ли этот ход в возможных
        move_valid = False
        is_capture = False
        captured_pos = None
        
        for move in self.possible_moves:
            if move['to'] == (to_x, to_y):
                move_valid = True
                is_capture = move['is_capture']
                if is_capture:
                    captured_pos = move['captured']
                break
        
        if move_valid:
            # Ход правильный
            print(f"Ход выполнен: ({from_x}, {from_y}) -> ({to_x}, {to_y})")
            
            # Обновляем игровое состояние
            piece = self.game_state[self.picked_from]
            self.game_state[self.picked_from] = 0
            
            # Проверяем превращение в дамку
            if piece == 1 and to_y == 0:  # Белая шашка дошла до верха
                piece = 3
                print("Белая шашка превратилась в дамку!")
            elif piece == 2 and to_y == 7:  # Черная шашка дошла до низа
                piece = 4
                print("Черная шашка превратилась в дамку!")
            
            self.game_state[placed_at] = piece
            
            # Если была рубка, удаляем срубленную фигуру
            if is_capture and captured_pos:
                cap_x, cap_y = captured_pos
                cap_idx = cap_y * 8 + cap_x
                self.game_state[cap_idx] = 0
                print(f"Срублена фигура на ({cap_x}, {cap_y})")
            
            # Очищаем подсветку
            self.board.clear_leds()
            
            # Смена хода
            self.current_player = 3 - self.current_player  # 1->2, 2->1
            print(f"\n--- Ход {'белых' if self.current_player == 1 else 'черных'} ---\n")
            
        else:
            # Неправильный ход
            self.show_error("Неправильный ход!")
            print(f"Попытка неправильного хода: ({from_x}, {from_y}) -> ({to_x}, {to_y})")
        
        # Сброс состояния
        self.waiting_for_placement = False
        self.selected_pos = None
        self.picked_from = None
        self.possible_moves = []
    
    def get_possible_moves(self, x, y, piece):
        """Получить список возможных ходов для фигуры"""
        moves = []
        
        # Проверяем обязательные рубки
        captures = self.get_capture_moves(x, y, piece)
        if captures:
            return captures  # Если есть рубка, её нужно делать
        
        # Обычные ходы
        if piece == 1:  # Белая шашка
            moves.extend(self.get_simple_moves(x, y, [-1]))  # Вверх
        elif piece == 2:  # Черная шашка
            moves.extend(self.get_simple_moves(x, y, [1]))   # Вниз
        elif piece in [3, 4]:  # Дамка
            moves.extend(self.get_simple_moves(x, y, [-1, 1]))  # Во все стороны
        
        return moves
    
    def get_simple_moves(self, x, y, directions):
        """Получить простые ходы (без рубки)"""
        moves = []
        for dy in directions:
            for dx in [-1, 1]:
                new_x, new_y = x + dx, y + dy
                if 0 <= new_x < 8 and 0 <= new_y < 8:
                    idx = new_y * 8 + new_x
                    if self.game_state[idx] == 0:  # Клетка пуста
                        moves.append({
                            'to': (new_x, new_y),
                            'is_capture': False,
                            'captured': None
                        })
        return moves
    
    def get_capture_moves(self, x, y, piece):
        """Получить ходы с рубкой"""
        captures = []
        
        # Определяем направления
        if piece == 1:  # Белая шашка
            directions = [(-1, -1), (1, -1)]  # Вверх-влево, вверх-вправо
        elif piece == 2:  # Черная шашка
            directions = [(-1, 1), (1, 1)]    # Вниз-влево, вниз-вправо
        else:  # Дамка
            directions = [(-1, -1), (1, -1), (-1, 1), (1, 1)]  # Все диагонали
        
        for dx, dy in directions:
            # Позиция врага
            enemy_x, enemy_y = x + dx, y + dy
            # Позиция за врагом
            land_x, land_y = x + dx * 2, y + dy * 2
            
            if 0 <= enemy_x < 8 and 0 <= enemy_y < 8 and \
               0 <= land_x < 8 and 0 <= land_y < 8:
                
                enemy_idx = enemy_y * 8 + enemy_x
                land_idx = land_y * 8 + land_x
                enemy_piece = self.game_state[enemy_idx]
                
                # Проверяем, что на позиции врага есть вражеская фигура
                # и клетка за ним пуста
                if self.is_enemy(piece, enemy_piece) and self.game_state[land_idx] == 0:
                    captures.append({
                        'to': (land_x, land_y),
                        'is_capture': True,
                        'captured': (enemy_x, enemy_y)
                    })
        
        return captures
    
    def is_enemy(self, piece1, piece2):
        """Проверяет, являются ли фигуры врагами"""
        if piece2 == 0:
            return False
        white_pieces = [1, 3]
        black_pieces = [2, 4]
        
        if piece1 in white_pieces and piece2 in black_pieces:
            return True
        if piece1 in black_pieces and piece2 in white_pieces:
            return True
        return False
    
    def highlight_moves(self, from_x, from_y, moves):
        """Подсветить возможные ходы"""
        # Подсвечиваем выбранную фигуру
        self.board.set_pixel_xy(from_x, from_y, *COLOR_SELECTED)
        
        # Подсвечиваем возможные ходы
        for move in moves:
            to_x, to_y = move['to']
            if move['is_capture']:
                # Оранжевый для рубки
                self.board.set_pixel_xy(to_x, to_y, *COLOR_CAPTURE_MOVE)
                # Также подсвечиваем срубаемую фигуру красным
                if move['captured']:
                    cap_x, cap_y = move['captured']
                    self.board.set_pixel_xy(cap_x, cap_y, 30, 0, 0)
            else:
                # Зеленый для обычного хода
                self.board.set_pixel_xy(to_x, to_y, *COLOR_POSSIBLE_MOVE)
    
    def show_error(self, message):
        """Показать ошибку - залить доску красным"""
        print(f"⚠️  {message}")
        
        # Заливаем всю доску красным
        for i in range(64):
            self.board.set_pixel_index(i, *COLOR_ERROR)
        
        # Ждем 1.5 секунды
        time.sleep(1.5)
        
        # Очищаем
        self.board.clear_leds()
        
        # Если фигура была поднята, возвращаем подсветку
        if self.selected_pos and self.possible_moves:
            x, y = self.selected_pos
            self.highlight_moves(x, y, self.possible_moves)


def main():
    # Настройка порта (измените на ваш)
    if len(sys.argv) > 1:
        port = sys.argv[1]
    else:
        # Попробуем автоопределение
        import serial.tools.list_ports
        ports = list(serial.tools.list_ports.comports())
        if ports:
            port = ports[0].device
            print(f"Найден порт: {port}")
        else:
            print("Порты не найдены. Укажите порт в аргументе командной строки.")
            print("Пример: python checkers_assist.py COM3")
            return
    
    print("=" * 60)
    print("РЕЖИМ ПОМОЩИ СЛАБОВИДЯЩИМ - РУССКИЕ ШАШКИ")
    print("=" * 60)
    print("\nПравила:")
    print("• Белые ходят первыми (фигуры внизу)")
    print("• При поднятии фигуры подсвечиваются возможные ходы:")
    print("  - Зеленым: обычные ходы")
    print("  - Оранжевым: ходы с рубкой")
    print("  - Синим: выбранная фигура")
    print("• При неправильном ходе доска загорается красным")
    print("• Дамка ходит только на одну клетку")
    print("• Двойной рубки нет")
    print("\nПодключение к доске...")
    
    # Подключаемся к доске
    board = SmartChessBoard(port)
    time.sleep(2)
    
    # Ждем начальную позицию (расставьте шашки!)
    print("\n🎲 Расставьте шашки в начальную позицию:")
    print("   Белые: три нижних ряда (строки 5-7)")
    print("   Черные: три верхних ряда (строки 0-2)")
    print("   Только на темных клетках!\n")
    
    input("Нажмите Enter когда расставите фигуры...")
    
    # Получаем начальное состояние
    initial_state = board.get_latest_state()
    print(f"\nИгровое поле готово! Фигур на доске: {initial_state.count('1')}")
    
    # Создаем игру
    game = CheckersGame(board)
    
    print(f"\n{'=' * 60}")
    print(f"ИГРА НАЧАЛАСЬ!")
    print(f"{'=' * 60}")
    print(f"\n--- Ход белых ---\n")
    
    # Основной игровой цикл
    try:
        while True:
            # Ждем изменения состояния
            new_state = board.wait_for_change(timeout=0.1)
            if new_state:
                game.update_from_sensors(new_state)
    
    except KeyboardInterrupt:
        print("\n\nИгра завершена!")
        board.clear_leds()
        board.close()


if __name__ == "__main__":
    main()
