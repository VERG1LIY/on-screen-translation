# Перевод поверх видео

Android-прототип переводит английскую речь из видео на русский и показывает субтитры в плавающем окне. Пользователь выбирает модели и указывает совместимые с OpenAI адреса распознавания и перевода. «Проверить захват звука» показывает уровень сигнала, а «Показать демо субтитров» выводит заранее заданные фразы. Эти два режима работают без серверов.

## Перевод по Wi-Fi через ПК

На Windows запустите [сервер из папки pc-server](pc-server/README.md). Когда появится «Готово», один раз введите код `OST2.` в «Настроить модели → Код подключения с ПК» на Android 0.3.1 и нажмите «Подключить ПК». При следующих запусках приложение найдёт ПК по тому же коду даже после смены его IP. ПК и устройство должны быть в одной домашней сети.

Android отправляет фрагмент звука по HTTPS на привязанный ПК. Распознавание и перевод выполняются там, а приложение получает готовые русские субтитры.

## Подключить свои модели

### Рекомендуемая пара для слабого устройства

| Назначение | Модель с открытыми весами | Почему подходит |
|---|---|---|
| Распознавание английской речи | [faster-distil-whisper-small.en](https://huggingface.co/Systran/faster-distil-whisper-small.en) | Компактная английская модель на 166 млн параметров. Веса занимают около 332 МБ. Для запуска на CPU используйте Speaches с `int8`. |
| Перевод с английского на русский | [Tencent HY-MT1.5-1.8B GGUF Q4_K_M](https://huggingface.co/tencent/HY-MT1.5-1.8B-GGUF) | Специализированная модель перевода с поддержкой русского. Четырёхбитные веса занимают около 1,13 ГБ. Их можно запустить через llama.cpp. |

Указан размер файлов весов. Фактическое потребление памяти зависит от сервера и настроек. При запуске моделей на компьютере Android захватывает звук, отправляет фрагменты на сервер и рисует субтитры. Распознавание и перевод выполняются на компьютере. Если компактная модель часто ошибается на записи с шумом или акцентом, сравните её с [faster-distil-whisper-medium.en](https://huggingface.co/Systran/faster-distil-whisper-medium.en). Эта версия требует больше памяти и показывает меньше ошибок на [тестах Distil-Whisper](https://huggingface.co/distil-whisper/distil-small.en#distil-whisper-distil-smallen).

### Пример для локальных серверов на компьютере

1. Запустите [Speaches](https://speaches.ai/installation/) на порту 8000 и загрузите модель. Пример для Docker на CPU.

   ```powershell
   docker run --rm -d -p 127.0.0.1:8000:8000 -e WHISPER__COMPUTE_TYPE=int8 -v speaches-models:/home/ubuntu/.cache/huggingface/hub ghcr.io/speaches-ai/speaches:latest-cpu
   curl.exe --fail -X POST http://127.0.0.1:8000/v1/models/Systran/faster-distil-whisper-small.en
   ```

2. Установите [llama.cpp](https://github.com/ggml-org/llama.cpp/releases) и запустите сервер перевода. Для коротких фрагментов субтитров в примере выделено окно контекста в 2048 токенов.

   ```powershell
   llama serve -hf tencent/HY-MT1.5-1.8B-GGUF:Q4_K_M --alias hy-mt1.5-1.8b --host 127.0.0.1 --port 8080 --ctx-size 2048
   ```

3. В приложении откройте «Настроить модели». Для Android Emulator на том же компьютере заполните поля так.

   | Поле | Значение |
   |---|---|
   | URL распознавания | `http://10.0.2.2:8000/v1/audio/transcriptions` |
   | Модель распознавания | `Systran/faster-distil-whisper-small.en` |
   | URL перевода | `http://10.0.2.2:8080/v1/chat/completions` |
   | Модель перевода | `hy-mt1.5-1.8b` |

   При настройках из примера поля ключей можно оставить пустыми. Адрес `10.0.2.2` ведёт из эмулятора к loopback компьютера. Для физического телефона укажите HTTPS-адреса серверов либо подключите телефон по USB, выполните `adb reverse tcp:8000 tcp:8000` и `adb reverse tcp:8080 tcp:8080` и замените `10.0.2.2` на `127.0.0.1` в приложении.
4. Сохраните настройки, нажмите «Переводить речь из видео», выдайте разрешения и запустите видео в плеере, который разрешает захват звука. Если Android предлагает выбрать область захвата, выберите «Весь экран», чтобы затем открыть плеер.

Сервер распознавания должен принимать `multipart/form-data` с WAV, `model`, `language=en` и `response_format=json` и возвращать JSON с полем `text`. Сервер перевода должен принимать OpenAI-совместимый запрос chat completions без стриминга и возвращать строку `choices[0].message.content`. Ключи, если они нужны, передаются в заголовке `Authorization: Bearer`. Приложение отправляет фрагменты звука только на указанный сервер распознавания и передаёт распознанный текст серверу перевода.

Приложение просит модель сохранить смысл, тон и ненормативную лексику. Ответ показывается без замены слов. Выбранные модели и серверы могут смягчать фразы или отказываться переводить. В предыдущем тесте faster-whisper-small дословно распознал «What the fuck are you doing?», а [OPUS-MT en-ru](https://huggingface.co/Helsinki-NLP/opus-mt-en-ru) перевёл фразу как «Какого хрена ты делаешь?». Для рекомендованной пары проверьте свои ролики на точность распознавания, дословность перевода и задержку субтитров.

## Сборка в изолированной папке (Windows)

Рабочая копия находится в `D:\Projects\ChatGPT CODEX\on-screen-translation`. Откройте её в VS Code и выполните в PowerShell:

```powershell
.\scripts\bootstrap-android.ps1
.\scripts\build-debug.ps1
```

JDK, Android SDK, Gradle, кэши, временные файлы и данные эмулятора находятся в `.local`. Скрипт установки переиспользует проверенные архивы из `.local\downloads`. Сборка запускает Android Lint и проверяет подпись APK. APK находится в `app\build\outputs\apk\debug\app-debug.apk` и подходит для ручной установки на Android 10 и новее.

## Проверка в Android Emulator

Для установки Android Emulator и образа после выполнения bootstrap:

```powershell
. .\scripts\android-env.ps1
$sdk = "$env:ANDROID_HOME\cmdline-tools\latest\bin"
& "$sdk\android.exe" sdk install "--sdk=$env:ANDROID_HOME" --no-metrics emulator
& "$sdk\android.exe" sdk install "--sdk=$env:ANDROID_HOME" --no-metrics "system-images;android-35;google_apis;x86_64"
'no' | & "$sdk\avdmanager.bat" create avd --name on-screen-translation --package "system-images;android-35;google_apis;x86_64"
Start-Process -FilePath "$env:ANDROID_HOME\emulator\emulator.exe" -ArgumentList "-avd", "on-screen-translation" -WindowStyle Hidden
adb -e wait-for-device
adb -e install -r .\app\build\outputs\apk\debug\app-debug.apk
adb -e shell am start -n io.github.verg1liy.onscreentranslation/.MainActivity
```

1. Нажмите «Показать демо субтитров». При первом запуске разрешите показ поверх других приложений, вернитесь и повторите нажатие. Откройте плеер. Проверьте смену фраз, перетаскивание и остановку кнопкой «Закрыть».
2. Нажмите «Проверить захват звука». Дайте разрешение на аудио и подтвердите системный диалог захвата. Запустите видео в приложении, которое разрешает захват звука воспроизведения. Некоторые плееры и браузеры запрещают его. Индикатор должен измениться, а при паузе вернуться в ожидание.
3. Проверьте кнопку остановки в уведомлении, если уведомления разрешены, и завершение сеанса при отзыве разрешения на захват через Android. После остановки окно должно исчезнуть, а новый сеанс должен снова запросить согласие.
4. Проверьте отказ от системного запроса и повторный запуск. Если у источника отключён захват, индикатор может оставаться в ожидании.

[Документация Android по захвату звука воспроизведения](https://developer.android.com/media/platform/av-capture)
