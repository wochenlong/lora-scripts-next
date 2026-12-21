using System;
using System.IO;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
class MakeIcon {
    [STAThread] static void Main(){
        int[] sizes={16,20,24,32,40,48,64,96,128,256};
        using(var w=new BinaryWriter(File.Create("NextTrainer.ico"))){
            w.Write((ushort)0);w.Write((ushort)1);w.Write((ushort)sizes.Length);
            int offset=6+16*sizes.Length;
            foreach(int n in sizes){
                var visual=new DrawingVisual();
                using(var c=visual.RenderOpen()){
                    double scale=Math.Round(n*.88)/38;
                    c.PushTransform(new MatrixTransform(scale,0,0,scale,(n-38*scale)/2,(n-36*scale)/2));
                    c.DrawGeometry(new LinearGradientBrush(Color.FromRgb(255,124,165),Color.FromRgb(167,102,206),55),null,
                        Geometry.Parse("M0,36 L0,6 Q0,0 6,0 L10,0 L29,23 L29,0 L38,0 L38,30 Q38,36 32,36 L28,36 L9,13 L9,36 Z"));
                    c.Pop();
                }
                var bitmap=new RenderTargetBitmap(n,n,96,96,PixelFormats.Pbgra32);
                bitmap.Render(visual);
                var png=new PngBitmapEncoder();png.Frames.Add(BitmapFrame.Create(bitmap));
                var buffer=new MemoryStream();png.Save(buffer);
                byte[] data=buffer.ToArray();
                if(n==96)File.WriteAllBytes("taskbar-logo.png",data);
                w.Write((byte)n);w.Write((byte)n);w.Write((ushort)0);w.Write((ushort)1);w.Write((ushort)32);
                w.Write(data.Length);w.Write(offset);
                long pos=w.BaseStream.Position;w.BaseStream.Position=offset;w.Write(data);
                offset+=data.Length;w.BaseStream.Position=pos;
            }
        }
    }
}