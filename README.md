# EXP3 Spinner (JSON)

Адаптивное колесо стратегий (многорукий бандит EXP3 с забыванием), хранение состояния в JSON.

## Быстрый старт


## Быстрый старт (Windows, PowerShell)

```powershell
# 1. Создать виртуальное окружение (один раз)
python -m venv .venv

# 2. (Только для PowerShell) Разрешить выполнение скриптов на сессию:
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

# 3. Активировать окружение
.\.venv\Scripts\Activate.ps1

# 4. Установить зависимости
pip install -r requirements.txt

# 5. Запустить сервер (по умолчанию читает/пишет data/state.json)
python -m uvicorn app:app --reload

# 6. Открыть в браузере:
http://127.0.0.1:8000/static/index.html
```

### Если не работает активация venv
- Убедитесь, что используете английскую раскладку и точку в начале: `.\.venv\Scripts\Activate.ps1`
- Если видите ошибку про ExecutionPolicy — выполните команду выше (п.2).

## Быстрый старт (Linux/Mac)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn app:app --reload
# Открой в браузере: http://127.0.0.1:8000/static/index.html
```

> Путь к файлу состояния можно переопределить:
>
> ```bash
> SPINNER_STATE_PATH=./my_state.json uvicorn app:app --reload
> ```

## Как работает

- Вероятности выбора вычисляются как
  \[ p = (1-\gamma) \cdot \text{softmax}(L) + \gamma/K \].
- После результата для выбранной стратегии \(s\):
  \[ \hat r_s = \frac{r}{\max(p_s, \epsilon)} \], где \( r \in \{1, 0.5, 0\} \) (win/draw/loss).
- Обновление лог-весов:
  \[ L_i \leftarrow (1-\lambda)\,L_i + \eta \cdot \hat r_i \].

Гарантируется \( p_i \ge \gamma/K > 0 \).

## Эндпойнты

- `GET /state` — текущее состояние (стратегии, вероятности, параметры)
- `POST /spin` — семплирует стратегию и возвращает угол анимации
- `POST /result` — применяет результат `"win" | "loss" | "draw"`
- `POST /params` — задать `gamma, eta, lambda, draw_value`
- `POST /strategies` — `add|rename|delete|reset_weights`
- `GET /export` — экспорт состояния JSON
- `POST /import` — импорт состояния JSON
- `GET /health` — проверка живости

## Замечания

- Колесо рисуется на Canvas; указатель фиксирован наверху (0°).
- Анимация вращения — ease-out; целевой угол рассчитан сервером так,
  чтобы выбранный сектор оказался под указателем.
- Минимальные ограничения:
  - минимум 2 стратегии,
  - `delete` не позволит опуститься ниже 2.
- Числовая стабильность: softmax с вычитанием `max(L)`, клиппинг `L` в расчёте экспонент,
  `epsilon` в знаменателе важности.

## Лицензия

MIT