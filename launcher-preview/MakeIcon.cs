using System;
using System.IO;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
class MakeIcon {
    [STAThread] static void Main(){
        var source=BitmapFrame.Create(new Uri(Path.GetFullPath("launcher-icon.png")),BitmapCreateOptions.None,BitmapCacheOption.OnLoad);
        if(source.PixelWidth!=source.PixelHeight || source.PixelWidth<256)
            throw new InvalidDataException("Expected a square launcher icon of at least 256 px.");
        int[] sizes={16,20,24,32,40,48,64,96,128,256};
        using(var w=new BinaryWriter(File.Create("NextTrainer.ico"))){
            w.Write((ushort)0);w.Write((ushort)1);w.Write((ushort)sizes.Length);
            int offset=6+16*sizes.Length;
            foreach(int n in sizes){
                double scale=(double)n/source.PixelWidth;
                var scaled=new TransformedBitmap(source,new ScaleTransform(scale,scale));
                var visual=new DrawingVisual();
                using(var context=visual.RenderOpen()){
                    var bounds=new Rect(0,0,n,n);
                    context.PushClip(new RectangleGeometry(bounds,n*.21,n*.21));
                    context.DrawImage(scaled,bounds);
                    context.Pop();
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