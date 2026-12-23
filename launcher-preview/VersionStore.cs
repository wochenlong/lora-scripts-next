using System;
using System.IO;
using System.Text.RegularExpressions;
using System.Security.Cryptography;

sealed class ReleaseId {
    public readonly string Tag, Digest;
    public ReleaseId(string tag,string digest) {
        if(!Regex.IsMatch(tag,@"\Av?\d+\.\d+\.\d+(?:-dev)?\z") ||
           !Regex.IsMatch(digest,@"\A[A-Fa-f0-9]{64}\z"))
            throw new InvalidDataException("版本信息无效");
        Tag=tag; Digest=digest.ToUpperInvariant();
    }
    public override string ToString(){return Tag+" "+Digest;}
    public static ReleaseId Parse(string line){
        if(line=="")return null;
        var fields=line.Split(' ');
        if(fields.Length!=2)throw new InvalidDataException("版本记录损坏");
        return new ReleaseId(fields[0],fields[1]);
    }
    public static string Hash(Stream stream){
        using(var sha=SHA256.Create())return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","");
    }
}

sealed class VersionStore {
    public readonly string Root;
    public ReleaseId Active, Previous, Pending, Applying;
    string FileName {get{return Path.Combine(Root,"state");}}
    public string Archive(ReleaseId id){return Path.Combine(Root,id.Digest+".zip");}
    public VersionStore(string home){
        Root=Path.Combine(home,".versions");
        if(!File.Exists(FileName))return;
        string[] lines=File.ReadAllLines(FileName);
        if(lines.Length!=4)throw new InvalidDataException("版本记录损坏");
        Active=ReleaseId.Parse(lines[0]);Previous=ReleaseId.Parse(lines[1]);
        Pending=ReleaseId.Parse(lines[2]);Applying=ReleaseId.Parse(lines[3]);
        if(Active==null)throw new InvalidDataException("没有当前版本");
    }
    public void Save(){
        Directory.CreateDirectory(Root);
        string tmp=Path.Combine(Root,Path.GetRandomFileName());
        try {
            using(var file=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write))
            using(var writer=new StreamWriter(file)){
                foreach(var id in new[]{Active,Previous,Pending,Applying})
                    writer.WriteLine(id==null?"":id.ToString());
                writer.Flush();file.Flush(true);
            }
            if(File.Exists(FileName))AtomicFile.Replace(tmp,FileName,null);
            else File.Move(tmp,FileName);
        }finally{if(File.Exists(tmp))File.Delete(tmp);}
    }
}

static class AtomicFile {
    // An indexer or antivirus scanner may briefly hold a newly unpacked file.
    // Never delete the destination or retry a partially completed replacement.
    public static void Replace(string source,string destination,string backup){
        for(int attempt=0;;attempt++){
            try{
                File.Replace(source,destination,backup);
                return;
            }catch(IOException ex){
                int code=ex.HResult & 0xffff;
                if((code!=32 && code!=33 && code!=1175) || attempt>=6 ||
                   !File.Exists(source) || !File.Exists(destination))throw;
                System.Threading.Thread.Sleep(40 << attempt);
            }
        }
    }
}

static class DiskSpace {
    public const long MiB=1024L*1024;
    [System.Runtime.InteropServices.DllImport("kernel32.dll",CharSet=System.Runtime.InteropServices.CharSet.Unicode)]
    static extern bool GetDiskFreeSpaceEx(string directory,out long free,out long total,out long unused);
    public static long Available(string directory){
        long free,total,unused;
        return GetDiskFreeSpaceEx(directory,out free,out total,out unused)?free:-1;
    }
    public static string Format(long bytes){return (bytes/(double)MiB).ToString("0")+" MiB";}
    public static void Require(string directory,long needed){
        long free=Available(directory);
        if(free>=0 && free<needed)
            throw new IOException("安装盘空间不足，预计需要 "+Format(needed)+"，可用 "+Format(free)+"。请清理后重试。");
    }
}
