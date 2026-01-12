import os
from dotenv import load_dotenv
import logging
import datetime
import asyncio
import json
import gspread
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import InlineKeyboardBuilder

load_dotenv("TG.env") # Загружает данные из файла 

TG_TOKEN = os.getenv("TG_TOKEN")
# 2. Получаем строку JSON из переменной окружения
creds_json_str = os.getenv("GOOGLE_CREDS")

if creds_json_str is None:
    raise ValueError("Ошибка: Переменная GOOGLE_CREDS не найдена в файле TG.env")

# 3. Превращаем строку в словарь (dict)
try:
    creds_dict = json.loads(creds_json_str)
except json.JSONDecodeError:
    raise ValueError("Ошибка: В TG.env в переменной GOOGLE_CREDS лежит невалидный JSON. Проверьте кавычки.")

# 4. Авторизуемся в Google через словарь (service_account_from_dict)
try:
    gc = gspread.service_account_from_dict(creds_dict)
    
    
    sh = gc.open('Финансы 2.0') 
    print("Успешное подключение к Google Таблице!")
except Exception as e:
    print(f"Ошибка при подключении: {e}")

# Логирование
logging.basicConfig(level=logging.INFO)

# Столбцы месяцев (Январь - B, Февраль - C и т.д.)
MONTHS_TO_COL = {
    1: "B", 2: "C", 3: "D", 4: "E", 5: "F", 6: "G",
    7: "H", 8: "I", 9: "J", 10: "K", 11: "L", 12: "M"
}

# Карта значений (Строки 2-5 и 12-28)
CATEGORIES = {
    "Доход": {
        "Зарплата Ясно": 2,
        "Зарплата частники": 3,
        "Пенсия": 4,
        "Другие": 5
    },
    "Расход": {
        "Жилье": 12,
        "Коммунальные услуги": 13,
        "Продукты": 14,
        "Автомобиль": 15,
        "Кафе": 16,
        "Одежда": 17,
        "Медикаменты": 18,
        "Хозяйственные расходы": 19,
        "Развлечения и отдых": 20,
        "Подарки и дни рождения": 21,
        "Обучение/Книги": 22,
        "Миша": 23,
        "Настя": 24,
        "Буся": 25,
        "Кузя": 26,
        "Бензин": 27,
        "Прочие": 28
    }
}

class FinanceStates(StatesGroup):
    waiting_for_type = State()
    waiting_for_category = State()
    waiting_for_amount = State()

bot = Bot(token=TG_TOKEN)
dp = Dispatcher()

@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="💰 Доход", callback_data="type:Доход"))
    builder.row(types.InlineKeyboardButton(text="💸 Расход", callback_data="type:Расход"))
    await message.answer("Выберите тип операции:", reply_markup=builder.as_markup())
    await state.set_state(FinanceStates.waiting_for_type)

@dp.callback_query(F.data.startswith("type:"))
async def process_type(callback: types.CallbackQuery, state: FSMContext):
    op_type = callback.data.split(":")[1]
    await state.update_data(chosen_type=op_type)
    
    builder = InlineKeyboardBuilder()
    for cat in CATEGORIES[op_type].keys():
        builder.add(types.InlineKeyboardButton(text=cat, callback_data=f"cat:{cat}"))
    builder.adjust(2) 
    
    await callback.message.edit_text(f"Выбрано: {op_type}. Выберите категорию:", reply_markup=builder.as_markup())
    await state.set_state(FinanceStates.waiting_for_category)

@dp.callback_query(F.data.startswith("cat:"))
async def process_category(callback: types.CallbackQuery, state: FSMContext):
    category = callback.data.split(":")[1]
    await state.update_data(chosen_category=category)
    await callback.message.edit_text(f"Категория: {category}.\nВведите сумму (например, 500):")
    await state.set_state(FinanceStates.waiting_for_amount)

@dp.message(FinanceStates.waiting_for_amount)
async def process_amount(message: types.Message, state: FSMContext):
    # 1. Очистка текста и замена запятой на точку
    amount_raw = message.text.replace(",", ".").strip()
    
    try:
        # Сначала переводим во float, чтобы понять число ли это (даже если ввели 500.0)
        # А затем сразу в int (целое число)
        amount = int(float(amount_raw)) 
    except ValueError:
        await message.answer("Ошибка! Введите только целое число (например, 500).")
        return

    data = await state.get_data()
    op_type = data['chosen_type']
    category = data['chosen_category']

    # Координаты
    now = datetime.datetime.now()
    year_sheet = str(now.year)
    col_letter = MONTHS_TO_COL[now.month]
    row_number = CATEGORIES[op_type][category]
    cell_address = f"{col_letter}{row_number}"

    try:
        ws = sh.worksheet(year_sheet)
        
        # Получаем текущую формулу
        current_formula = ws.acell(cell_address, value_render_option='FORMULA').value or "0"
        
        # 2. Формируем новую формулу БЕЗ точек и нулей
        if str(current_formula).startswith('='):
            new_formula = f"{current_formula}+{amount}"
        else:
            new_formula = f"={current_formula}+{amount}"
        
        # Записываем
        ws.update_acell(cell_address, new_formula)
        
        # Получаем итог
        final_val = ws.acell(cell_address).value
        
        await message.answer(f"✅ Записано!\n\nКатегория: {category}\nСумма в ячейке {cell_address}: {final_val}")
        await state.clear()
        
    except Exception as e:
        await message.answer(f"Ошибка при работе с таблицей: {e}")

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())