using System;
using System.Diagnostics;
using System.IO;
using System.Net.Http;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using IOPath=System.IO.Path;

partial class Preview {
    bool updatePage;
    Release available;
    static string OptOut { get { return IOPath.Combine(Folder,".disable-launcher-check"); } }
    string BundleTag { get { return Environment.GetEnvironmentVariable("NEXT_TRAINER_BUNDLE_TAG")??"旧版"; } }
    static Asset AssetFor(Release r,string name){
        return Array.Find(r.assets??new Asset[0],a=>Valid(a) && a.name==name);
    }
    static bool Newer(Release r,string bundle,string active,string digest){
        Version latest,current;
        if(r==null || r.draft || r.prerelease ||
            !Regex.IsMatch(r.tag_name??"",@"\Av?[0-9]+\.[0-9]+\.[0-9]+\z") ||
            !Version.TryParse(r.tag_name.TrimStart('v'),out latest) ||
            AssetFor(r,"NextTrainer.exe")==null || AssetFor(r,Package)==null)
            throw new InvalidDataException("正式版缺少可验证的安装包");
        if(Version.TryParse(active.TrimStart('v').Replace("-dev",""),out current) && latest<current)return false;
        if(Version.TryParse(bundle.TrimStart('v').Replace("-dev",""),out current))
            return latest>current || (latest==current && bundle.EndsWith("-dev"));
        return !AssetFor(r,Package).digest.Substring(7).Equals(digest,StringComparison.OrdinalIgnoreCase);
    }
    async Task<Release> Latest(){
        using(var http=new HttpClient{Timeout=TimeSpan.FromSeconds(10),MaxResponseContentBufferSize=2097152}){
            http.DefaultRequestHeaders.UserAgent.ParseAdd("NextTrainer-Desktop/1.0");
            var json=await http.GetStringAsync("https://api.github.com/repos/"+Repo+"/releases/latest");
            var r=new JavaScriptSerializer().Deserialize<Release>(json);
            return Newer(r,BundleTag,CurrentVersion(),File.ReadAllText(IOPath.Combine(Folder,".core-version")))?r:null;
        }
    }
    string VersionText(){
        return CurrentVersion()+(available==null?"":"  ·  设置中可更新至 "+available.tag_name);
    }
    async void CheckAtStartup(object sender,RoutedEventArgs e){
        Loaded-=CheckAtStartup;
        if(!Portable || !File.Exists(Boot) || File.Exists(OptOut))return;
        try{
            var r=await Latest();
            if(!closed && !updatePage && !File.Exists(OptOut)){
                available=r;version.Text=VersionText();
            }
        }catch(Exception ex){Log("Launcher check: "+ex.Message);}
    }
    void LauncherSettings(StackPanel center){
        var check=new CheckBox{Content="启动时检查正式版",Foreground=ColorOf(Ink),
            IsChecked=!File.Exists(OptOut),Margin=new Thickness(4,4,0,10)};
        var note=Label("启动器 "+BundleTag+"   ·   训练器 "+CurrentVersion(),13,Muted);
        var notes=Label("",12,Muted);
        notes.TextWrapping=TextWrapping.Wrap;
        center.Width=310;
        center.Children.Add(note);
        center.Children.Add(check);
        center.Children.Add(new ScrollViewer{Height=74,Content=notes,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
        check.Click+=delegate{
            try{
                if(check.IsChecked==true)File.Delete(OptOut);
                else File.WriteAllText(OptOut,"");
            }catch(Exception ex){check.IsChecked=!File.Exists(OptOut);notes.Text=ex.Message;}
        };
        var action=Btn(null,delegate{});
        action.Margin=new Thickness(0,10,0,0);
        center.Children.Add(action);
        Action render=delegate{
            action.Content=Label(available==null?"检查更新":"更新到 "+available.tag_name,14,Ink);
            notes.Text=available==null?"从 GitHub 检查启动器和训练器更新。":available.body??"正式版已就绪";
        };
        render();
        action.Click+=async delegate{
            center.IsEnabled=theme.IsEnabled=gear.IsEnabled=false;
            try{
                if(available==null){
                    notes.Text="正在检查…";
                    available=await Latest();
                    render();version.Text=VersionText();
                    if(available==null)notes.Text="暂无更高的正式版";
                }else await InstallLauncher(available,notes);
            }catch(Exception ex){Log(ex.ToString());notes.Text="更新失败，可重试。"+ex.Message;}
            finally{center.IsEnabled=theme.IsEnabled=gear.IsEnabled=true;}
        };
    }
    async Task InstallLauncher(Release r,TextBlock notes){
        var store=Versions();
        if(store.Pending!=null || store.Applying!=null){notes.Text="请先完成或取消训练器版本切换";return;}
        if(!IOPath.GetFileName(Boot).Equals("NextTrainer.exe",StringComparison.OrdinalIgnoreCase)){
            notes.Text="请将启动器恢复原名 NextTrainer.exe 后重试";return;
        }
        var exe=AssetFor(r,"NextTrainer.exe");
        if(!await ConfirmInline("更新到 "+r.tag_name+"？","从 GitHub 下载 "+(exe.size/1000000.0).ToString("0.0")+" MB，校验后更新启动器和训练器并重启。请先结束训练。","下载并重启","稍后"))return;
        DiskSpace.Require(Folder,3*exe.size+new FileInfo(Boot).Length+256*DiskSpace.MiB);
        string stage=IOPath.Combine(IOPath.GetDirectoryName(Boot),"NextTrainer-update-"+Guid.NewGuid()+".exe");
        bool started=false;
        try{
            notes.Text="正在下载…";
            var progress=new Progress<int>(p=>notes.Text="正在下载  "+p+"%");
            using(var http=new HttpClient()){
                http.DefaultRequestHeaders.UserAgent.ParseAdd("NextTrainer-Desktop/1.0");
                await FetchAsset(http,"https://github.com/"+Repo+"/releases/download/"+r.tag_name+"/"+exe.name,
                    stage,new Transfer{File=exe,Size=exe.size},progress);
            }
            using(var file=File.OpenRead(stage)){
                string hash=await Task.Run(()=>ReleaseId.Hash(file));
                if(file.Length!=exe.size || hash!=exe.digest.Substring(7).ToUpperInvariant())
                    throw new InvalidDataException("启动器校验失败");
                if(closed)return;
                if(OwnServer(IOPath.Combine(Folder,"server.pid"))){notes.Text="请先退出后台服务后重试";return;}
                string marker=File.ReadAllText(IOPath.Combine(Folder,".core-version"));
                var old=new ReleaseId(store.Active.Tag,marker);
                string args="--wait "+Process.GetCurrentProcess().Id+" --apply-launcher "+r.tag_name+" "+
                    AssetFor(r,Package).digest.Substring(7).ToUpperInvariant()+" "+old.Digest+" "+store.Active.Digest+" "+hash;
                Process.Start(new ProcessStartInfo(stage,args){UseShellExecute=false});
                started=true;
            }
            Close();
        }finally{if(!started)File.Delete(stage);}
    }
}
