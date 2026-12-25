package main

import (
 "archive/zip"
 "bytes"
 _ "embed"
 "fmt"
 "io"
 "os"
 "os/exec"
 "path/filepath"
)

//go:embed payload.zip
var payload []byte

func unpack(root string, f *zip.File) error {
 name:=filepath.FromSlash(f.Name)
 if !filepath.IsLocal(name) {return fmt.Errorf("invalid package path")}
 dst:=filepath.Join(root,name)
 if err:=os.MkdirAll(filepath.Dir(dst),0700);err!=nil{return err}
 in,err:=f.Open()
 if err!=nil{return err}
 defer in.Close()
 out,err:=os.OpenFile(dst,os.O_CREATE|os.O_EXCL|os.O_WRONLY,0600)
 if err!=nil{return err}
 _,err=io.Copy(out,in)
 closeErr:=out.Close()
 if err!=nil{return err}
 return closeErr
}
func run() error {
 reader,err:=zip.NewReader(bytes.NewReader(payload),int64(len(payload)))
 if err!=nil{return err}
 root,err:=os.MkdirTemp("","Overdrive-")
 if err!=nil{return err}
 defer os.RemoveAll(root)
 for _,f:=range reader.File {
  if err:=unpack(root,f);err!=nil{return err}
 }
 args:=append([]string{filepath.Join(root,"launch.py")},os.Args[1:]...)
 cmd:=exec.Command(filepath.Join(root,"python.exe"),args...)
 cmd.Stdin,cmd.Stdout,cmd.Stderr=os.Stdin,os.Stdout,os.Stderr
 return cmd.Run()
}
func main(){
 if err:=run();err!=nil{
  fmt.Fprintln(os.Stderr,"Overdrive:",err)
  if len(os.Args)==1{
   fmt.Fprintln(os.Stderr,"Press Enter to close.")
   fmt.Scanln()
  }
  os.Exit(1)
 }
}
