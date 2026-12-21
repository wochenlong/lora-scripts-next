using System;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Markup;
using System.Windows.Shell;
using System.Windows.Input;

partial class Preview : Window {
    static Brush ColorOf(string hex) { return (Brush)new BrushConverter().ConvertFromString(hex); }
    static TextBlock Label(string text, double size=14, string color="#202124", bool bold=false) {
        return new TextBlock {Text=text, FontSize=size, Foreground=ColorOf(color),VerticalAlignment=VerticalAlignment.Center, FontWeight=bold?FontWeights.SemiBold:FontWeights.Normal};
    }
    static TextBlock Glyph(string glyph) {
        var t=Label(glyph,17); t.FontFamily=new FontFamily("Segoe Fluent Icons, Segoe MDL2 Assets"); return t;
    }
    Button Btn(object content, Action click, string bg="Transparent", string hover="#E7E7E7",int radius=8){
        if(dark && hover=="#E7E7E7")hover="#393940";
        var b=new Button {Content=content,Height=38,Background=ColorOf(bg),Cursor=Cursors.Hand};
        b.Template=(ControlTemplate)XamlReader.Parse(
          "<ControlTemplate xmlns='http://schemas.microsoft.com/winfx/2006/xaml/presentation' TargetType='Button'><Border Name='box' CornerRadius='"+radius+"' Background='{TemplateBinding Background}'><ContentPresenter VerticalAlignment='Center' HorizontalAlignment='Center'/></Border><ControlTemplate.Triggers><Trigger Property='IsMouseOver' Value='True'><Setter TargetName='box' Property='Background' Value='"+hover+"'/></Trigger><Trigger Property='IsPressed' Value='True'><Setter TargetName='box' Property='Opacity' Value='.65'/></Trigger></ControlTemplate.Triggers></ControlTemplate>");
        b.Click+=delegate{click();};return b;
    }
    static StackPanel Line(params UIElement[] items) {
        var p=new StackPanel{Orientation=Orientation.Horizontal};foreach(var i in items)p.Children.Add(i);return p;
    }
    static T Put<T>(Panel p,T item,double x,double y) where T:FrameworkElement {
        item.HorizontalAlignment=HorizontalAlignment.Left;item.VerticalAlignment=VerticalAlignment.Top;
        item.Margin=new Thickness(x,y,0,0);p.Children.Add(item);return item;
    }
    const int W=432,H=350;
    Grid page=new Grid();
    static readonly string pref=System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"NextTrainerPreview","theme.txt");
    bool dark;
    Button theme;
    ProgressRing activeRing;
    void ChangeTheme(){
        dark=!dark;
        if(Environment.GetCommandLineArgs().Length==1 || Environment.GetCommandLineArgs()[1]=="--dark"){
            try{
                Directory.CreateDirectory(System.IO.Path.GetDirectoryName(pref));
                File.WriteAllText(pref,dark?"dark":"light");
            }catch(IOException){}catch(UnauthorizedAccessException){}
        }
        Build();
    }
    bool loading=false,running=false,settings=false;
    bool timeoutNext=false,failed=false;
    Button launch,gear;
    void Display(){
        page.Children.Clear();
        var symbol=Glyph(settings?"\uE72B":"\uE713");
        symbol.Foreground=ColorOf(dark?"#C3C2CB":"#616163");
        gear.Content=symbol;gear.ToolTip=settings?"返回":"设置";
        var center=new StackPanel{HorizontalAlignment=HorizontalAlignment.Center,VerticalAlignment=VerticalAlignment.Center};
        page.Children.Add(center);
        if(settings){
            center.Children.Add(Label("设置",22,dark?"#F0EFF4":"#202023",true));
            center.Children.Add(Label("关闭窗口后，本地服务继续运行",14,dark?"#ADABB7":"#737378"));

            var demo=new CheckBox{Content="下次启动模拟超时",IsChecked=timeoutNext,Margin=new Thickness(0,20,0,0)};
            demo.Foreground=ColorOf(dark?"#EAE9EF":"#414047");
            demo.Click+=delegate{timeoutNext=demo.IsChecked==true;};
            center.Children.Add(demo);
            var back=Btn(Label("返回首页",14,dark?"#EEEEF3":"#414047"),delegate{settings=false;Display();},dark?"#34343C":"#EDEDF0");
            back.Margin=new Thickness(0,24,0,0);center.Children.Add(back);
            return;
        }
        var mark=new System.Windows.Shapes.Path{
            Data=Geometry.Parse("M0,36 L0,6 Q0,0 6,0 L10,0 L29,23 L29,0 L38,0 L38,30 Q38,36 32,36 L28,36 L9,13 L9,36 Z"),
            Fill=new LinearGradientBrush(Color.FromRgb(247,125,163),dark?Color.FromRgb(187,144,225):Color.FromRgb(153,105,174),55),HorizontalAlignment=HorizontalAlignment.Center};
        mark.VerticalAlignment=VerticalAlignment.Center;
        center.Children.Add(mark);
        var name=Label("Next Trainer",27,dark?"#ECEBF2":"#414047",true);
        name.HorizontalAlignment=HorizontalAlignment.Center;
        name.Margin=new Thickness(0,13,0,0);center.Children.Add(name);

        var play=new System.Windows.Shapes.Path{
            Data=running?(Geometry)new RectangleGeometry(new Rect(0,0,13,13),4,4):
                Geometry.Parse("M0,4 C0,0.6 2,-0.4 5,1.2 L14,6.3 C16.6,7.8 16.6,10.2 14,11.7 L5,16.8 C2,18.4 0,17.4 0,14 Z"),
            Fill=mark.Fill,VerticalAlignment=VerticalAlignment.Center,
            Margin=new Thickness(running?0:3,0,0,0)};
        var retry=new System.Windows.Shapes.Path{
            Data=Geometry.Parse("M15,6 A7,7 0 1 0 15,12 M15,1.7 L15,6 L10.7,6"),
            Stroke=ColorOf(dark?"#FF8797":"#CE586F"),StrokeThickness=1.85,StrokeLineJoin=PenLineJoin.Round,
            StrokeStartLineCap=PenLineCap.Round,StrokeEndLineCap=PenLineCap.Round,
            VerticalAlignment=VerticalAlignment.Center,HorizontalAlignment=HorizontalAlignment.Center};
        launch=Btn(failed?(object)retry:play,delegate{if(loading)return; failed=false;loading=!running;running=false;Display();},dark?"#19EBA2D2":"#0DBA79A9",dark?"#30EFA3D3":"#21CF82AD",24);
        var scale=new ScaleTransform(1,1);
        retry.RenderTransformOrigin=play.RenderTransformOrigin=new Point(.5,.5);
        retry.RenderTransform=play.RenderTransform=scale;
        Action<double> animate=delegate(double size){
            if(!SystemParameters.ClientAreaAnimation)return;
            var ease=new System.Windows.Media.Animation.DoubleAnimation(size,TimeSpan.FromMilliseconds(155)){DecelerationRatio=1};
            scale.BeginAnimation(ScaleTransform.ScaleXProperty,ease);
            scale.BeginAnimation(ScaleTransform.ScaleYProperty,ease);
        };
        launch.MouseEnter+=delegate{animate(1.10);};
        launch.MouseLeave+=delegate{animate(1);};
        launch.Width=48;launch.Height=48;
        launch.IsDefault=true;
        launch.ToolTip=failed?""+failure+"，点击重试":loading?"启动中":running?"停止演示":"启动训练器";
        System.Windows.Automation.AutomationProperties.SetName(launch,launch.ToolTip.ToString());var holder=new Grid{Width=60,Height=60,Margin=new Thickness(0,34,0,0)};
        holder.Children.Add(launch);center.Children.Add(holder);
        theme.IsEnabled=gear.IsEnabled=!loading;
        if(failed){
            var errorTrack=new System.Windows.Shapes.Path{Data=Geometry.Parse("M30,3 A27,27 0 1 1 30,57 A27,27 0 1 1 30,3"),Stroke=ColorOf("#30DE4654"),StrokeThickness=2.2,IsHitTestVisible=false};
            holder.Children.Add(errorTrack);
            holder.Children.Add(new System.Windows.Shapes.Path{Data=Geometry.Parse("M30,3 A27,27 0 1 1 5.57,41.50"),Stroke=ColorOf("#DE7080"),StrokeThickness=2.6,StrokeStartLineCap=PenLineCap.Round,StrokeEndLineCap=PenLineCap.Round,IsHitTestVisible=false});

        }
        if(loading||running){
            if(loading && activeRing!=null){
                ((Grid)activeRing.Parent).Children.Remove(activeRing);
                holder.Children.Add(activeRing);
                play.Opacity=.55;
                return;
            }
            var ring=new ProgressRing{IsHitTestVisible=false};
            holder.Children.Add(ring);
            if(loading){
                play.Opacity=.55;
                activeRing=ring;
                if(timeoutNext){
                    timeoutNext=false;failure="启动超时";
                    var stalled=new System.Windows.Media.Animation.DoubleAnimation(0,.68,TimeSpan.FromSeconds(2.1)){AccelerationRatio=.14,DecelerationRatio=.35};
                    stalled.Completed+=async delegate{
                        await System.Threading.Tasks.Task.Delay(1350);
                        if(SystemParameters.ClientAreaAnimation){
                            var tint=new System.Windows.Media.Animation.DoubleAnimation(0,1,TimeSpan.FromMilliseconds(430));
                            ring.BeginAnimation(ProgressRing.ErrorProperty,tint);
                            await System.Threading.Tasks.Task.Delay(450);
                        }
                        activeRing=null;loading=false;failed=true;Display();
                    };
                    ring.BeginAnimation(ProgressRing.ValueProperty,stalled);
                    return;
                }
                theme.IsEnabled=false;
                Enter();
            }
        }
    }
    sealed class ProgressRing:FrameworkElement {
        public static readonly DependencyProperty ValueProperty=DependencyProperty.Register("Value",typeof(double),typeof(ProgressRing),new FrameworkPropertyMetadata(1d,FrameworkPropertyMetadataOptions.AffectsRender));
        public static readonly DependencyProperty ErrorProperty=DependencyProperty.Register("Error",typeof(double),typeof(ProgressRing),new FrameworkPropertyMetadata(0d,FrameworkPropertyMetadataOptions.AffectsRender));
        static readonly Pen red=Stroke(Color.FromRgb(222,112,128),2.6);
        static readonly Pen pale=Stroke(Color.FromArgb(48,222,70,84),2.2);
        static readonly Pen[] colors=new Pen[256], faint=new Pen[256];
        static ProgressRing(){
            Color[] stops={Color.FromRgb(255,94,154),Color.FromRgb(255,161,161),Color.FromRgb(211,117,204),Color.FromRgb(132,115,224),Color.FromRgb(243,105,183),Color.FromRgb(255,94,154)};
            for(int i=0;i<256;i++){
                double x=i*5.0/256;int j=(int)x;
                Color c=stops[j]*(float)(1-x+j)+stops[j+1]*(float)(x-j);
                colors[i]=Stroke(c,2.6);
                c.A=32;faint[i]=Stroke(c,2.1);
            }
        }
        static Pen Stroke(Color c,double width){
            var p=new Pen(new SolidColorBrush(c),width){StartLineCap=PenLineCap.Round,EndLineCap=PenLineCap.Round};
            p.Freeze();return p;
        }
        static Point At(double t,double radius=27){
            double a=t*2*Math.PI;
            return new Point(30+radius*Math.Sin(a),30-radius*Math.Cos(a));
        }
        static readonly Brush glow=new RadialGradientBrush(Color.FromArgb(132,255,139,181),Color.FromArgb(0,255,139,181));
        protected override void OnRender(DrawingContext dc){
            double v=(double)GetValue(ValueProperty);
            double error=(double)GetValue(ErrorProperty);
            const int count=144;
            dc.PushOpacity(1-error);
            for(int i=0;i<count;i++){
                double a=(double)i/count,b=(double)(i+1)/count;
                int index=((int)((a+1)*256))%256;
                if(b>v)dc.DrawLine(faint[index],At(Math.Max(a,v)),At(b));
                if(a<v)dc.DrawLine(colors[index],At(a),At(Math.Min(b,v)));
            }
            dc.Pop();
            if(error>0){
                dc.PushOpacity(error);
                for(int i=0;i<count;i++)dc.DrawLine(i<count*v?red:pale,At((double)i/count),At((i+1.0)/count));
                dc.Pop();
            }
            if(v<1 && error==0 && SystemParameters.ClientAreaAnimation){
                var tip=At(v);
                dc.PushOpacity(Math.Min(1,Math.Min(v,1-v)*14));
                dc.DrawEllipse(glow,null,tip,4.8,4.8);
                dc.DrawEllipse(Brushes.White,null,tip,.85,.85);
                dc.Pop();
            }
        }
    }
    Preview(){
        using(var stream=typeof(Preview).Assembly.GetManifestResourceStream("NextTrainer.ico")){
            Icon=BitmapFrame.Create(stream,BitmapCreateOptions.PreservePixelFormat,BitmapCacheOption.OnLoad);
        }
        Title="Next Trainer";Width=W;Height=H;WindowStartupLocation=WindowStartupLocation.CenterScreen;
        WindowStyle=WindowStyle.None;ResizeMode=ResizeMode.CanMinimize;
        WindowChrome.SetWindowChrome(this,new WindowChrome{CaptionHeight=0,GlassFrameThickness=new Thickness(0),ResizeBorderThickness=new Thickness(0),CornerRadius=new CornerRadius(12)});
        FontFamily=new FontFamily("Segoe UI, Microsoft YaHei UI");UseLayoutRounding=true;
        try{dark=File.Exists(pref)&&File.ReadAllText(pref)=="dark";}catch(IOException){}catch(UnauthorizedAccessException){}
        Build();
    }
    TextBlock WindowIcon(string code){
        var icon=Glyph(code);
        icon.Foreground=ColorOf(dark?"#C3C2CB":"#202124");
        return icon;
    }
    void Build(){
        if(Content is Grid)((Grid)Content).Children.Clear();
        var root=new Grid{Background=dark?new LinearGradientBrush(Color.FromRgb(37,37,43),Color.FromRgb(26,26,31),60):new LinearGradientBrush(Color.FromRgb(250,250,251),Color.FromRgb(241,240,244),60)};Content=root;
        root.Children.Add(page);
        var version=Label("v3.3.1-dev",11,dark?"#A09EAA":"#777781");
        version.HorizontalAlignment=HorizontalAlignment.Right;
        version.VerticalAlignment=VerticalAlignment.Bottom;
        version.Margin=new Thickness(0,0,15,11);
        root.Children.Add(version);
        var drag=Put(root,new Border{Background=Brushes.Transparent,Width=W,Height=52},0,0);
        gear=Put(root,Btn(null,delegate{settings=!settings;Display();}),10,8);gear.Width=38;
        theme=Put(root,Btn(WindowIcon(dark?"\uE706":"\uE708"),ChangeTheme),48,8);
        theme.Width=38;
        theme.ToolTip=dark?"切换到日间模式":"切换到夜间模式";
        System.Windows.Automation.AutomationProperties.SetName(theme,theme.ToolTip.ToString());
        drag.MouseLeftButtonDown+=delegate{DragMove();};
        Put(root,Btn(WindowIcon("\uE921"),delegate{WindowState=WindowState.Minimized;}),W-88,8).Width=38;
        Put(root,Btn(WindowIcon("\uE8BB"),Close,"Transparent",dark?"#693C48":"#FFDADA"),W-48,8).Width=38;
        Display();
    }
}
