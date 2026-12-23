using System;
using System.IO;
using System.Diagnostics;
using System.Net.Http;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Shell;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.Wpf;

partial class Preview {

    static string Folder=AppDomain.CurrentDomain.BaseDirectory;
    static readonly bool Portable=File.Exists(Path.Combine(Folder,"core.json"));
    static readonly int Port=Portable?28081:28000;
    static readonly string Origin="http://127.0.0.1:"+Port+"/";
    static string SourceRoot(){
        if(Portable)return Folder;
        string root=Environment.GetEnvironmentVariable("NEXT_TRAINER_ROOT");
        if(!String.IsNullOrEmpty(root))return Path.GetFullPath(root);
        foreach(string path in new[]{"..",@"..\..\..\lora-scripts-next"}){
            string dir=Path.GetFullPath(Path.Combine(Folder,path));
            if(File.Exists(Path.Combine(dir,@"venv\Scripts\python.exe")))return dir;
        }
        throw new DirectoryNotFoundException("请配置 NEXT_TRAINER_ROOT 指向训练器源码目录");
    }
    string failure="启动超时";
    bool smoke,closed,setup;
    WebView2 view;
    Process server;
    static void Log(string text){
        try{File.AppendAllText(Path.Combine(Folder,"desktop.log"),DateTime.Now+" "+text+Environment.NewLine);}catch(IOException){}catch(UnauthorizedAccessException){}
    }
    static async Task<bool> Ready(HttpClient http){
        string html;
        try{html=await http.GetStringAsync(Origin);}
        catch(HttpRequestException){return false;}
        catch(TaskCanceledException){return false;}
        if(!html.Contains("Next Trainer")||!html.Contains("id=\"app\""))
            throw new IOException("端口 "+Port+" 被其他应用占用");
        return true;
    }
    static bool OwnServer(string path){
        try{
            using(var p=Process.GetProcessById(int.Parse(File.ReadAllText(path))))
                return String.Equals(p.MainModule.FileName,Path.Combine(Folder,@".python\python.exe"),StringComparison.OrdinalIgnoreCase);
        }catch(Exception){return false;}
    }
    ProcessStartInfo Python(string args){
        string root=SourceRoot();
        var info=new ProcessStartInfo(Path.Combine(root,Portable?@".python\python.exe":@"venv\Scripts\python.exe"),args){
            WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true};
        info.EnvironmentVariables["PYTHONUTF8"]="1";
        if(Portable){
            foreach(string key in new[]{"PYTHONHOME","PYTHONPATH","VIRTUAL_ENV","NEXT_TRAINER_ROOT","MIKAZUKI_FRONTEND_DIST"})
                info.EnvironmentVariables.Remove(key);
            info.EnvironmentVariables["PYTHONNOUSERSITE"]="1";
            info.EnvironmentVariables["NEXT_TRAINER_AUTO_SOURCES"]="1";
            foreach(string key in new[]{"UV_SYSTEM_CERTS","UV_HTTP_TIMEOUT","UV_HTTP_RETRIES","UV_CONCURRENT_DOWNLOADS"}){
                if(!info.EnvironmentVariables.ContainsKey(key))
                    info.EnvironmentVariables[key]=key=="UV_SYSTEM_CERTS"?"true":key=="UV_HTTP_TIMEOUT"?"90":"2";
            }
            info.EnvironmentVariables["PATH"]=Path.Combine(root,@".python\Scripts")+";"+Path.Combine(root,".python")+";"+info.EnvironmentVariables["PATH"];
        }
        return info;
    }
    static void ReleaseServer(){
        if(!Portable)return;
        try{
            var pid=Path.Combine(Folder,"server.pid");
            if(OwnServer(pid))File.WriteAllText(Path.Combine(Folder,".stop-"+int.Parse(File.ReadAllText(pid))),"");
        }catch(Exception e){Log(e.Message);}
    }
    async Task InstallExtras(Button button){
        bool restart=File.Exists(Path.Combine(Folder,"server.pid")) && OwnServer(Path.Combine(Folder,"server.pid"));
        if(restart){
            MessageBox.Show(this,"请等待后台任务结束，再安装或修复扩展。","Next Trainer");
            return;
        }
        button.IsEnabled=gear.IsEnabled=theme.IsEnabled=false;
        button.Content="正在安装，请稍候…";
        try{
            DiskSpace.Require(Folder,512*DiskSpace.MiB);
            var info=Python("-I packages.py");
            info.RedirectStandardError=true;
            info.RedirectStandardOutput=true;
            using(var proc=Process.Start(info)){
                var errors=proc.StandardError.ReadToEndAsync();
                string line;
                while((line=await proc.StandardOutput.ReadLineAsync())!=null){
                    if(line.StartsWith("PROGRESS "))button.Content="安装扩展  "+line.Substring(9);
                    else Log(line);
                }
                await Task.Run(()=>proc.WaitForExit());
                Log(await errors);
                if(proc.ExitCode!=0)throw new IOException("请检查网络并重试，详情见 desktop.log");
            }
            button.Content="扩展已就绪";
        }catch(Exception ex){button.Content="重试安装";MessageBox.Show(ex.Message);}
        finally{button.IsEnabled=gear.IsEnabled=theme.IsEnabled=true;}
    }
    async Task EnsureServer(){
        using(var http=new HttpClient(new HttpClientHandler{UseProxy=false,AllowAutoRedirect=false})){
            http.Timeout=TimeSpan.FromSeconds(2);
            if(await Ready(http)){
                if(Portable){
                    var pidFile=Path.Combine(Folder,"server.pid");
                    if(!File.Exists(pidFile) || !OwnServer(pidFile))throw new IOException("端口已被其他训练器占用");
                }
                if(Portable){
                    string id=int.Parse(File.ReadAllText(Path.Combine(Folder,"server.pid"))).ToString();
                    File.Delete(Path.Combine(Folder,".stop-"+id));
                }
                return;
            }
            if(closed)return;
            if(server==null||server.HasExited){
                var info=Python("gui.py --host 127.0.0.1 --port "+Port+" --port-conflict error --no-open-browser --skip-prepare-environment --skip-prepare-onnxruntime --disable-tensorboard --disable-train-monitor");
                if(Portable)info.EnvironmentVariables["NEXT_TRAINER_DESKTOP_SERVICE"]="1";
                server=Process.Start(info);
                if(Portable)File.WriteAllText(Path.Combine(Folder,"server.pid"),server.Id.ToString());
                Log("Local server PID "+server.Id+" in "+info.WorkingDirectory);
            }
            var time=Stopwatch.StartNew();
            while(!closed && time.Elapsed.TotalSeconds<150){
                await Task.Delay(350);
                if(await Ready(http))return;
                if(server.HasExited){
                    if(Portable)File.WriteAllText(Path.Combine(Folder,".repair-core"),"");
                    throw new IOException(Portable?"服务启动失败，重开启动器将校验核心文件":"训练服务启动失败，退出码 "+server.ExitCode);
                }
            }
            throw new TimeoutException("训练服务启动超时");
        }
    }
    void Fill(double target,int milliseconds){
        var animation=new System.Windows.Media.Animation.DoubleAnimation((double)activeRing.GetValue(ProgressRing.ValueProperty),target,TimeSpan.FromMilliseconds(milliseconds)){DecelerationRatio=.4};
        activeRing.BeginAnimation(ProgressRing.ValueProperty,animation);
    }
    void ShowModels(){
        Log("Open ModelScope");var models=new WebView2();
        var popup=new Window{Owner=this,Title="ModelScope · 魔搭",Width=Width*.92,Height=Height*.92,WindowStartupLocation=WindowStartupLocation.CenterOwner,Content=models};
        popup.Closed+=delegate{models.Dispose();};
        popup.Loaded+=async delegate{
            try{
                var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(Path.GetDirectoryName(pref),"ModelScope"));
                if(!popup.IsVisible)return;
                await models.EnsureCoreWebView2Async(env);
                var browser=models.CoreWebView2;
                browser.NavigationStarting+=(sender,e)=>{
                    Uri url;
                    if(!Uri.TryCreate(e.Uri,UriKind.Absolute,out url)||url.Scheme!="https"||!(url.Host=="modelscope.cn"||url.Host.EndsWith(".modelscope.cn",StringComparison.OrdinalIgnoreCase)))e.Cancel=true;
                };
                browser.NewWindowRequested+=(sender,e)=>{e.Handled=true;if(e.Uri.StartsWith("https://"))browser.Navigate(e.Uri);};
                browser.NavigationCompleted+=(sender,e)=>Log("ModelScope "+e.IsSuccess+" "+e.WebErrorStatus+" "+browser.DocumentTitle);
                browser.Navigate("https://www.modelscope.cn/models");
            }catch(Exception ex){Log(ex.Message);if(popup.IsVisible)popup.Content=Label("魔搭加载失败，请检查网络");}
        };
        popup.Show();
    }
    async void Enter(){
        try{
            activeRing.SetValue(ProgressRing.ValueProperty,0d);
            Fill(.62,5500);
            if(Portable){
                try{CoreWebView2Environment.GetAvailableBrowserVersionString();}
                catch(WebView2RuntimeNotFoundException){throw new IOException("请先安装 Microsoft Edge WebView2 运行时");}
            }
            await EnsureServer();
            if(closed)return;
            Log("Server ready");
            Fill(.85,1500);
            var root=(Grid)Content;
            view=new WebView2{Width=1,Height=1,HorizontalAlignment=HorizontalAlignment.Left,VerticalAlignment=VerticalAlignment.Bottom};
            root.Children.Add(view);
            var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(Path.GetDirectoryName(pref),"WebView2"));
            await view.EnsureCoreWebView2Async(env);
            var core=view.CoreWebView2;
            string dist=Path.GetFullPath(Path.Combine(Folder,Portable?@"frontend\dist":@"..\frontend\dist"));
            core.AddWebResourceRequestedFilter(Origin+"*",CoreWebView2WebResourceContext.All);
            core.WebResourceRequested+=(sender,e)=>{
                var url=new Uri(e.Request.Uri);
                var path=url.AbsolutePath;
                if(e.Request.Method!="GET"||!e.Request.Uri.StartsWith(Origin,StringComparison.OrdinalIgnoreCase))return;
                if(path=="/"||path=="/training")path="/index.html";
                else if(!path.StartsWith("/assets/",StringComparison.Ordinal))return;
                var file=Path.GetFullPath(Path.Combine(dist,path.Substring(1)));
                if(!file.StartsWith(dist+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase)||!File.Exists(file))return;
                string type;
                switch(Path.GetExtension(file)){
                    case ".html":type="text/html; charset=utf-8";break;
                    case ".css":type="text/css";break;
                    case ".js":type="text/javascript";break;
                    case ".png":type="image/png";break;
                    case ".webp":type="image/webp";break;
                    default:return;
                }
                e.Response=env.CreateWebResourceResponse(new MemoryStream(File.ReadAllBytes(file)),200,"OK","Content-Type: "+type+"\r\nCache-Control: no-store");
            };
            core.NavigationStarting+=(sender,e)=>{if(!e.Uri.StartsWith(Origin,StringComparison.OrdinalIgnoreCase))e.Cancel=true;};
            core.NewWindowRequested+=(sender,e)=>{e.Handled=true;if(e.Uri=="https://www.modelscope.cn/models")Dispatcher.BeginInvoke(new Action(ShowModels));else if(e.Uri.StartsWith(Origin,StringComparison.OrdinalIgnoreCase))core.Navigate(e.Uri);};
            await core.AddScriptToExecuteOnDocumentCreatedAsync("if(location.origin==='"+Origin.TrimEnd('/')+"' && window===top) window.__NEXT_TRAINER_DESKTOP__=true; if(window.__NEXT_TRAINER_DESKTOP__) localStorage.setItem('vuepress-color-scheme','"+(dark?"dark":"light")+"');");
            var nav=new TaskCompletionSource<bool>();
            core.NavigationCompleted+=(sender,e)=>nav.TrySetResult(e.IsSuccess);
            core.Navigate(Origin+(setup?"?setup=1":smoke || !Portable?"training":""));
            if(await Task.WhenAny(nav.Task,Task.Delay(30000))!=nav.Task||!await nav.Task)throw new IOException("训练页面载入失败");
            Fill(.95,1500);
            for(int i=0;;i++){
                if(closed)return;
                if(await core.ExecuteScriptAsync("!!document.querySelector('#app') && document.querySelector('#app').innerText.trim().length>15")=="true")break;
                if(i>=120)throw new TimeoutException("训练界面渲染超时");
                await Task.Delay(200);
            }
            Fill(1,230);
            await Task.Delay(250);
            if(closed)return;
            WindowChrome.SetWindowChrome(this,null);
            WindowStyle=WindowStyle.SingleBorderWindow;
            ResizeMode=ResizeMode.CanResize;
            Title="Next Trainer";
            var area=SystemParameters.WorkArea;
            Width=Math.Min(1380,area.Width*.92);Height=Math.Min(900,area.Height*.92);
            Left=area.Left+(area.Width-Width)/2;Top=area.Top+(area.Height-Height)/2;
            MinWidth=Math.Min(850,Width);MinHeight=Math.Min(550,Height);
            foreach(UIElement child in root.Children)if(child!=view)child.Visibility=Visibility.Collapsed;
            view.Width=view.Height=Double.NaN;
            view.HorizontalAlignment=HorizontalAlignment.Stretch;
            view.VerticalAlignment=VerticalAlignment.Stretch;
            loading=false; view.Focus();
            Log("Workspace loaded "+core.Source);
            if(smoke && setup){
                await Task.Delay(3600);
                foreach(string choice in new[]{"modes","welcome","moss","lokr","krea"}){
                    if(choice=="welcome")await core.ExecuteScriptAsync("document.querySelector('.guided').click()");
                    if(choice=="moss")await core.ExecuteScriptAsync("document.querySelector('.choices button').click()");
                    if(choice=="lokr")await core.ExecuteScriptAsync("document.querySelectorAll('.network button')[1].click()");
                    if(choice=="krea"){
                        await core.ExecuteScriptAsync("document.querySelector('.back').click()");
                        await Task.Delay(200);
                        await core.ExecuteScriptAsync("document.querySelectorAll('.choices button')[1].click()");
                    }
                    await Task.Delay(1700);
                    Log(await core.ExecuteScriptAsync("document.querySelector('.recommendation')?.innerText"));
                    using(var file=File.Create(Path.Combine(Folder,choice+".png"))) await core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,file);
                }
            }else if(smoke){
                await Task.Delay(1800);
                for(int i=0;i<45;i++){
                    if(await core.ExecuteScriptAsync("!document.querySelector('.selector-guide-toggle') || document.body.innerText.includes('状态未知')")=="false")break;
                    await Task.Delay(1000);
                }
                await core.ExecuteScriptAsync("document.querySelector('.selector-guide-toggle').click()");
                await Task.Delay(550);
                using(var file=File.Create(Path.Combine(Folder,"guide.png"))) await core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,file);
                Log("Captured");
            }
        }catch(Exception e){
            Log(e.ToString());
            if(closed)return;
            if(!loading)return;
            if(view!=null){((Grid)Content).Children.Remove(view);view.Dispose();view=null;}
            failure=e.Message;loading=false;failed=true;activeRing=null;Display();
        }
    }
    [STAThread] static void Main(string[] args){
        if(!Portable){RunWindow(args);return;}
        string key;
        using(var hash=System.Security.Cryptography.SHA256.Create())
            key=BitConverter.ToString(hash.ComputeHash(System.Text.Encoding.UTF8.GetBytes(Folder.ToUpperInvariant())));
        // Cover concurrent bootstrap starts before either window is visible.
        using(var gate=new System.Threading.Mutex(false,@"Local\NextTrainerWindow-"+key)){
            try{if(!gate.WaitOne(0))return;}
            catch(System.Threading.AbandonedMutexException){}
            try{RunWindow(args);}finally{gate.ReleaseMutex();}
        }
    }
    static void RunWindow(string[] args){
        // Legacy csc targets default to TLS 1.0. Select TLS 1.2 explicitly on .NET Framework.
        System.Net.ServicePointManager.SecurityProtocol=System.Net.SecurityProtocolType.Tls12;
        var app=new Application();var w=new Preview();
        w.setup=Array.IndexOf(args,"--setup")>=0;
        w.smoke=Array.IndexOf(args,"--smoke")>=0;
        w.Closed+=delegate{w.closed=true;if(w.view!=null)w.view.Dispose();ReleaseServer();};
        if(w.smoke)w.Loaded+=delegate{w.launch.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));};
        if(!w.smoke)w.Loaded+=w.CheckAtStartup;
        app.Run(w);
    }
}