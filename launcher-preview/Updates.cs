using System;
using System.Diagnostics;
using System.IO;
using System.Net.Http;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;

partial class Preview {
    const string Repo="wochenlong/lora-scripts-next";
    const string Package="NextTrainer-core.zip";
    public class Asset {
        public string name{get;set;}
        public string digest{get;set;}
        public long size{get;set;}
    }
    public class Release {
        public bool draft{get;set;}
        public bool prerelease{get;set;}
        public string tag_name{get;set;}
        public Asset[] assets{get;set;}
    }
    static ReleaseId Latest(string json,ReleaseId current){
        var release=new JavaScriptSerializer().Deserialize<Release>(json);
        if(release==null || release.draft || release.prerelease ||
           !Regex.IsMatch(release.tag_name??"", @"^v?\d+\.\d+\.\d+$"))
            throw new IOException("当前没有可用的稳定版。");
        var a=new Version(release.tag_name.TrimStart('v'));
        var b=new Version(current.Tag.TrimStart('v').Split('-')[0]);
        if(a<b || (a==b && !current.Tag.EndsWith("-dev")))return null;
        var asset=Array.Find(release.assets??new Asset[0],x=>x.name==Package);
        if(asset==null)throw new IOException("该版本尚未提供桌面更新包。");
        if(asset.size<1 || asset.size>100000000 || !(asset.digest??"").StartsWith("sha256:"))
            throw new IOException("发布包缺少有效校验信息。");
        return new ReleaseId(release.tag_name,asset.digest.Substring(7));
    }
    static readonly string Boot=Environment.GetEnvironmentVariable("NEXT_TRAINER_BOOTSTRAP");
    static VersionStore Versions(){return new VersionStore(Folder);}
    string CurrentVersion(){
        var id=Portable?Versions().Active:null;
        return id==null?"v3.3.1-dev":id.Tag;
    }
    static async Task Download(HttpClient client,VersionStore store,ReleaseId next,IProgress<int> progress){
        string file=store.Archive(next);
        string tmp=System.IO.Path.Combine(store.Root,System.IO.Path.GetRandomFileName());
        try{
            string url="https://github.com/"+Repo+"/releases/download/"+next.Tag+"/"+Package;
            using(var response=await client.GetAsync(url,HttpCompletionOption.ResponseHeadersRead)){
                response.EnsureSuccessStatusCode();
                long length=response.Content.Headers.ContentLength??0;
                long count=0;
                using(var stream=await response.Content.ReadAsStreamAsync())
                using(var output=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write)){
                    byte[] block=new byte[131072];
                    int n,last=-1;
                    while(true){
                        var read=stream.ReadAsync(block,0,block.Length);
                        if(await Task.WhenAny(read,Task.Delay(45000))!=read)throw new TimeoutException("下载超时");
                        n=await read;
                        if(n==0)break;
                        count+=n;
                        if(count>100000000)throw new IOException("更新包超过大小限制。");
                        output.Write(block,0,n);
                        int percent=length>0?(int)(count*100/length):0;
                        if(percent!=last){progress.Report(percent);last=percent;}
                    }
                }
            }
            using(var stream=File.OpenRead(tmp))
                if(ReleaseId.Hash(stream)!=next.Digest)throw new IOException("更新包校验失败，当前版本未改变。");
            if(File.Exists(file))File.Replace(tmp,file,null);
            else File.Move(tmp,file);
        }finally{if(File.Exists(tmp))File.Delete(tmp);}
    }
    async Task ChangeVersion(StackPanel panel,TextBlock note,ReleaseId next,bool local){
        panel.IsEnabled=theme.IsEnabled=gear.IsEnabled=false;
        try{
            var store=Versions();
            using(var http=new HttpClient()){
                if(!local)http.DefaultRequestHeaders.UserAgent.ParseAdd("NextTrainer-Desktop/1.0");
                if(MessageBox.Show(this,"切换至 "+next.Tag+"？\n保留本地模型、数据集与配置。","Next Trainer",
                    MessageBoxButton.OKCancel)!=MessageBoxResult.OK){note.Text="";return;}
                if(!local){
                    note.Text="正在下载…";
                    await Download(http,store,next,new Progress<int>(p=>note.Text="正在下载  "+p+"%"));
                }
            }
            if(closed)return;
            store.Pending=next;store.Save();
            if(OwnServer(System.IO.Path.Combine(Folder,"server.pid"))){
                MessageBox.Show(this,"版本已准备好。为避免中断训练，退出本地服务或重启电脑后再打开启动器即可切换。","Next Trainer");
                Display();return;
            }
            Display();
            if(File.Exists(Boot) && MessageBox.Show(this,"版本已准备好，立即重启启动器？","Next Trainer",MessageBoxButton.YesNo)==MessageBoxResult.Yes){
                Process.Start(new ProcessStartInfo(Boot,"--wait "+Process.GetCurrentProcess().Id){UseShellExecute=false});
                Close();
            }
        }catch(Exception e){
            note.Text="操作失败，请重试";
            Log(e.ToString());
            if(!closed)MessageBox.Show(this,e.Message,"Next Trainer");
        }finally{panel.IsEnabled=theme.IsEnabled=gear.IsEnabled=true;}
    }

    bool versionPage;
    string Ink {get{return dark?"#EEEEF3":"#414047";}}
    string Muted {get{return dark?"#B3B1BE":"#777681";}}
    Button Option(string icon,string title,string detail,Action click){
        var row=new Grid{Width=276};
        var symbol=Glyph(icon);
        symbol.FontSize=16;
        symbol.Foreground=ColorOf(dark?"#E6A0C6":"#A65380");
        symbol.HorizontalAlignment=HorizontalAlignment.Left;
        row.Children.Add(symbol);
        var name=Label(title,14,Ink);
        name.Margin=new Thickness(32,0,0,0);
        row.Children.Add(name);
        var hint=Label(detail,12,Muted);
        hint.HorizontalAlignment=HorizontalAlignment.Right;
        hint.Margin=new Thickness(0,0,click==null?0:20,0);
        row.Children.Add(hint);
        if(click!=null){
            var arrow=Glyph("\uE76C");
            arrow.FontSize=10;
            arrow.Foreground=ColorOf(Muted);
            arrow.HorizontalAlignment=HorizontalAlignment.Right;
            row.Children.Add(arrow);
        }
        var button=Btn(row,click??delegate{},"Transparent",dark?"#393940":"#F1F0F4",10);
        button.Height=48;
        button.IsEnabled=click!=null;
        return button;
    }
    void SettingsPage(StackPanel center){
        var title=Label(versionPage?"切换版本":"设置",20,Ink,true);
        title.Margin=new Thickness(4,0,0,16);
        center.Children.Add(title);
        if(!Portable){
            center.Children.Add(Label("关闭窗口后，本地服务继续运行",14,Muted));return;
        }
        var panel=new StackPanel();
        center.Children.Add(new Border{Child=panel,Width=316,Padding=new Thickness(5),
            CornerRadius=new CornerRadius(15),Background=ColorOf(dark?"#303037":"#FDFDFE")});
        var store=Versions();
        if(!versionPage){
            if(store.Active!=null)panel.Children.Add(Option("\uE895","切换版本",store.Active.Tag,delegate{versionPage=true;Display();}));
            panel.Children.Add(Option("\uE768","启动模式","重新选择",delegate{
                settings=false;setup=true;loading=true;failed=false;Display();
            }));
            var extras=Option("\uE74C","安装扩展","打标、图表、魔搭",delegate{});
            var status=Label("",12,Muted);
            status.Margin=new Thickness(5,10,0,0);
            center.Children.Add(status);
            extras.Click+=async delegate{
                var content=extras.Content;
                center.IsEnabled=false;
                status.Text="";
                await InstallExtras(extras);
                status.Text=extras.Content as string;
                extras.Content=content;
                center.IsEnabled=true;
            };
            panel.Children.Add(extras);
            return;
        }
        var note=Label("",12,Muted);
        note.Margin=new Thickness(5,10,0,0);
        center.Children.Add(note);
        panel.Children.Add(Option("\uE73E",store.Active.Tag,"当前版本",null));
        if(store.Pending!=null){
            panel.Children.Add(Option("\uE823",store.Pending.Tag,"取消切换",delegate{
                try{store.Pending=null;store.Save();Display();}
                catch(Exception e){Log(e.ToString());note.Text="取消失败，请重试";}
            }));
            note.Text="本地服务退出后，下次启动时切换";
            return;
        }
        if(store.Previous!=null)panel.Children.Add(Target(panel,note,store.Previous,true));
        var check=Option("\uE72C","查找新版本","",delegate{});
        panel.Children.Add(check);
        check.Click+=async delegate{
            panel.IsEnabled=false;
            note.Text="正在查找…";
            try{
                using(var http=new HttpClient()){
                    http.DefaultRequestHeaders.UserAgent.ParseAdd("NextTrainer-Desktop/1.0");
                    http.Timeout=TimeSpan.FromSeconds(15);
                    var next=Latest(await http.GetStringAsync("https://api.github.com/repos/"+Repo+"/releases/latest"),store.Active);
                    if(next==null){note.Text="当前已是最新版本";return;}
                    if(store.Previous!=null && next.Digest==store.Previous.Digest){
                        note.Text="最新版本已在本地";return;
                    }
                    panel.Children.Remove(check);
                    panel.Children.Insert(1,Target(panel,note,next,false));
                    note.Text="";
                }
            }catch(Exception e){
                Log(e.ToString());
                note.Text=e is IOException?e.Message:"无法获取版本，请稍后重试";
            }finally{panel.IsEnabled=true;}
        };
    }
    Button Target(StackPanel panel,TextBlock note,ReleaseId id,bool local){
        var row=Option(local?"\uE81C":"\uE896",id.Tag,local?"本地版本":"下载并切换",delegate{});
        row.Click+=async delegate{await ChangeVersion(panel,note,id,local);};
        return row;
    }
}
