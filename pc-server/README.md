# Сервер перевода для Windows x64 — 0.6.0

1. Распакуйте архив в отдельную папку проекта, например `C:\Translation\on-screen-translation`, так чтобы внутри неё находилась папка`pc-server`.
2. Рядом с папкой проекта, в `C:\Translation\model `(пример), должны быть`HY-MT1.5-1.8B-Q4_K_M.gguf`и кэш`hf-cache`с моделью`Systran/faster-distil-whisper-small.en`. Используется снапшот`ef77d90526ccd62cde3808ee70626a01e5cf83e4`. Веса в архив не входят. Если модель уже скачана, разместите новую папку проекта рядом с существующей папкой`model`.
3. Дважды щёлкните `Start-Server.exe` из Windows-архива. Подготовка компонентов и загрузка моделей отображаются в окне приложения. Первый запуск скачает uv, отдельный Python, зависимости и CPU-сборку llama.cpp. Из исходников можно запустить `Start-Server.cmd`.
4. Дождитесь статуса «Готово» и скопируйте код, начинающийся с `OST2.`. Если адрес относится к VPN или виртуальному адаптеру, остановите сервер, введите IPv4 компьютера в домашней сети и запустите снова.
5. Установите APK версии 0.4.0 или новее. Один раз откройте «Настроить модели», вставьте код и нажмите «Подключить ПК». Отправляйте код только на своё устройство. Затем нажмите «Переводить речь из видео» и подтвердите захват звука.
6. В следующий раз запустите сервер и нажмите «Переводить речь из видео» на планшете. После смены IPv4 перезапустите сервер. Планшет найдёт его по тому же коду.

ПК и планшет должны быть в одной домашней сети. Интернет на планшете продолжает работать через роутер. Если Windows спросит разрешение на входящее соединение, для домашнего ПК выберите только частную сеть. Для поиска сервер принимает локальные UDP-пакеты на порту 8444. Перевод доступен по HTTPS на порту 8443, а внутренний llama.cpp доступен только на компьютере. Код привязан к ключу в `.local\pc-server\identity`. Если роутер блокирует обнаружение, укажите текущий адрес в поле «Резервный IP ПК».

Установленные компоненты, временные файлы, сертификаты и журналы хранятся в `.local\pc-server`. Веса читаются из `model`. Запуск не устанавливает системный Python, не меняет Windows Firewall и не сохраняет аудио или расшифровки. Если приложение не запускается, смотрите `startup.log`, `startup-error.log` и `server.log` в папке журнала.

Кнопка «В трей», сворачивание и крестик убирают основное окно в область уведомлений. Сервер и открытые субтитры продолжают работать. Щёлкните значок, чтобы вернуть окно, или выберите «Выход» в его меню, чтобы остановить сервер и закрыть приложение. Если значок скрыт Windows, откройте список значков по стрелке рядом с часами.

Если планшет видит видео, но не может связаться с ПК, проверьте, что указан IP из домашней сети, устройства не подключены к гостевой Wi-Fi и входящие порты TCP 8443 и UDP 8444 доступны из частной сети. При ошибке распознавания сначала проверьте режим «Проверить захват звука» на том же ролике.

Android 0.4.0 показывает перевод частями, по мере ответа модели. Со старым APK сервер продолжает возвращать готовую фразу одним ответом.

## Субтитры на этом ПК

После статуса «Готово» нажмите «Перевод на этом ПК». Откроется полупрозрачное окно поверх видео. Оно захватывает звук устройства вывода Windows, выбранного по умолчанию в момент запуска, и показывает перевод по мере его генерации. Микрофон не используется. Если переключите наушники или динамики, закройте окно субтитров и откройте его снова. Для работы без домашней сети можно запустить сервер с пустым полем IP.

Начиная с Android 0.5.0, сервер распознаёт следующий фрагмент, пока переводит предыдущий. Android показывает текущую фразу светлым цветом, а последние 60 фраз остаются выше до закрытия окна. Старые APK продолжают работать через прежний интерфейс.

При первом запуске или изменении файла сервер сверяет SHA-256 файла GGUF. Для повторного запуска неизменившегося файла используется локальный кэш. Если проверка не проходит, замените файл в папке `model` на [оригинальный Q4_K_M от Tencent](https://huggingface.co/tencent/HY-MT1.5-1.8B-GGUF/blob/0d49e6cb9e01f6c0896186fc3c6f261cac94f9dd/HY-MT1.5-1.8B-Q4_K_M.gguf). Существующий код подключения хранится отдельно от модели.

## Режимы производительности (Windows)

- Start the server normally and use Stop before changing the engine or subtitle mode; Start applies the new settings. CPU is the default. GPU uses the same HY-MT GGUF with Vulkan offload; Whisper stays on CPU to leave GPU memory for other apps. The selected engine and mode persist across launches; the active engine is displayed separately, including CPU fallback.
- To install the optional Vulkan engine, run `Enable-GPU.cmd`. It downloads the pinned official llama.cpp b8146 Vulkan archive (~48 MB) and verifies SHA-256. No new model weights are downloaded. If the driver/device or GPU load fails, the server starts CPU instead. After a response begins, interrupted streaming is not replayed (avoids duplicate subtitles).
- `quality`: 2.6 s maximum audio fragment, `fast`: 2.0 s, `ultra`: 1.5 s. All keep the existing 150 ms pause rule and VAD. The latter modes are experimental; shorter fragments can cut words in continuous speech and lead to misleading translations, and more fragments per minute can increase load.
- The GGUF checksum is verified on first use, when its path/size/identity or timestamps change, or if you tick "Full SHA-256 check at next start". The local cache avoids re-reading an unchanged file; it is not protection against someone who can modify both the model and cache. Use a full check for a suspected integrity issue.
- For a model check without launching the UI or LAN server: `powershell -NoProfile -File pc-server/bootstrap.ps1 -VerifyOnly -ForceVerify`. Omit `-ForceVerify` to allow a cache hit.
- Advanced: if an identical installation of Windows CPU llama.cpp and the Python environment (matching requirements stamp and pinned llama archive marker) already exists, set `OST_TOOLS_DIR` to its runtime directory or put its absolute path on one line in `.local/pc-server/tools-path.txt`. Bootstrap reuses these binaries without altering them. Model weights, GPU engine, settings, checksum cache and session/runtime files remain separate. Remove the pointer to install an independent runtime.
- The offline benchmark `pc-server/benchmark_performance.py --help` uses a mono PCM WAV and its English transcript, starts only its own loopback subprocess, reports capture time, recognition WER, ASR and first/full translation timings, and closes the engine. A synthetic sample is useful for comparisons but not proof of quality for real gameplay or noisy recordings.
