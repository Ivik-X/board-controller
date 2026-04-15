/*
  Контроллер умной шахматной доски для шашек.
  
  Улучшения:
  - Многократное сканирование с голосованием (защита от плохого контакта)
  - Гистерезис: фигура считается убранной только после N подряд подтверждений
  - Детектор массового исчезновения (фриз): если пропало много фигур сразу —
    состояние не отправляется
  - Более стабильный протокол обмена
*/

#include <Adafruit_NeoPixel.h>

// ─── КОНФИГУРАЦИЯ ПИНОВ ───────────────────────────────────────────────────────

const int ROWS_COUNT = 8;
const int COLS_COUNT = 8;

// Красные провода (ВХОДЫ, строки)
int rowPins[ROWS_COUNT] = {2, 3, 4, 5, 6, 7, 8, 9};

// Зеленые провода (ВЫХОДЫ, столбцы)
int colPins[COLS_COUNT] = {A0, A1, A2, A3, A4, A5, 11, 12};

#define BUTTON_PIN      13
#define LED_PIN         10
#define NUM_PIXELS      64

// ─── ПАРАМЕТРЫ ДЕБАУНСА ────────────────────────────────────────────────────────

// Количество сканирований для голосования (нечётное)
#define SCAN_VOTES          5

// Фигура считается убранной только после N подряд "пустых" сканирований
#define ABSENT_THRESHOLD    8

// Фигура считается появившейся после N "занятых" сканирований
#define PRESENT_THRESHOLD   2

// Если одновременно исчезло более N фигур — считаем это фризом
#define FREEZE_THRESHOLD    4

// Интервал между полными циклами сканирования (мс)
#define CHECK_INTERVAL      80

// ─── NEOPIXEL ─────────────────────────────────────────────────────────────────

Adafruit_NeoPixel strip(NUM_PIXELS, LED_PIN, NEO_GRB + NEO_KHZ800);

// ─── ПЕРЕМЕННЫЕ СОСТОЯНИЯ ─────────────────────────────────────────────────────

// Стабильное состояние (после дебаунса)
char stableState[65];

// Счётчики стабильности для каждой клетки:
//   > 0: клетка занята N раз подряд
//   < 0: клетка пуста N раз подряд
int8_t stabilityCounter[64];

unsigned long lastCheckTime = 0;
bool autoReport = true;

// Кнопка
bool buttonWasPressed   = false;
unsigned long btnPressTime = 0;

// ─── ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ──────────────────────────────────────────────────

/**
 * Преобразует логический индекс клетки (0-63) в индекс LED-ленты.
 * Настроен под конкретную разводку (змейка + поворот).
 */
int arrayToStrip(int i_array) {
    int x = i_array / 8;
    int y = i_array % 8;

    // Поворот 90° по часовой стрелке
    int xr = y;
    int yr = 7 - x;

    // Зеркалим
    xr = 7 - xr;
    yr = 7 - yr;

    // Змейка по строкам
    int i_strip;
    if (xr % 2 == 0)
        i_strip = xr * 8 + yr;
    else
        i_strip = xr * 8 + (7 - yr);

    return i_strip;
}

/**
 * Одно полное сканирование матрицы.
 * Возвращает сырой результат в rawOut (64 байта, 0 или 1).
 */
void scanMatrix(uint8_t rawOut[64]) {
    for (int i = 0; i < 64; i++) rawOut[i] = 0;

    for (int c = 0; c < COLS_COUNT; c++) {
        digitalWrite(colPins[c], LOW);
        delayMicroseconds(15);  // Стабилизация

        for (int r = 0; r < ROWS_COUNT; r++) {
            bool pressed = !digitalRead(rowPins[r]);
            if (pressed) {
                int index = r * COLS_COUNT + c;
                if (index >= 0 && index < 64)
                    rawOut[index] = 1;
            }
        }

        digitalWrite(colPins[c], HIGH);
        delayMicroseconds(5);
    }
}

/**
 * Голосующее сканирование: выполняет SCAN_VOTES сканирований,
 * считает число положительных результатов для каждой клетки.
 * Клетка считается занятой, если больше половины сканирований дали 1.
 */
void votedScan(uint8_t result[64]) {
    uint8_t votes[64] = {0};
    uint8_t raw[64];

    for (int v = 0; v < SCAN_VOTES; v++) {
        scanMatrix(raw);
        for (int i = 0; i < 64; i++) {
            votes[i] += raw[i];
        }
        delayMicroseconds(200);
    }

    // Мажоритарное голосование
    for (int i = 0; i < 64; i++) {
        result[i] = (votes[i] > SCAN_VOTES / 2) ? 1 : 0;
    }
}

/**
 * Подсчитывает количество клеток, где в new_raw = 0, а stable = '1'.
 * Это — "исчезнувшие" фигуры.
 */
int countDisappeared(uint8_t newRaw[64]) {
    int count = 0;
    for (int i = 0; i < 64; i++) {
        if (stableState[i] == '1' && newRaw[i] == 0) {
            count++;
        }
    }
    return count;
}

/**
 * Применяет дебаунс: обновляет счётчики стабильности и стабильное состояние.
 * Возвращает true, если стабильное состояние изменилось.
 */
bool applyDebounce(uint8_t votedResult[64]) {
    // Проверка на фриз: если много фигур исчезло сразу
    int disappeared = countDisappeared(votedResult);
    if (disappeared >= FREEZE_THRESHOLD) {
        // Возможный фриз — игнорируем этот цикл, не обновляем счётчики
        return false;
    }

    bool changed = false;

    for (int i = 0; i < 64; i++) {
        uint8_t current = votedResult[i];
        char stable = stableState[i];

        if (current == 1) {
            // Фигура есть
            if (stabilityCounter[i] < 0) stabilityCounter[i] = 0;
            if (stabilityCounter[i] < 127) stabilityCounter[i]++;
        } else {
            // Фигуры нет
            if (stabilityCounter[i] > 0) stabilityCounter[i] = 0;
            if (stabilityCounter[i] > -127) stabilityCounter[i]--;
        }

        // Обновляем стабильное состояние
        if (stable == '0' && stabilityCounter[i] >= PRESENT_THRESHOLD) {
            stableState[i] = '1';
            changed = true;
        } else if (stable == '1' && stabilityCounter[i] <= -ABSENT_THRESHOLD) {
            stableState[i] = '0';
            changed = true;
        }
    }

    return changed;
}

void sendResponse(const char* type, const String& data) {
    Serial.print('<');
    Serial.print(type);
    Serial.print('>');
    Serial.print(data);
    Serial.println("</>");
}

void sendResponse(const char* type, const char* data) {
    Serial.print('<');
    Serial.print(type);
    Serial.print('>');
    Serial.print(data);
    Serial.println("</>");
}

// ─── SETUP ────────────────────────────────────────────────────────────────────

void setup() {
    Serial.begin(9600);

    // Входы строк с подтяжкой
    for (int i = 0; i < ROWS_COUNT; i++) {
        pinMode(rowPins[i], INPUT_PULLUP);
    }

    // Выходы столбцов (выключены = HIGH)
    for (int i = 0; i < COLS_COUNT; i++) {
        pinMode(colPins[i], OUTPUT);
        digitalWrite(colPins[i], HIGH);
    }

    pinMode(BUTTON_PIN, INPUT_PULLUP);

    strip.begin();
    strip.show();
    strip.setBrightness(50);

    // Инициализация стабильного состояния
    for (int i = 0; i < 64; i++) {
        stableState[i] = '0';
        stabilityCounter[i] = 0;
    }
    stableState[64] = '\0';

    // Первичное сканирование
    uint8_t initial[64];
    votedScan(initial);
    for (int i = 0; i < 64; i++) {
        stableState[i] = initial[i] ? '1' : '0';
        stabilityCounter[i] = initial[i] ? PRESENT_THRESHOLD : -PRESENT_THRESHOLD;
    }

    sendResponse("INIT", "OK");
    delay(50);
    sendResponse("STATE", stableState);
}

// ─── LOOP ─────────────────────────────────────────────────────────────────────

void loop() {
    unsigned long now = millis();

    // 1. Периодическое сканирование матрицы
    if (now - lastCheckTime >= CHECK_INTERVAL) {
        lastCheckTime = now;

        uint8_t voted[64];
        votedScan(voted);

        char prevState[65];
        memcpy(prevState, stableState, 65);

        bool changed = applyDebounce(voted);

        if (changed && autoReport) {
            // Отправляем: предыдущее состояние | новое состояние
            String msg = String(prevState) + "|" + String(stableState);
            sendResponse("CHANGE", msg);
        }
    }

    // 2. Кнопка
    bool btnPressed = (digitalRead(BUTTON_PIN) == LOW);
    if (btnPressed && !buttonWasPressed) {
        btnPressTime = millis();
        buttonWasPressed = true;
        if (autoReport) sendResponse("BTN_PRESS", "1");
    } else if (!btnPressed && buttonWasPressed) {
        unsigned long dur = millis() - btnPressTime;
        if (autoReport) sendResponse("BTN_RELEASE", String(dur));
        buttonWasPressed = false;
    }

    // 3. Команды по Serial
    if (Serial.available()) {
        String cmd = Serial.readStringUntil('\n');
        cmd.trim();
        handleCommand(cmd);
    }
}

// ─── ОБРАБОТЧИК КОМАНД ────────────────────────────────────────────────────────

void handleCommand(const String& data) {

    if (data == "GET_STATE") {
        sendResponse("STATE", stableState);
    }
    else if (data == "FORCE_READ") {
        uint8_t raw[64];
        votedScan(raw);
        char rawStr[65];
        for (int i = 0; i < 64; i++) rawStr[i] = raw[i] ? '1' : '0';
        rawStr[64] = '\0';
        sendResponse("STATE", rawStr);
    }
    else if (data == "PING") {
        sendResponse("PONG", "OK");
    }
    else if (data == "AUTO_ON") {
        autoReport = true;
        sendResponse("AUTO", "ON");
    }
    else if (data == "AUTO_OFF") {
        autoReport = false;
        sendResponse("AUTO", "OFF");
    }
    else if (data == "GET_CONFIG") {
        String cfg = "8,8," + String(ROWS_COUNT) + "," +
                     String(CHECK_INTERVAL) + "," + String(NUM_PIXELS);
        sendResponse("CONFIG", cfg);
    }
    else if (data == "GET_BUTTON") {
        sendResponse("BUTTON", String(!digitalRead(BUTTON_PIN)));
    }
    else if (data == "CLEAR") {
        strip.clear();
        strip.show();
        sendResponse("CLEARED", "OK");
    }
    else if (data.startsWith("SET_PIXEL:")) {
        // SET_PIXEL:index,r,g,b
        String p = data.substring(10);
        int i1 = p.indexOf(',');
        int i2 = p.indexOf(',', i1 + 1);
        int i3 = p.indexOf(',', i2 + 1);
        if (i1 > 0 && i2 > 0 && i3 > 0) {
            int pixel = arrayToStrip(p.substring(0, i1).toInt());
            int r = p.substring(i1 + 1, i2).toInt();
            int g = p.substring(i2 + 1, i3).toInt();
            int b = p.substring(i3 + 1).toInt();
            if (pixel >= 0 && pixel < NUM_PIXELS) {
                strip.setPixelColor(pixel, strip.Color(r, g, b));
                strip.show();
                sendResponse("PIXEL_SET", String(pixel));
            }
        }
    }
    else if (data.startsWith("SET_XY:")) {
        // SET_XY:x,y,r,g,b
        String p = data.substring(7);
        int i1 = p.indexOf(',');
        int i2 = p.indexOf(',', i1 + 1);
        int i3 = p.indexOf(',', i2 + 1);
        int i4 = p.indexOf(',', i3 + 1);
        if (i1 > 0 && i2 > 0 && i3 > 0 && i4 > 0) {
            int x = p.substring(0, i1).toInt();
            int y = p.substring(i1 + 1, i2).toInt();
            int r = p.substring(i2 + 1, i3).toInt();
            int g = p.substring(i3 + 1, i4).toInt();
            int b = p.substring(i4 + 1).toInt();
            if (x >= 0 && x < COLS_COUNT && y >= 0 && y < ROWS_COUNT) {
                int pixel = arrayToStrip(y * COLS_COUNT + x);
                strip.setPixelColor(pixel, strip.Color(r, g, b));
                strip.show();
                sendResponse("XY_SET", String(x) + "," + String(y));
            }
        }
    }
    else if (data.startsWith("SET_ALL:")) {
        // SET_ALL:r,g,b
        String p = data.substring(8);
        int i1 = p.indexOf(',');
        int i2 = p.indexOf(',', i1 + 1);
        if (i1 > 0 && i2 > 0) {
            int r = p.substring(0, i1).toInt();
            int g = p.substring(i1 + 1, i2).toInt();
            int b = p.substring(i2 + 1).toInt();
            for (int i = 0; i < NUM_PIXELS; i++) {
                strip.setPixelColor(i, strip.Color(r, g, b));
            }
            strip.show();
            sendResponse("ALL_SET", "OK");
        }
    }
    else if (data.startsWith("BRIGHTNESS:")) {
        int val = data.substring(11).toInt();
        if (val >= 0 && val <= 255) {
            strip.setBrightness(val);
            strip.show();
            sendResponse("BRIGHTNESS", String(val));
        }
    }
    else if (data.startsWith("FILL:")) {
        // FILL:start,end,r,g,b
        String p = data.substring(5);
        int i1 = p.indexOf(',');
        int i2 = p.indexOf(',', i1 + 1);
        int i3 = p.indexOf(',', i2 + 1);
        int i4 = p.indexOf(',', i3 + 1);
        if (i1 > 0 && i2 > 0 && i3 > 0 && i4 > 0) {
            int start = p.substring(0, i1).toInt();
            int end   = p.substring(i1 + 1, i2).toInt();
            int r     = p.substring(i2 + 1, i3).toInt();
            int g     = p.substring(i3 + 1, i4).toInt();
            int b     = p.substring(i4 + 1).toInt();
            if (start >= 0 && end < NUM_PIXELS && start <= end) {
                for (int i = start; i <= end; i++) {
                    int mapped = arrayToStrip(i);
                    strip.setPixelColor(mapped, strip.Color(r, g, b));
                }
                strip.show();
                sendResponse("FILLED", String(start) + "-" + String(end));
            }
        }
    }
    else if (data.startsWith("READ_PIN:")) {
        int pin = data.substring(9).toInt();
        sendResponse("PIN", String(pin) + "=" + String(digitalRead(pin)));
    }
}
