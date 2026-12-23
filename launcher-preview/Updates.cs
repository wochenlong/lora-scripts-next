using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Collections.Generic;
using System.Linq;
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
        public string body{get;set;}
        public bool draft{get;set;}
        public bool prerelease{get;set;}
        public string tag_name{get;set;}
        public Asset[] assets{get;set;}
    }
    class Transfer {
        public Asset File;
        public long Size;
        public string OfflineRoot;
        public ReleaseId Source;
    }
    readonly Dictionary<ReleaseId,Transfer> transfers=new Dictionary<ReleaseId,Transfer>();
    static bool Valid(Asset asset){
        return asset!=null && asset.size>0 && asset.size<=100000000 &&
            Regex.IsMatch(asset.digest??"",@"\Asha256:[a-fA-F0-9]{64}\z");
    }
    readonly HashSet<string> previews=new HashSet<string>();
    IEnumerable<ReleaseId> Candidates(Release[] releases,List<ReleaseId> local,string offlineRoot=null){
        foreach(var r in releases){
            if(r==null || r.draft ||
               !Regex.IsMatch(r.tag_name??"", @"\Av?\d+\.\d+\.\d+\z"))continue;
            Version parsed;
            if(!Version.TryParse(r.tag_name.TrimStart('v'),out parsed))continue;
            var asset=Array.Find(r.assets??new Asset[0],x=>x!=null && x.name==Package);
            if(!Valid(asset))continue;
            var id=new ReleaseId(r.tag_name,asset.digest.Substring(7));
            if(r.prerelease)previews.Add(id.Digest);
            var plan=new Transfer{File=asset,Size=asset.size};
            foreach(var source in local){
                string name="NextTrainer-from-"+source.Digest.ToLowerInvariant()+".gz";
                var patch=Array.Find(r.assets,x=>Valid(x) && x.name==name);
                if(patch!=null && patch.size<plan.File.size)plan=new Transfer{File=patch,Source=source,Size=asset.size};
            }
            plan.OfflineRoot=offlineRoot;
            transfers[id]=plan;
            yield return id;
        }
    }
    static readonly string Boot=Environment.GetEnvironmentVariable("NEXT_TRAINER_BOOTSTRAP");
    static VersionStore Versions(){return new VersionStore(Folder);}
    string CurrentVersion(){
        var id=Portable?Versions().Active:null;
        if(id!=null)return id.Tag;
        try {
            string version=File.ReadAllText(System.IO.Path.Combine(SourceRoot(),"VERSION")).Trim();
            if(Regex.IsMatch(version,@"\Av?\d+\.\d+\.\d+(?:-[\w.-]+)?\z"))
                return "v"+version.TrimStart('v');
        } catch(IOException){} catch(UnauthorizedAccessException){}
        return "未知";
    }
    static void Rebuild(Stream source,string patch,string output,long size){
        using(var input=File.OpenRead(patch))
        using(var gzip=new GZipStream(input,CompressionMode.Decompress))
        using(var reader=new BinaryReader(gzip))
        using(var dest=new FileStream(output,FileMode.CreateNew,FileAccess.Write)){
            if(reader.ReadInt32()!=0x3144544E)throw new InvalidDataException("增量格式错误");
            byte[] buffer=new byte[131072];
            int records=0;
            while(dest.Length<size){
                int offset=reader.ReadInt32(),left=reader.ReadInt32();
                if(++records>200000 || offset< -1 || left<=0 || left>size-dest.Length)
                    throw new InvalidDataException("增量内容无效");
                Stream from=gzip;
                if(offset>=0){source.Position=offset;from=source;}
                while(left>0){
                    int n=from.Read(buffer,0,Math.Min(left,buffer.Length));
                    if(n==0)throw new EndOfStreamException();
                    dest.Write(buffer,0,n);left-=n;
                }
            }
        }
    }
    static string Mirror(){
        string value=Environment.GetEnvironmentVariable("NEXT_TRAINER_UPDATE_MIRROR");
        Uri uri;
        if(!Uri.TryCreate(value,UriKind.Absolute,out uri) || uri.Scheme!="https" ||
           uri.UserInfo!="" || uri.Query!="" || uri.Fragment!="")return null;
        return uri.AbsoluteUri.TrimEnd('/')+"/";
    }
    static async Task FetchAsset(HttpClient client,string url,string tmp,Transfer plan,IProgress<int> progress){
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
                        if(count>plan.File.size)throw new IOException("更新包超过大小限制。");
                        output.Write(block,0,n);
                        int percent=length>0?(int)(count*100/length):0;
                        if(percent!=last){progress.Report(percent);last=percent;}
                    }
                }
            }

    }
    async Task Download(HttpClient client,VersionStore store,ReleaseId next,IProgress<int> progress){
        var plan=transfers[next];
        string file=store.Archive(next);
        string tmp=System.IO.Path.Combine(store.Root,System.IO.Path.GetRandomFileName());
        try{
            if(plan.OfflineRoot!=null){
                var path=System.IO.Path.Combine(plan.OfflineRoot,next.Tag,plan.File.name);
                if(new FileInfo(path).Length!=plan.File.size)throw new IOException("离线包大小不符");
                await Task.Run(()=>File.Copy(path,tmp));
            }else{
                var suffix=next.Tag+"/"+plan.File.name;
                var github="https://github.com/"+Repo+"/releases/download/";
                var mirror=Mirror();
                bool fallback=false;
                try{await FetchAsset(client,(mirror??github)+suffix,tmp,plan,progress);}
                catch(Exception e){
                    if(mirror==null)throw;
                    Log(e.ToString());
                    if(File.Exists(tmp))File.Delete(tmp);
                    fallback=true;
                }
                if(fallback)await FetchAsset(client,github+suffix,tmp,plan,progress);
            }
            if(plan.Source!=null){
                string patch=tmp;
                tmp+=".zip";
                try{
                    await Task.Run(delegate{
                        using(var input=File.OpenRead(patch))
                            if(ReleaseId.Hash(input)!=plan.File.digest.Substring(7).ToUpperInvariant())
                                throw new IOException("增量包校验失败");
                        string archive=store.Archive(plan.Source);
                        using(var source=File.Exists(archive)?File.OpenRead(archive):
                            System.Reflection.Assembly.LoadFile(Boot).GetManifestResourceStream("app.zip"))
                            Rebuild(source,patch,tmp,plan.Size);
                    });
                }finally{File.Delete(patch);}
            }
            using(var stream=File.OpenRead(tmp))
                if(ReleaseId.Hash(stream)!=next.Digest)throw new IOException("更新包校验失败，当前版本未改变。");
            if(File.Exists(file))AtomicFile.Replace(tmp,file,null);
            else File.Move(tmp,file);
        }finally{if(File.Exists(tmp))File.Delete(tmp);}
    }
    TaskCompletionSource<bool> decision;
    async Task<bool> ConfirmInline(string title,string message,string action,string cancel="取消"){
        if(closed || decision!=null)return false;
        var result=new TaskCompletionSource<bool>();
        decision=result;
        var previous=page.Children[0];
        var oldGear=gear.IsEnabled;
        var oldTheme=theme.IsEnabled;
        var body=new StackPanel{Width=326,HorizontalAlignment=HorizontalAlignment.Center,
            VerticalAlignment=VerticalAlignment.Center};
        var icon=Glyph(action=="立即重启"?"\uE777":"\uE895");
        icon.FontSize=23;
        icon.HorizontalAlignment=HorizontalAlignment.Center;
        icon.Foreground=ColorOf(dark?"#F0AACF":"#AD547F");
        body.Children.Add(new Border{Width=48,Height=48,CornerRadius=new CornerRadius(24),
            Background=ColorOf(dark?"#493443":"#F3E6EE"),Child=icon});
        var heading=Label(title,21,Ink,true);
        heading.TextAlignment=TextAlignment.Center;
        heading.Margin=new Thickness(0,15,0,8);
        body.Children.Add(heading);
        var copy=Label(message,13,Muted);
        copy.LineHeight=21;
        copy.TextAlignment=TextAlignment.Center;
        copy.TextWrapping=TextWrapping.Wrap;
        body.Children.Add(copy);
        var no=Btn(Label(cancel,13,Ink),delegate{result.TrySetResult(false);},
            dark?"#34343C":"#E7E7EC",dark?"#414149":"#DEDEE5",18);
        var yes=Btn(Label(action,13,"#FFFFFF",true),delegate{result.TrySetResult(true);},
            dark?"#A65380":"#A34E79",dark?"#BA6391":"#923F6B",18);
        no.Width=96;yes.Width=118;
        no.Height=yes.Height=36;
        yes.Margin=new Thickness(10,0,0,0);
        var actions=Line(no,yes);
        actions.HorizontalAlignment=HorizontalAlignment.Center;
        actions.Margin=new Thickness(0,24,0,0);
        body.Children.Add(actions);
        previous.Visibility=Visibility.Collapsed;
        page.Children.Add(body);
        gear.IsEnabled=true;
        theme.IsEnabled=false;
        System.Windows.Input.KeyEventHandler key=delegate(object sender,System.Windows.Input.KeyEventArgs e){
            if(e.Key==System.Windows.Input.Key.Escape){e.Handled=true;result.TrySetResult(false);}
        };
        EventHandler close=delegate{result.TrySetResult(false);};
        PreviewKeyDown+=key;Closed+=close;
        no.Focus();
        try{return await result.Task;}
        finally{
            PreviewKeyDown-=key;Closed-=close;
            page.Children.Remove(body);
            previous.Visibility=Visibility.Visible;
            decision=null;
            gear.IsEnabled=oldGear;
            theme.IsEnabled=oldTheme;
        }
    }

    async Task ChangeVersion(StackPanel panel,TextBlock note,ReleaseId next,bool local){
        panel.IsEnabled=theme.IsEnabled=gear.IsEnabled=false;
        try{
            var store=Versions();
            using(var http=new HttpClient()){
                if(!local)http.DefaultRequestHeaders.UserAgent.ParseAdd("NextTrainer-Desktop/1.0");
                bool offline=!local && transfers[next].OfflineRoot!=null;
                string prompt=offline?"离线包会运行程序代码，请确认来源可信。":"本地模型、数据集和配置将保留。";
                if(previews.Contains(next.Digest))prompt="这是预览版，建议先备份重要配置。\n"+prompt;
                if(!await ConfirmInline("切换到 "+next.Tag+"？",prompt,local || offline?"确认切换":"下载并切换"))return;
                if(!local)DiskSpace.Require(Folder,3*transfers[next].Size+128*DiskSpace.MiB);
                if(!local){
                    note.Text=offline?"正在校验离线包…":"正在下载…";
                    var progress=new Progress<int>(p=>note.Text="正在下载  "+p+"%");
                    var plan=transfers[next];
                    bool retryFull=false;
                    try{await Download(http,store,next,progress);}
                    catch(Exception error){
                        if(plan.Source==null || closed)throw;
                        Log(error.ToString());
                        retryFull=true;
                    }
                    if(retryFull){
                        if(!await ConfirmInline("增量更新失败","完整包约 "+(plan.Size/1000000.0).ToString("0.0")+" MB，是否继续？",offline?"使用完整包":"下载完整包")){note.Text="已取消";return;}
                        transfers[next]=new Transfer{File=new Asset{name=Package,size=plan.Size},Size=plan.Size,OfflineRoot=plan.OfflineRoot};
                        try{await Download(http,store,next,progress);}
                        finally{transfers[next]=plan;}
                    }
                }
            }
            if(closed)return;
            foreach(var id in new[]{store.Active,store.Previous,next})
                if(id!=null)File.WriteAllText(System.IO.Path.Combine(store.Root,id.Digest+".version"),id.ToString());
            store.Pending=next;store.Save();
            Display();
            if(File.Exists(Boot) && await ConfirmInline(next.Tag+" 已就绪","重启启动器后即可使用新版本。","立即重启","稍后")){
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
        var title=Label(aboutPage?"关于与反馈":updatePage?"启动器更新":versionPage?"切换训练器版本":"设置",20,Ink,true);
        title.Margin=new Thickness(4,0,0,16);
        center.Children.Add(title);
        if(!Portable){
            center.Children.Add(Label("关闭窗口后，本地服务继续运行",14,Muted));return;
        }
        if(aboutPage){About(center);return;}
        if(updatePage){LauncherSettings(center);return;}
        var panel=new StackPanel();
        center.Children.Add(new Border{Child=panel,Width=316,Padding=new Thickness(5),
            CornerRadius=new CornerRadius(15),Background=ColorOf(dark?"#303037":"#FDFDFE")});
        var store=Versions();
        if(!versionPage){
            if(File.Exists(Boot))panel.Children.Add(Option("\uE777","启动器更新",available==null?"检查更新":available.tag_name,delegate{updatePage=true;Display();}));
            if(store.Active!=null)panel.Children.Add(Option("\uE895","切换训练器版本",store.Active.Tag,delegate{versionPage=true;Display();}));
            panel.Children.Add(Option("\uE768","启动模式","重新选择",delegate{
                settings=false;setup=true;loading=true;failed=false;Display();
            }));
            var extras=Option("\uE74C","安装扩展","打标、图表、魔搭",delegate{});
            var status=Label("",12,Muted);
            status.Margin=new Thickness(5,10,0,0);
            center.Children.Add(status);
            status.Visibility=Visibility.Collapsed;
            extras.Click+=async delegate{
                var content=extras.Content;
                center.IsEnabled=false;
                status.Text="";
                await InstallExtras(extras);
                status.Text=extras.Content as string;
                status.Visibility=Visibility.Visible;
                extras.Content=content;
                center.IsEnabled=true;
            };
            panel.Children.Add(extras);
            if(File.Exists(Boot)){
                var repair=Option("\uE90F","修复环境","",delegate{});
                repair.Click+=async delegate{
                    status.Visibility=Visibility.Visible;
                    if(OwnServer(System.IO.Path.Combine(Folder,"server.pid"))){
                        status.Text="后台服务仍在运行，请等任务结束后重试";
                        return;
                    }
                    if(!await ConfirmInline("修复环境？","将重启启动器，校验核心文件和已安装的扩展。","重启并修复"))return;
                    try{
                        Process.Start(new ProcessStartInfo(Boot,"--wait "+Process.GetCurrentProcess().Id+" --repair"){UseShellExecute=false});
                        Close();
                    }catch(Exception e){Log(e.ToString());status.Text="无法启动修复";}
                };
                panel.Children.Add(repair);
            }
            panel.Children.Add(Option("\uE946","关于与反馈","导出诊断",delegate{aboutPage=true;Display();}));
            foreach(FrameworkElement item in panel.Children)item.Height=34;
            return;
        }
        var note=Label("",12,Muted);
        note.Margin=new Thickness(5,10,0,0);
        center.Children.Add(note);
        if(store.Pending!=null){
            panel.Children.Add(Option("\uE823",store.Pending.Tag,"取消切换",delegate{
                try{store.Pending=null;store.Save();Display();}
                catch(Exception e){Log(e.ToString());note.Text="取消失败，请重试";}
            }));
            note.Text="本地服务退出后，下次启动时切换";
            return;
        }
        transfers.Clear();
        previews.Clear();
        center.Children.Remove(note);
        var list=new StackPanel();
        panel.Children.Add(new ScrollViewer{Content=list,Height=152,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
        var footer=new Grid{Margin=new Thickness(4,12,4,0)};
        note.Margin=new Thickness(0);
        footer.Children.Add(note);
        center.Children.Add(footer);
        var local=new List<ReleaseId>{store.Active};
        try{
            var marker=System.IO.Path.Combine(Folder,".core-version");
            string bundled=File.Exists(marker)?File.ReadAllText(marker):"";
            if(store.Previous!=null && (store.Previous.Digest==bundled || File.Exists(store.Archive(store.Previous))))local.Add(store.Previous);
            foreach(var file in Directory.EnumerateFiles(store.Root,"*.version")){
                ReleaseId id;
                try{id=ReleaseId.Parse(File.ReadAllText(file));}catch(Exception){continue;}
                if(id!=null && (id.Digest==bundled || File.Exists(store.Archive(id))))local.Add(id);
            }
        }catch(IOException e){Log(e.ToString());}
        catch(UnauthorizedAccessException e){Log(e.ToString());}
        ReleaseId selected=store.Active;
        var apply=Btn(null,delegate{},"Transparent",dark?"#48404B":"#F0E3EC",16);
        apply.Height=33;apply.Width=110;
        apply.HorizontalAlignment=HorizontalAlignment.Right;
        footer.Children.Add(apply);
        apply.Click+=async delegate{
            if(selected==store.Active)return;
            footer.IsEnabled=false;
            note.Text="";
            try{await ChangeVersion(panel,note,selected,local.Contains(selected));}
            finally{footer.IsEnabled=true;}
        };
        Action refresh=null;
        var choices=new List<Action>();
        refresh=delegate{
            foreach(var update in choices)update();
            note.Text=local.Contains(selected) || transfers[selected].OfflineRoot!=null?"":"需下载 "+Math.Max(0.01,transfers[selected].File.size/1000000.0).ToString("0.##")+" MB";
            apply.IsEnabled=selected!=store.Active;
            apply.Background=ColorOf(apply.IsEnabled?(dark?"#573C52":"#F3E1ED"):(dark?"#323239":"#EAE9EE"));
            apply.Content=Label(!apply.IsEnabled?"当前版本":local.Contains(selected) || transfers[selected].OfflineRoot!=null?"切换版本":"下载并切换",13,
                apply.IsEnabled?(dark?"#F8BFDD":"#914269"):Muted,true);
        };
        Action<IEnumerable<ReleaseId>> render=delegate(IEnumerable<ReleaseId> online){
            list.Children.Clear();choices.Clear();
            var all=local.Concat(online).GroupBy(x=>x.Tag.TrimStart('v')).Select(g=>g.First())
                .OrderByDescending(x=>new Version(x.Tag.TrimStart('v').Split('-')[0])).ThenBy(x=>x.Tag.EndsWith("-dev"));
            foreach(var item in all){
                var id=item;
                var line=new Grid{Width=252};
                var mark=Glyph("\uE73E");
                mark.FontSize=13;mark.HorizontalAlignment=HorizontalAlignment.Left;
                mark.Foreground=ColorOf(dark?"#EFAACD":"#A65380");
                line.Children.Add(mark);
                var name=Label(id.Tag,14,Ink,true);
                name.Margin=new Thickness(26,0,0,0);
                line.Children.Add(name);
                var detail=Label(id==store.Active?"使用中":previews.Contains(id.Digest)?"预览版":"",12,Muted);
                detail.HorizontalAlignment=HorizontalAlignment.Right;
                line.Children.Add(detail);
                var button=Btn(line,delegate{selected=id;refresh();},"Transparent",dark?"#413C46":"#F5EFF4");
                button.Height=38;
                choices.Add(delegate{
                    mark.Visibility=selected==id?Visibility.Visible:Visibility.Hidden;
                    button.Background=ColorOf(selected==id?(dark?"#483746":"#F7EDF4"):"Transparent");
                });
                list.Children.Add(button);
            }
            refresh();
        };
        render(new ReleaseId[0]);
        var offline=Btn(Label("离线包",12,Muted),delegate{});
        offline.Width=62;offline.Height=28;
        offline.HorizontalAlignment=HorizontalAlignment.Right;
        offline.Margin=new Thickness(0,0,0,12);
        var heading=new Grid();
        center.Children.Remove(title);
        heading.Children.Add(title);heading.Children.Add(offline);
        center.Children.Insert(0,heading);
        bool manual=false;
        offline.Click+=delegate{
            if(!panel.IsEnabled)return;
            var dialog=new Microsoft.Win32.OpenFileDialog{Title="选择可信来源的离线版本清单",Filter="版本清单|releases.json"};
            if(dialog.ShowDialog(this)!=true)return;
            try{
                if(new FileInfo(dialog.FileName).Length>8388608)throw new IOException("清单过大");
                var batch=new JavaScriptSerializer{MaxJsonLength=8388608}.Deserialize<Release[]>(File.ReadAllText(dialog.FileName));
                var items=Candidates(batch,local,System.IO.Path.GetDirectoryName(dialog.FileName)).ToList();
                if(items.Count==0)throw new IOException("没有可用版本");
                manual=true;
                selected=store.Active;
                render(items);
                note.Text="已载入离线包";
            }catch(Exception e){Log(e.ToString());note.Text="离线清单无效";}
        };
        bool loadingVersions=false;
        list.Loaded+=async delegate{
            if(loadingVersions)return;
            loadingVersions=true;
            note.Text="正在获取版本…";
            try{
                var online=new List<ReleaseId>();
                using(var http=new HttpClient()){
                    http.DefaultRequestHeaders.UserAgent.ParseAdd("NextTrainer-Desktop/1.0");
                    http.MaxResponseContentBufferSize=8388608;
                    http.Timeout=TimeSpan.FromSeconds(9);
                    if(Mirror()!=null){
                        try{
                            string index=await http.GetStringAsync(Mirror()+"releases.json");
                            if(manual || !list.IsLoaded || !panel.IsEnabled)return;
                            online.AddRange(Candidates(new JavaScriptSerializer{MaxJsonLength=8388608}.Deserialize<Release[]>(index),local));
                        }catch(Exception e){Log(e.ToString());online.Clear();}
                    }
                    if(online.Count==0)for(int n=1;list.IsLoaded && panel.IsEnabled;n++){
                        string json=await http.GetStringAsync("https://api.github.com/repos/"+Repo+"/releases?per_page=50&page="+n);
                        if(manual || !list.IsLoaded || !panel.IsEnabled)return;
                        var batch=new JavaScriptSerializer{MaxJsonLength=8388608}.Deserialize<Release[]>(json);
                        online.AddRange(Candidates(batch,local));
                        if(batch.Length<50)break;
                    }
                }
                if(manual || !panel.IsEnabled)return;
                render(online);
                if(online.Count==0 && selected==store.Active)note.Text="暂无可下载版本";
            }catch(Exception e){
                Log(e.ToString());
                if(!manual && panel.IsEnabled)note.Text="联网失败，可用离线包";
            }
        };
    }
}
