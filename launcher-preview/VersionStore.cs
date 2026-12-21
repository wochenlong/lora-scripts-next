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
            if(File.Exists(FileName))File.Replace(tmp,FileName,null);
            else File.Move(tmp,FileName);
        }finally{if(File.Exists(tmp))File.Delete(tmp);}
    }
}
