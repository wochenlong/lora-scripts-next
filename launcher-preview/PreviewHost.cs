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
    const string Origin="http://127.0.0.1:28000/";
    static string Folder=AppDomain.CurrentDomain.BaseDirectory;
    static string SourceRoot(){
        string root=Environment.GetEnvironmentVariable("NEXT_TRAINER_ROOT");
        if(!String.IsNullOrEmpty(root))return Path.GetFullPath(root);
        foreach(string path in new[]{"..",@"..\..\..\lora-scripts-next"}){
            string dir=Path.GetFullPath(Path.Combine(Folder,path));
            if(File.Exists(Path.Combine(dir,@"venv\Scripts\python.exe")))return dir;
        }
        throw new DirectoryNotFoundException("请配置 NEXT_TRAINER_ROOT 指向训练器源码目录");
    }
    string failure="启动超时";
    bool smoke,closed;
    WebView2 view;
    Process server;
    static void Log(string text){
        try{File.AppendAllText(Path.Combine(Folder,"desktop.log"),DateTime.Now+" "+text+Environment.NewLine);}catch(IOException){}
    }
    static async Task<bool> Ready(HttpClient http){
        string html;
        try{html=await http.GetStringAsync(Origin);}
        catch(HttpRequestException){return false;}
        catch(TaskCanceledException){return false;}
        if(!html.Contains("Next Trainer")||!html.Contains("id=\"app\""))
            throw new IOException("端口 28000 被其他应用占用");
        return true;
    }
    async Task EnsureServer(){
        using(var http=new HttpClient(new HttpClientHandler{UseProxy=false,AllowAutoRedirect=false})){
            http.Timeout=TimeSpan.FromSeconds(2);
            if(await Ready(http))return;
            if(closed)return;
            if(server==null||server.HasExited){
                string root=SourceRoot();
                var info=new ProcessStartInfo(Path.Combine(root,@"venv\Scripts\python.exe"),
                    "gui.py --host 127.0.0.1 --port 28000 --port-conflict error --no-open-browser --skip-prepare-environment --skip-prepare-onnxruntime --disable-tensorboard --disable-train-monitor"){
                    WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true};
                info.EnvironmentVariables["PYTHONUTF8"]="1";
                server=Process.Start(info);
                Log("Local server PID "+server.Id+" in "+root);
            }
            var time=Stopwatch.StartNew();
            while(!closed && time.Elapsed.TotalSeconds<150){
                await Task.Delay(350);
                if(await Ready(http))return;
                if(server.HasExited)throw new IOException("训练服务启动失败，退出码 "+server.ExitCode);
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
            string dist=Path.GetFullPath(Path.Combine(Folder,@"..\frontend\dist"));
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
            await core.AddScriptToExecuteOnDocumentCreatedAsync("if(location.origin==='http://127.0.0.1:28000' && window===top) window.__NEXT_TRAINER_DESKTOP__=true; if(window.__NEXT_TRAINER_DESKTOP__) localStorage.setItem('vuepress-color-scheme','"+(dark?"dark":"light")+"');");
            var nav=new TaskCompletionSource<bool>();
            core.NavigationCompleted+=(sender,e)=>nav.TrySetResult(e.IsSuccess);
            core.Navigate(Origin+"training");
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
            if(smoke){
                await Task.Delay(1800);
                for(int i=0;i<45;i++){
                    if(await core.ExecuteScriptAsync("document.body.innerText.includes('状态未知') || document.body.innerText.length < 350")=="false")break;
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
        var app=new Application();var w=new Preview();
        w.smoke=Array.IndexOf(args,"--smoke")>=0;
        w.Closed+=delegate{w.closed=true;if(w.view!=null)w.view.Dispose();};
        if(w.smoke)w.Loaded+=delegate{w.launch.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));};
        app.Run(w);
    }
}