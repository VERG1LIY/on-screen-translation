using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("Перевод поверх видео")]
[assembly: AssemblyProduct("Перевод поверх видео")]
[assembly: AssemblyVersion("0.6.0.0")]
[assembly: AssemblyFileVersion("0.6.0.0")]

internal static class StartServer
{
    [STAThread]
    private static void Main()
    {
        const string title = "Перевод поверх видео";
        try
        {
            string launcher = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "launch.ps1");
            if (!File.Exists(launcher))
            {
                throw new FileNotFoundException("Распакуйте все файлы Windows-пакета в одну папку.", launcher);
            }

            var startInfo = new ProcessStartInfo
            {
                FileName = Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"),
                Arguments = "-NoProfile -STA -File \"" + launcher + "\"",
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardError = true
            };
            using (Process launcherProcess = Process.Start(startInfo))
            {
                string error = launcherProcess.StandardError.ReadToEnd().Trim();
                launcherProcess.WaitForExit();
                if (launcherProcess.ExitCode != 0)
                {
                    throw new InvalidOperationException(string.IsNullOrEmpty(error)
                        ? "Не удалось открыть окно подготовки приложения."
                        : error);
                }
            }
        }
        catch (Exception error)
        {
            MessageBox.Show(error.Message, title, MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }
}
