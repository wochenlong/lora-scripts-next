using System;
using System.IO;
using System.IO.Compression;
using System.Diagnostics;
using System.Reflection;
using System.Security.Cryptography;
using System.Threading;
using System.Windows.Forms;

static class Bootstrap {
    static readonly string Home = Path.GetFullPath(Path.Combine(
        AppDomain.CurrentDomain.BaseDirectory, "NextTrainerData"));
    static string Hash(Stream stream) {
        using (var sha = SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "");
    }

    static void Install(bool repair) {
        var marker = Path.Combine(Home, ".core-version");
        if (File.Exists(marker) && File.ReadAllText(marker) != Payload.Hash)
            throw new IOException("此目录已有其他版本。请将新版放入单独的文件夹。");
        if (Directory.Exists(Home) && !File.Exists(marker) &&
            !File.Exists(Path.Combine(Home, ".installing")) &&
            Directory.GetFileSystemEntries(Home).Length > 0)
            throw new IOException("NextTrainerData 非空，请选择其他位置。");
        Directory.CreateDirectory(Home);
        if ((File.GetAttributes(Home) & FileAttributes.ReparsePoint) != 0)
            throw new IOException("安装目录不能是链接。");
        using (var data = Assembly.GetExecutingAssembly().GetManifestResourceStream("app.zip")) {
            if (Hash(data) != Payload.Hash) throw new IOException("内置资源损坏，请重新下载。");
            data.Position = 0;
            var pending = Path.Combine(Home, ".installing");
            if (File.Exists(pending) && File.ReadAllText(pending) != Payload.Hash)
                throw new IOException("另一个版本尚未安装完成。");
            File.WriteAllText(pending, Payload.Hash);
            using (var zip = new ZipArchive(data, ZipArchiveMode.Read)) {
                foreach (var e in zip.Entries) {
                    string path = Path.GetFullPath(Path.Combine(Home,e.FullName));
                    if (!path.StartsWith(Home + "\\",StringComparison.OrdinalIgnoreCase))
                        throw new IOException("无效路径");
                    var parent = new DirectoryInfo(Path.GetDirectoryName(path));
                    for (var p=parent; p!=null && p.FullName!=Home; p=p.Parent)
                        if (p.Exists && (p.Attributes & FileAttributes.ReparsePoint)!=0)
                            throw new IOException("无法通过目录链接安装：" + p.Name);
                    bool exists = File.Exists(path);
                    if (exists && e.FullName.StartsWith("config/")) continue;
                    if (exists && new FileInfo(path).Length == e.Length) {
                        if (!repair) continue;
                        using (var original=e.Open())
                        using (var local=File.OpenRead(path))
                            if (Hash(original)==Hash(local)) continue;
                    }
                    Directory.CreateDirectory(parent.FullName);
                    string tmp = Path.Combine(parent.FullName,Path.GetRandomFileName());
                    try {
                        e.ExtractToFile(tmp);
                        if (exists) File.Replace(tmp,path,null);
                        else File.Move(tmp,path);
                    } finally { if (File.Exists(tmp)) File.Delete(tmp); }
                }
            }
            File.WriteAllText(marker,Payload.Hash);
            File.Delete(pending);
        }
    }

    [STAThread] static int Main(string[] args) {
        bool unpack=Array.IndexOf(args,"--extract-only")>=0;
        try {
            using (var gate=new Mutex(false,@"Local\NextTrainerCoreInstall")) {
                try { if (!gate.WaitOne(0)) throw new IOException("另一个安装进程正在运行。"); }
                catch (AbandonedMutexException) {}
                try { Install(Array.IndexOf(args,"--repair")>=0); }
                finally { gate.ReleaseMutex(); }
            }
            if (!unpack) {
                var info=new ProcessStartInfo(Path.Combine(Home,"NextTrainerPreview.exe"),
                    (Array.IndexOf(args,"--smoke")>=0?"--smoke ":"") +
                    (Array.IndexOf(args,"--setup")>=0?"--setup":""));
                info.WorkingDirectory=Home;
                Process.Start(info);
            }
            return 0;
        } catch (Exception e) {
            if (!unpack) MessageBox.Show(e.Message,"Next Trainer");
            else Console.Error.WriteLine(e.Message);
            return 1;
        }
    }
}
