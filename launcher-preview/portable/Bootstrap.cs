using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Diagnostics;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;

static class Bootstrap {
    static readonly string Home=Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"NextTrainerData"));
    static readonly ReleaseId Bundled=new ReleaseId(Payload.Tag,Payload.Hash);
    static string Target(string name){
        string path=Path.GetFullPath(Path.Combine(Home,name));
        if(!path.StartsWith(Home+"\\",StringComparison.OrdinalIgnoreCase) ||
           name.Contains(":") || name.Contains("\\") || name.Contains("../") ||
           name.StartsWith(".versions",StringComparison.OrdinalIgnoreCase))
            throw new IOException("无效更新路径");
        for(var p=new DirectoryInfo(Path.GetDirectoryName(path));p!=null && p.FullName!=Home;p=p.Parent)
            if(p.Exists && (p.Attributes & FileAttributes.ReparsePoint)!=0)
                throw new IOException("无法通过目录链接安装："+p.Name);
        if(File.Exists(path) && (File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)
            throw new IOException("目标文件不能是链接");
        return path;
    }
    static ZipArchive Open(VersionStore store,ReleaseId id,bool recovery=false){
        Stream data=id.Digest==Bundled.Digest
            ? Assembly.GetExecutingAssembly().GetManifestResourceStream("app.zip")
            : File.OpenRead(recovery?RecoveryPath(store,id):store.Archive(id));
        try{
            if(ReleaseId.Hash(data)!=id.Digest)throw new IOException("安装包校验失败："+id.Tag+"。可按住 Shift 重开启动器恢复。");
            data.Position=0;
            var zip=new ZipArchive(data,ZipArchiveMode.Read);
            foreach(string name in new[]{"NextTrainerPreview.exe",".python/python.exe","frontend/dist/index.html","gui.py","core.json"})
                if(zip.GetEntry(name)==null)throw new IOException("更新包不完整："+name);
            return zip;
        }catch{data.Dispose();throw;}
    }
    static bool Same(ZipArchiveEntry e,string path){
        if(new FileInfo(path).Length!=e.Length)return false;
        using(var original=e.Open())
        using(var local=File.OpenRead(path))return ReleaseId.Hash(original)==ReleaseId.Hash(local);
    }
    static void ValidateChange(ZipArchive before,ZipArchive after){
        var roots=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach(var entry in before.Entries)roots.Add(entry.FullName.Split('/')[0]);
        var seen=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach(var entry in after.Entries){
            string name=entry.FullName;
            string path=Target(name);
            if(!roots.Contains(name.Split('/')[0]) || !seen.Add(path))
                throw new IOException("需要新版启动器或更新包路径无效："+name);
            // Never overwrite unrelated local files.
            if(before.GetEntry(name)==null && File.Exists(path) && !name.StartsWith("config/") && !Same(entry,path))
                throw new IOException("更新包与本地文件冲突："+name);
        }
    }
    static void Install(ZipArchive zip,ZipArchive old,bool repair){
        var files=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach(var e in zip.Entries){
            string path=Target(e.FullName);
            if(!files.Add(path))throw new IOException("更新包路径重复");
            bool exists=File.Exists(path);
            if(exists && e.FullName.StartsWith("config/",StringComparison.OrdinalIgnoreCase))continue;
            if(exists && new FileInfo(path).Length==e.Length && (!repair || Same(e,path)))continue;

            string parent=Path.GetDirectoryName(path);
            Directory.CreateDirectory(parent);
            string tmp=Path.Combine(parent,Path.GetRandomFileName());
            try{
                e.ExtractToFile(tmp);
                if(exists)AtomicFile.Replace(tmp,path,null);
                else File.Move(tmp,path);
            }finally{if(File.Exists(tmp))File.Delete(tmp);}
        }
        if(old!=null)foreach(var e in old.Entries){
            if(e.FullName.StartsWith("config/",StringComparison.OrdinalIgnoreCase))continue;
            string path=Target(e.FullName);
            if(!files.Contains(path) && File.Exists(path) && Same(e,path))File.Delete(path);
        }
    }
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool SetForegroundWindow(IntPtr window);
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool ShowWindowAsync(IntPtr window,int command);
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool IsIconic(IntPtr window);

    static bool ActivateExisting(){
        foreach(var proc in Process.GetProcessesByName("NextTrainerPreview")){
            using(proc){
                try{
                    if(!String.Equals(proc.MainModule.FileName,Path.Combine(Home,"NextTrainerPreview.exe"),
                        StringComparison.OrdinalIgnoreCase))continue;
                    var handle=proc.MainWindowHandle;
                    if(handle!=IntPtr.Zero){
                        if(IsIconic(handle))ShowWindowAsync(handle,9);
                        SetForegroundWindow(handle);
                    }
                    return true;
                }catch(System.ComponentModel.Win32Exception){}catch(InvalidOperationException){}
            }
        }
        return false;
    }
    static bool Busy(){
        foreach(string name in new[]{"NextTrainerPreview","python","pythonw"}){
            foreach(var proc in Process.GetProcessesByName(name)){
                using(proc){
                    try{
                        if(proc.MainModule.FileName.StartsWith(Home+"\\",StringComparison.OrdinalIgnoreCase))return true;
                    }catch(System.ComponentModel.Win32Exception){}catch(InvalidOperationException){}
                }
            }
        }
        return false;
    }
    static ZipArchive TryOpen(VersionStore store,ReleaseId id){
        try{return Open(store,id);}
        catch(IOException){return null;}
        catch(InvalidDataException){return null;}
    }
    // Keep a separate, digest-verified copy while this release owns files.
    // A damaged cache cannot be trusted even as a list of deletion targets.
    static string RecoveryPath(VersionStore store,ReleaseId id){
        return Path.Combine(store.Root,id.Digest+".recovery");
    }
    static void SaveRecovery(VersionStore store,ReleaseId id){
        if(id.Digest==Bundled.Digest)return;
        string path=RecoveryPath(store,id),tmp=path+"."+Guid.NewGuid()+".tmp";
        try{
            File.Copy(store.Archive(id),tmp);
            using(var data=File.OpenRead(tmp))
                if(ReleaseId.Hash(data)!=id.Digest)throw new IOException("版本恢复副本校验失败");
            if(File.Exists(path))AtomicFile.Replace(tmp,path,null);
            else File.Move(tmp,path);
        }finally{if(File.Exists(tmp))File.Delete(tmp);}
    }
    static void DropRecovery(VersionStore store,ReleaseId id){
        if(id==null || id.Digest==Bundled.Digest || id.Digest==store.Active.Digest)return;
        try{File.Delete(RecoveryPath(store,id));}
        catch(IOException){}catch(UnauthorizedAccessException){}
    }
    static ZipArchive Recovery(VersionStore store,ReleaseId id){
        try{return Open(store,id,true);}
        catch(IOException){return null;}
        catch(InvalidDataException){return null;}
    }
    static void RecoverBundled(VersionStore store,bool quiet){
        // Never use an unverified archive to decide which files to delete.
        using(var original=Open(store,Bundled)){
            var broken=store.Active;
            // Retain the broken digest until the cleanup commits, even after interruption.
            store.Pending=null;store.Applying=Bundled;
            if(store.Previous!=null && store.Previous.Digest==Bundled.Digest)store.Previous=null;
            store.Save();
            if(broken.Digest!=Bundled.Digest && File.Exists(store.Archive(broken))){
                try{File.Move(store.Archive(broken),store.Archive(broken)+"."+Guid.NewGuid()+".bad");}
                catch(IOException){}catch(UnauthorizedAccessException){}
            }
            using(var prior=Recovery(store,broken))Install(original,prior,true);
            store.Active=Bundled;store.Applying=null;store.Save();
            DropRecovery(store,broken);
        }
        if(!quiet)MessageBox.Show("版本缓存不可用，已恢复内置版本 "+Bundled.Tag+"。","Next Trainer");
    }
    static void Restore(VersionStore store){
        var interrupted=store.Applying;
        using(var stable=Open(store,store.Active))
        using(var failed=TryOpen(store,store.Applying)??Recovery(store,store.Applying))
            Install(stable,failed,true);
        store.Pending=null;store.Applying=null;store.Save();
        DropRecovery(store,interrupted);
    }
    static string Marker { get { return Path.Combine(Home,".core-version"); } }
    static void CacheCore(VersionStore store,Assembly source,ReleaseId id){
        string path=store.Archive(id);
        string tmp=path+"."+Guid.NewGuid()+".tmp";
        try{
            using(var zip=source.GetManifestResourceStream("app.zip")){
                if(zip==null || ReleaseId.Hash(zip)!=id.Digest)throw new IOException("启动器内置核心校验失败");
                zip.Position=0;
                using(var output=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write))zip.CopyTo(output);
            }
            if(File.Exists(path))AtomicFile.Replace(tmp,path,null);
            else File.Move(tmp,path);
        }finally{File.Delete(tmp);}
    }
    static string ApplyLauncher(string[] args){
        string stage=Application.ExecutablePath;
        string target=Path.Combine(Path.GetDirectoryName(stage),"NextTrainer.exe");
        if(!Path.GetFileName(stage).StartsWith("NextTrainer-update-",StringComparison.OrdinalIgnoreCase)
            || args.Length<8 || args[3]!=Bundled.Tag || args[4]!=Bundled.Digest)
            throw new IOException("启动器版本与发布记录不匹配");
        if(Busy())throw new IOException("请先退出训练器和后台任务，再重新更新。");
        var store=new VersionStore(Home);
        if(store.Active==null || store.Pending!=null || store.Applying!=null ||
           store.Active.Digest!=args[6] || File.ReadAllText(Marker)!=args[5])
            throw new IOException("安装状态已变化，请重新检查更新。");
        foreach(string path in new[]{Home,store.Root,target,Marker})
            if((File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)throw new IOException("无法更新链接目录或文件");
        DiskSpace.Require(Home,2*new FileInfo(stage).Length+new FileInfo(target).Length+256*DiskSpace.MiB);
        var old=store.Active;
        var previous=store.Previous;
        // Load bytes so the CLR does not keep the old executable locked.
        CacheCore(store,Assembly.Load(File.ReadAllBytes(target)),new ReleaseId(old.Tag,args[5]));
        CacheCore(store,Assembly.GetExecutingAssembly(),Bundled);
        string copy=stage+".tmp", receipt=Marker+".next";
        try{
            File.Copy(stage,copy);
            using(var data=File.OpenRead(copy))
                if(ReleaseId.Hash(data)!=args[7])throw new IOException("启动器副本校验失败");
            // Only consume this receipt if power failed after the executable swap.
            File.Delete(receipt);
            using(var f=new FileStream(receipt,FileMode.CreateNew,FileAccess.Write))
            using(var writer=new StreamWriter(f))writer.Write(Bundled.Digest);
            store.Pending=Bundled;store.Save();
            Prepare(false,false,true,true);
            try{
                AtomicFile.Replace(copy,target,target+".bak");
            }catch{
                store=new VersionStore(Home);
                store.Pending=old;store.Save();
                Prepare(false,false,true,true);
                store=new VersionStore(Home);
                store.Previous=previous;store.Save();
                File.Delete(receipt);
                throw;
            }
            AtomicFile.Replace(receipt,Marker,null);
            return target;
        }finally{File.Delete(copy);}
    }
    static void Prepare(bool repair,bool rollback,bool quiet,bool updating=false){
        var marker=Path.Combine(Home,".core-version");
        var pending=Path.Combine(Home,".installing");
        if(Directory.Exists(Home) && (File.GetAttributes(Home)&FileAttributes.ReparsePoint)!=0)
            throw new IOException("安装目录不能是链接。");
        if(!updating && File.Exists(marker) && File.ReadAllText(marker)!=Bundled.Digest){
            if(File.Exists(marker+".next") && File.ReadAllText(marker+".next")==Bundled.Digest && new VersionStore(Home).Active.Digest==Bundled.Digest)
                AtomicFile.Replace(marker+".next",marker,null);
            else
                throw new IOException("请使用此目录原有的启动器，在设置里检查更新。");
        }
        if(!File.Exists(marker) && !File.Exists(pending) && Directory.Exists(Home) &&
           Directory.GetFileSystemEntries(Home).Length>0)
            throw new IOException("NextTrainerData 非空，请选择其他位置。");
        Directory.CreateDirectory(Home);
        var records=Path.Combine(Home,".versions");
        if(Directory.Exists(records) && (File.GetAttributes(records)&FileAttributes.ReparsePoint)!=0)
            throw new IOException("版本目录不能是链接。");
        var store=new VersionStore(Home);
        if(store.Active==null){
            if(File.Exists(pending) && File.ReadAllText(pending)!=Bundled.Digest)
                throw new IOException("另一版本尚未安装完成。");
            File.WriteAllText(pending,Bundled.Digest);
            using(var zip=Open(store,Bundled)){
                long bytes=64*DiskSpace.MiB;
                foreach(var entry in zip.Entries)bytes+=entry.Length;
                DiskSpace.Require(Home,bytes);
                Install(zip,null,repair);
            }
            File.WriteAllText(marker,Bundled.Digest);
            store.Active=Bundled;store.Save();File.Delete(pending);
            return;
        }
        if(repair || rollback || store.Pending!=null || store.Applying!=null){
            int pid;
            string file=Path.Combine(Home,"server.pid");
            if(File.Exists(file) && int.TryParse(File.ReadAllText(file),out pid)){
                try{
                    using(var service=Process.GetProcessById(pid)){
                        if(String.Equals(service.MainModule.FileName,Path.Combine(Home,@".python\python.exe"),StringComparison.OrdinalIgnoreCase)){
                            File.WriteAllText(Path.Combine(Home,".stop-"+pid),"");
                            service.WaitForExit(7500);
                        }
                    }
                }catch(ArgumentException){}catch(InvalidOperationException){}
            }
        }
        bool busy=Busy();
        if(!busy && (repair || rollback || store.Applying!=null)){
            using(var active=TryOpen(store,store.Active)){
                if(active==null){RecoverBundled(store,quiet);return;}
            }
        }
        if(store.Applying!=null){
            if(busy)throw new IOException("版本恢复需要先退出本地服务。");
            Restore(store);
            return;
        }
        if(rollback){
            if(store.Previous==null)throw new IOException("暂无可回退版本。");
            using(var previous=TryOpen(store,store.Previous)){
                store.Pending=previous==null?Bundled:store.Previous;
            }
            store.Save();
        }
        if(busy){
            if(repair || rollback || store.Pending!=null)
                throw new IOException("训练器或后台任务正在运行，请在任务结束并关闭窗口后重试。已安排的版本切换会保留。");
            return;
        }
        if(store.Pending==null){
            using(var zip=Open(store,store.Active))Install(zip,null,repair);
            return;
        }
        var next=store.Pending;
        var current=store.Active;
        try{
            using(var before=Open(store,current))
            using(var after=Open(store,next)){
                ValidateChange(before,after);
                SaveRecovery(store,next);
                store.Applying=next;store.Pending=null;store.Save();
                Install(after,before,true);
            }
            store.Previous=current;store.Active=next;store.Applying=null;store.Save();
            DropRecovery(store,current);
        }catch(Exception ex){
            store=new VersionStore(Home);
            if(store.Applying!=null)Restore(store);
            else{store.Pending=null;store.Save();}
            if(quiet)throw;
            MessageBox.Show("切换失败，继续使用 "+current.Tag+"\n"+ex.Message,"Next Trainer");
        }
    }
    static void ShowRepair(ManualResetEvent done,bool updating){
        using(var box=new Form{Text="Next Trainer",Width=350,Height=132,ControlBox=false,
            StartPosition=FormStartPosition.CenterScreen,FormBorderStyle=FormBorderStyle.FixedDialog})
        using(var timer=new System.Windows.Forms.Timer{Interval=150}){
            box.Controls.Add(new Label{Text=updating?"正在更新启动器和训练器，请稍候…":"正在校验和修复环境，请稍候…",Left=24,Top=20,Width=300});
            box.Controls.Add(new ProgressBar{Style=ProgressBarStyle.Marquee,Left=24,Top=56,Width=288,Height=6});
            timer.Tick+=delegate{if(done.WaitOne(0))box.Close();};
            timer.Start();Application.Run(box);
        }
    }
    [STAThread] static int Main(string[] args){
        bool unpack=Array.IndexOf(args,"--extract-only")>=0;
        try{
            int pid;
            if(args.Length>=2 && args[0]=="--wait" && int.TryParse(args[1],out pid)){
                try{using(var old=Process.GetProcessById(pid))
                    if(!old.WaitForExit(15000))throw new IOException("请退出旧窗口后重试。");
                }catch(ArgumentException){}
            }
            Guid cleanup;
            if(args.Length==4 && args[2]=="--finish-launcher" && Guid.TryParseExact(args[3],"D",out cleanup)){
                try{File.Delete(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"NextTrainer-update-"+cleanup+".exe"));}
                catch(IOException){}catch(UnauthorizedAccessException){}
            }
            string restart=null;
            bool update=args.Length>=3 && args[0]=="--wait" && args[2]=="--apply-launcher";
            bool rollback=Array.IndexOf(args,"--rollback")>=0;
            if(!update && !unpack && (Control.ModifierKeys & Keys.Shift)!=0)
                rollback=MessageBox.Show("回退到上一个版本？","Next Trainer",MessageBoxButtons.YesNo)==DialogResult.Yes;
            using(var gate=new Mutex(false,@"Local\NextTrainerCoreInstall")){
                try{if(!gate.WaitOne(0))throw new IOException("另一个安装进程正在运行。");}
                catch(AbandonedMutexException){}
                try{
                    bool repair=Array.IndexOf(args,"--repair")>=0;
                    if(ActivateExisting()){
                        if(update || repair || rollback || unpack)throw new IOException("请先关闭当前启动器窗口。");
                        return 0;
                    }
                    string retry=Path.Combine(Home,".repair-core");
                    bool retryCore=File.Exists(retry);
                    using(var done=new ManualResetEvent(false)){
                    Thread indicator=null;
                    if(!unpack && (update || repair || retryCore)){
                        indicator=new Thread(new ThreadStart(delegate{ShowRepair(done,update);}));
                        indicator.SetApartmentState(ApartmentState.STA);
                        indicator.Start();
                    }
                    try{
                    if(update)restart=ApplyLauncher(args);
                    else{
                    Prepare(repair || retryCore,rollback,unpack);
                    if(retryCore)File.Delete(retry);
                    if(repair && (File.Exists(Path.Combine(Home,".extras-enabled")) ||
                        File.Exists(Path.Combine(Home,@".python\Lib\site-packages\next-extras.pth")))){
                        var fix=new ProcessStartInfo(Path.Combine(Home,@".python\python.exe"),"-I packages.py"){
                            WorkingDirectory=Home,UseShellExecute=false,CreateNoWindow=true};
                        fix.EnvironmentVariables["PYTHONUTF8"]="1";
                        using(var child=Process.Start(fix)){
                            child.WaitForExit();
                            if(child.ExitCode!=0)throw new IOException("扩展修复失败，请检查网络连接与可用空间后重试。");
                        }
                    }
                    }
                    }finally{done.Set();if(indicator!=null)indicator.Join();}
                    }
                    if(!update && !unpack){
                        var info=new ProcessStartInfo(Path.Combine(Home,"NextTrainerPreview.exe"),
                            (Array.IndexOf(args,"--smoke")>=0?"--smoke ":"")+
                            (Array.IndexOf(args,"--setup")>=0?"--setup":""));
                        info.WorkingDirectory=Home;
                        info.UseShellExecute=false;
                        info.EnvironmentVariables["NEXT_TRAINER_BUNDLE_TAG"]=Bundled.Tag;
                        info.EnvironmentVariables["NEXT_TRAINER_BOOTSTRAP"]=Application.ExecutablePath;
                        Process.Start(info);
                    }
                }finally{gate.ReleaseMutex();}
            }
            if(restart!=null && !unpack){
                var id=Path.GetFileNameWithoutExtension(Application.ExecutablePath).Substring("NextTrainer-update-".Length);
                var finish="--wait "+Process.GetCurrentProcess().Id+" --finish-launcher "+id;
                Process.Start(new ProcessStartInfo(restart,finish){UseShellExecute=false});
            }
            return 0;
        }catch(Exception e){
            if(!unpack)MessageBox.Show(e.Message,"Next Trainer");
            else Console.Error.WriteLine(e.Message);
            return 1;
        }
    }
}
