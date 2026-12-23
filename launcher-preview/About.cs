using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Web.WebView2.Core;
using IOPath=System.IO.Path;

partial class Preview {
    bool aboutPage;

    // Never copy log lines or free-form exception messages into the report.
    static string EventSummary(string path){
        if(!File.Exists(path))return "暂无日志";
        try{
            using(var file=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite | FileShare.Delete)){
                file.Position=Math.Max(0,file.Length-65536);
                var bytes=new byte[65536];
                string tail=Encoding.UTF8.GetString(bytes,0,file.Read(bytes,0,bytes.Length));
                var result=new StringBuilder();
                foreach(string key in new[]{"Server ready","Workspace loaded","Launcher check:",
                    "TimeoutException","HttpRequestException","UnauthorizedAccessException",
                    "IOException","InvalidDataException","WebView2RuntimeNotFoundException",
                    "OutOfMemoryError","空间不足"}){
                    int count=Regex.Matches(tail,Regex.Escape(key)).Count;
                    if(count>0)result.AppendLine(key+" × "+count);
                }
                return result.Length==0?"未匹配已知事件":result.ToString().TrimEnd();
            }
        }catch(IOException){return "日志不可读";}
        catch(UnauthorizedAccessException){return "日志不可读";}
    }
    static string SafeVersion(string value){
        return Regex.IsMatch(value??"",@"\Av?\d+(\.\d+){2,3}(-dev)?\z")?value:"未知";
    }
    string Report(){
        var data=new StringBuilder();
        data.AppendLine("Next Trainer  "+SafeVersion(CurrentVersion())+"   启动器 "+SafeVersion(BundleTag));
        data.AppendLine("Windows "+Environment.OSVersion.Version+"   CLR "+Environment.Version);
        string web="未检测到";
        try{web=SafeVersion(CoreWebView2Environment.GetAvailableBrowserVersionString(null));}
        catch(Exception){}
        data.AppendLine("WebView2 "+web);
        data.AppendLine("内置 Python "+(File.Exists(IOPath.Combine(Folder,@".python\python.exe"))?"存在":"缺失")+
            "   扩展 "+(File.Exists(IOPath.Combine(Folder,".extras-enabled"))?"已启用":"未启用"));
        long free=DiskSpace.Available(Folder);
        data.AppendLine("安装盘可用 "+(free<0?"未知":DiskSpace.Format(free)));
        data.AppendLine("近期事件统计（末尾 64 KiB）");
        data.Append(EventSummary(IOPath.Combine(Folder,"desktop.log")));
        return data.ToString();
    }
    void About(StackPanel center){
        center.Width=316;
        center.Children.Add(Label("诊断预览 · 仅保存下方内容，不自动上传",12,Muted));
        var preview=new TextBox{Text=Report(),IsReadOnly=true,TextWrapping=TextWrapping.Wrap,
            Height=132,Margin=new Thickness(0,6,0,8),Padding=new Thickness(8),BorderThickness=new Thickness(0),
            Background=ColorOf(dark?"#303037":"#FDFDFE"),Foreground=ColorOf(Ink),
            VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
        center.Children.Add(preview);
        var actions=Line();
        Action<string,Action> add=(name,fn)=>{
            var button=Btn(Label(name,13,Ink),delegate{
                try{fn();}catch(Exception){MessageBox.Show(this,"操作失败，请检查权限后重试。","Next Trainer");}
            });
            button.Width=105;actions.Children.Add(button);
        };
        add("导出诊断",delegate{
            var dialog=new Microsoft.Win32.SaveFileDialog{FileName="NextTrainer-diagnostics.txt",
                DefaultExt=".txt",Filter="文本文件|*.txt",OverwritePrompt=true};
            if(dialog.ShowDialog(this)==true)File.WriteAllText(dialog.FileName,preview.Text,Encoding.UTF8);
        });
        add("更新日志",delegate{OpenProject("releases");});
        add("问题反馈",delegate{OpenProject("issues/new/choose");});
        center.Children.Add(actions);
    }
    static void OpenProject(string page){
        Process.Start(new ProcessStartInfo("https://github.com/"+Repo+"/"+page){UseShellExecute=true});
    }
}
