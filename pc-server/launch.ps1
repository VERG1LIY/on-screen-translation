$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()

$runtime = Join-Path (Split-Path -Parent $PSScriptRoot) '.local\pc-server'
$progressFile = Join-Path $runtime "startup-$PID.progress"
$readyFile = Join-Path $runtime "startup-$PID.ready"
$startupLog = Join-Path $runtime 'startup.log'
$errorLog = Join-Path $runtime 'startup-error.log'

$form = New-Object Windows.Forms.Form
$form.Text = 'Перевод поверх видео'
$form.ClientSize = [Drawing.Size]::new(506, 208)
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'
$form.MinimizeBox = $false
$form.MaximizeBox = $false
$form.ControlBox = $false
$form.BackColor = [Drawing.ColorTranslator]::FromHtml('#111622')
$form.ForeColor = [Drawing.ColorTranslator]::FromHtml('#f8faff')
$form.Font = [Drawing.Font]::new('Segoe UI', 11)

$title = New-Object Windows.Forms.Label
$title.Text = 'Перевод поверх видео'
$title.Font = [Drawing.Font]::new('Segoe UI Semibold', 19)
$title.SetBounds(25, 21, 456, 43)
$form.Controls.Add($title)

$status = New-Object Windows.Forms.Label
$status.Text = 'Подготовка приложения…'
$status.ForeColor = [Drawing.ColorTranslator]::FromHtml('#b7c5db')
$status.SetBounds(26, 77, 453, 56)
$form.Controls.Add($status)

$progress = New-Object Windows.Forms.ProgressBar
$progress.Style = 'Marquee'
$progress.MarqueeAnimationSpeed = 25
$progress.SetBounds(26, 145, 452, 8)
$form.Controls.Add($progress)

$dismiss = New-Object Windows.Forms.Button
$dismiss.Text = 'Закрыть'
$dismiss.FlatStyle = 'Flat'
$dismiss.BackColor = [Drawing.ColorTranslator]::FromHtml('#263144')
$dismiss.SetBounds(365, 143, 113, 38)
$dismiss.Visible = $false
$dismiss.Add_Click({ $form.Close() })
$form.Controls.Add($dismiss)

function Read-Stage {
    if (Test-Path -LiteralPath $progressFile) {
        $step = Get-Content -LiteralPath $progressFile -Raw -ErrorAction SilentlyContinue
        if ($step) {
            $status.Text = switch -Wildcard ($step.Trim()) {
                'Downloading uv*' { 'Скачивание установщика зависимостей…' }
                'Downloading llama*' { 'Скачивание движка перевода…' }
                'Preparing*' { 'Подготовка изолированного Python…' }
                'Installing*' { 'Установка зависимостей звука и моделей…' }
                'Opening*' { 'Открытие приложения…' }
                default { 'Проверка компонентов перевода…' }
            }
        }
    }
}

function Show-Error($message) {
    $status.Text = $message
    $progress.Visible = $false
    $dismiss.Visible = $true
    $form.ControlBox = $true
    while (!$form.IsDisposed -and $form.Visible) {
        [Windows.Forms.Application]::DoEvents()
        Start-Sleep -Milliseconds 80
    }
}

try {
    $form.Show()
    [Windows.Forms.Application]::DoEvents()
    try {
        New-Item -ItemType Directory -Force -Path $runtime | Out-Null
        $bootstrap = Join-Path $PSScriptRoot 'bootstrap.ps1'
        $launchArguments = '-NoProfile -File "{0}" -ProgressFile "{1}" -ReadyFile "{2}"' -f $bootstrap, $progressFile, $readyFile
        $worker = Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -ArgumentList $launchArguments `
            -WindowStyle Hidden -PassThru -RedirectStandardOutput $startupLog -RedirectStandardError $errorLog
        while (!$worker.HasExited) {
            Read-Stage
            [Windows.Forms.Application]::DoEvents()
            Start-Sleep -Milliseconds 100
        }
        if (!(Test-Path -LiteralPath $readyFile)) {
            Show-Error "Не удалось запустить приложение. Журнал: `n$runtime"
        }
    } catch {
        Show-Error $_.Exception.Message
    }
} finally {
    $form.Dispose()
    foreach ($path in @($progressFile, $readyFile)) {
        if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -ErrorAction SilentlyContinue }
    }
}
