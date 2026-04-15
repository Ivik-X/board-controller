import time
from chess_board import SmartChessBoard

# --- НАСТРОЙКИ ---
PORT = "COM3"          # Порт Arduino (Linux: "/dev/ttyUSB0")
BAUD_RATE = 9600

# Цвет подсветки занятой клетки (R, G, B)
HIGHLIGHT_COLOR = (0, 255, 0)  # Зелёный
EMPTY_COLOR = (0, 0, 0)        # Выключен


def apply_lighting(board: SmartChessBoard, state: str):
    # return
    """
    Обновляет подсветку доски на основе строки состояния (64 символа).
    '1' — фигура стоит → подсвечиваем, '0' — пусто → гасим.
    """
    for index in range(64):
        if state[index] == '1':
            r, g, b = HIGHLIGHT_COLOR
        else:
            r, g, b = EMPTY_COLOR
        row = index // 8
        if row % 2 == 0:
            i = index
            # print(f"Втупую: {i}")
        else:
            i = ((index // 8) * 8) + (8 - (index % 8)) - 1
            # print(f"Вумную:{i}")
        i = index

        board.set_pixel_index(i, r, g, b)


def _print_board(state: str):
    """Выводит доску в консоль для отладки."""
    print("  a b c d e f g h")
    for row in range(8):
        rank = row+1
        cells = ""
        for col in range(8):
            index = row * 8 + col
            cells += "■ " if state[index] == '1' else "· "
        print(f"{rank} {cells}")
    print()


def main():
    print("Подключение к доске...")
    board = SmartChessBoard(PORT, BAUD_RATE)

    # Даём Arduino время на инициализацию и получение первого состояния
    print("Ожидание инициализации...")
    time.sleep(2)

    # Получаем текущее состояние через правильный метод
    current_state = board.get_latest_state()
    print(f"Начальное состояние получено.")
    _print_board(current_state)
    apply_lighting(board, current_state)

    print("Мониторинг запущен. Нажмите Ctrl+C для выхода.")
    print("-" * 50)

    try:
        while True:
            # Ждём следующего изменения на доске
            new_state = board.wait_for_change(timeout=1.0)

            if new_state is None:
                # Таймаут — изменений не было, продолжаем ждать
                continue

            print("Изменение обнаружено:")
            _print_board(new_state)
            apply_lighting(board, new_state)

    except KeyboardInterrupt:
        print("\nОстановка...")
    finally:
        board.clear_leds()
        board.close()
        print("Отключено.")


if __name__ == "__main__":
    main()
