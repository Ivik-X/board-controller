import serial
import time

# Укажите ваш порт
PORT = 'COM3' 

try:
    print(f"Открываем {PORT}...")
    ser = serial.Serial(PORT, 9600, timeout=1)
    time.sleep(2) # Ждем загрузки Arduino
    print("Порт открыт. Отправляем AUTO_ON...")
    
    # Включаем авто-отчет
    ser.write(b"AUTO_ON\n")
    time.sleep(0.1)
    # Принудительно читаем текущее состояние
    ser.write(b"FORCE_READ\n")
    
    print("Слушаем эфир. Попробуйте поднять/поставить фигуры...")
    
    while True:
        if ser.in_waiting:
            # Читаем всё, что есть
            line = ser.readline().decode('utf-8', errors='ignore').strip()
            if line:
                print(f"Arduino >> {line}")
                
except serial.SerialException as e:
    print(f"Не удалось открыть порт: {e}")
except KeyboardInterrupt:
    print("\nЗакрываем соединение.")
    if 'ser' in locals() and ser.is_open:
        ser.close()