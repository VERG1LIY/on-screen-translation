# Перевод поверх видео

Android-прототип переводит английскую речь из видео на русский и показывает субтитры в плавающем окне. Пользователь выбирает модели и указывает совместимые с OpenAI адреса распознавания и перевода. «Проверить захват звука» показывает уровень сигнала, а «Показать демо субтитров» выводит заранее заданные фразы. Эти два режима работают без серверов.

## Подключить свои модели

| Назначение | Открытая модель | Совместимый сервер |
|---|---|---|
| Распознавание английской речи | [Systran/faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small) | [Speaches](https://speaches.ai/usage/speech-to-text/) |
| Перевод на русский | [Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct) | [Ollama, модель `qwen2.5:7b`](https://ollama.com/library/qwen2.5:7b) |

### Пример для локальных серверов на компьютере

1. Запустите [Speaches](https://speaches.ai/installation/) на порту 8000 и загрузите модель. Пример для Docker на CPU.

   ```powershell
   docker run --rm -d -p 127.0.0.1:8000:8000 -v speaches-models:/home/ubuntu/.cache/huggingface/hub ghcr.io/speaches-ai/speaches:latest-cpu
   curl.exe --fail -X POST http://127.0.0.1:8000/v1/models/Systran/faster-whisper-small
   ```

2. Запустите [Ollama](https://docs.ollama.com/api/openai-compatibility) на порту 11434 и выполните `ollama pull qwen2.5:7b`.
3. В приложении откройте «Настроить модели». Для Android Emulator на том же компьютере заполните поля так.

   | Поле | Значение |
   |---|---|
   | URL распознавания | `http://10.0.2.2:8000/v1/audio/transcriptions` |
   | Модель распознавания | `Systran/faster-whisper-small` |
   | URL перевода | `http://10.0.2.2:11434/v1/chat/completions` |
   | Модель перевода | `qwen2.5:7b` |

   При настройках из примера поля ключей можно оставить пустыми. Адрес `10.0.2.2` ведёт из эмулятора к loopback компьютера. Для физического телефона укажите HTTPS-адреса серверов либо подключите телефон по USB, выполните `adb reverse tcp:8000 tcp:8000` и `adb reverse tcp:11434 tcp:11434` и замените `10.0.2.2` на `127.0.0.1` в приложении.
4. Сохраните настройки, нажмите «Переводить речь из видео», выдайте разрешения и запустите видео в плеере, который разрешает захват звука. Если Android предлагает выбрать область захвата, выберите «Весь экран», чтобы затем открыть плеер.

Сервер распознавания должен принимать `multipart/form-data` с WAV, `model`, `language=en` и `response_format=json` и возвращать JSON с полем `text`. Сервер перевода должен принимать OpenAI-совместимый запрос chat completions без стриминга и возвращать строку `choices[0].message.content`. Ключи, если они нужны, передаются в заголовке `Authorization: Bearer`. Приложение отправляет фрагменты звука только на указанный сервер распознавания и передаёт распознанный текст серверу перевода.

Приложение просит модель сохранить смысл, тон и ненормативную лексику. Ответ показывается без замены слов. Выбранные модели и серверы могут смягчать фразы или отказываться переводить. Например, в тесте faster-whisper-small распознал «What the fuck are you doing?», а [OPUS-MT en-ru](https://huggingface.co/Helsinki-NLP/opus-mt-en-ru) перевёл фразу как «Какого хрена ты делаешь?». Сравните расшифровку и перевод на своих серверах, чтобы подобрать модель для нужного уровня дословности.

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
