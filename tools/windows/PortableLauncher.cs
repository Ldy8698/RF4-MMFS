using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("RF4 MF Manager")]
[assembly: AssemblyProduct("RF4 Portable")]
[assembly: AssemblyFileVersion("1.0.0.0")]

internal static class PortableLauncher
{
    [STAThread]
    public static int Main(string[] args)
    {
        bool smoke = args.Length == 1 && args[0] == "--smoke";
        string root = AppDomain.CurrentDomain.BaseDirectory;
        try
        {
            if (args.Length != 0 && !smoke) throw new ArgumentException("Unsupported launch switch.");
            string key;
            using (var sha = SHA256.Create())
                key = Convert.ToBase64String(sha.ComputeHash(Encoding.UTF8.GetBytes(
                    Path.GetFullPath(root).ToUpperInvariant())));
            bool first;
            using (var mutex = new Mutex(true, "Local\\RF4-MF-" + key.Replace('/', '_'), out first))
            {
                if (!first) throw new InvalidOperationException("此目录的 MF 管理器已打开。");
                string runtime = Path.Combine(root, "runtime");
                var start = new ProcessStartInfo
                {
                    FileName = Path.Combine(runtime, "pythonw.exe"),
                    Arguments = "-I -B \"" + Path.Combine(root, "app", "portable_entry.pyc") + "\"" + (smoke ? " --smoke" : ""),
                    WorkingDirectory = root,
                    UseShellExecute = false,
                    CreateNoWindow = true
                };
                start.EnvironmentVariables["PATH"] = runtime + ";" + Path.Combine(runtime, "DLLs") + ";" + Environment.SystemDirectory;
                start.EnvironmentVariables.Remove("QT_PLUGIN_PATH");
                start.EnvironmentVariables.Remove("QT_QPA_PLATFORM_PLUGIN_PATH");
                start.EnvironmentVariables.Remove("TCL_LIBRARY");
                start.EnvironmentVariables.Remove("TK_LIBRARY");
                using (var process = Process.Start(start))
                {
                    process.WaitForExit();
                    if (process.ExitCode != 0)
                        throw new InvalidOperationException("启动失败，退出码 " + process.ExitCode + "。请查看 data\\manager\\bootstrap.log。");
                }
            }
            return 0;
        }
        catch (Exception error)
        {
            try
            {
                string logs = Path.Combine(root, "data", "manager");
                Directory.CreateDirectory(logs);
                File.AppendAllText(Path.Combine(logs, "bootstrap.log"),
                    DateTime.Now.ToString("s") + " " + error + Environment.NewLine, Encoding.UTF8);
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
            if (!smoke) MessageBox.Show(error.Message, "RF4 MF 管理器", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}

