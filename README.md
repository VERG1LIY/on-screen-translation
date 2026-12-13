# Перевод поверх видео

Android-прототип для будущего перевода английской речи из видео на русский. В этой версии есть захват звука воспроизведения, индикатор сигнала и плавающее окно. Кнопка «Показать демо субтитров» выводит заранее заданные фразы. Распознавание речи и перевод ещё не подключены. Звуковые данные используются для расчёта уровня сигнала в памяти.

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
