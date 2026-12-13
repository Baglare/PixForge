using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

[assembly:System.Reflection.AssemblyTitle("PixForge")]
[assembly:System.Reflection.AssemblyVersion("1.0.0.0")]
internal static class Launcher {
    [STAThread]
    private static int Main(string[] args) {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        bool test = args.Length == 1 && args[0] == "--self-test";
        try {
            string python = Path.Combine(root, "runtime", "pythonw.exe");
            var command = test ? "-B -m tests.portable03" : "-B -m pixforge";
            if (!test) foreach (string file in args) {
                if (file == "--safe-mode" || file == "--setup") {
                    command += " " + file;
                    continue;
                }
                string path = Path.GetFullPath(file);
                if (File.Exists(path)) command += " \"" + path + "\"";
            }
            var info = new ProcessStartInfo(python, command);
            info.UseShellExecute = false;
            info.WorkingDirectory = root;
            info.CreateNoWindow = true;
            string[] vars = {"PYTHONPATH","PYTHONHOME","QT_PLUGIN_PATH","QT_QPA_PLATFORM_PLUGIN_PATH"};
            foreach (string name in vars) info.EnvironmentVariables.Remove(name);
            if (test) info.EnvironmentVariables["QT_QPA_PLATFORM"] = "offscreen";
            using (Process p = Process.Start(info)) {
                p.WaitForExit();
                return p.ExitCode;
            }
        } catch (Exception error) {
            if (!test) MessageBox.Show(error.Message, "PixForge");
            return 1;
        }
    }
}
