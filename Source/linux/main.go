//go:build linux

// Self-contained launcher: unpacks the bundled runtime once per build, then becomes it.
package main

import (
 "archive/tar"
 "bytes"
 "compress/gzip"
 "crypto/sha256"
 _ "embed"
 "encoding/hex"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "syscall"
)

//go:embed payload.tar.gz
var payload []byte

func unpack(root string) error {
 zipped,err:=gzip.NewReader(bytes.NewReader(payload))
 if err!=nil{return err}
 files:=tar.NewReader(zipped)
 for {
  f,err:=files.Next()
  if err==io.EOF{return nil}
  if err!=nil{return err}
  name:=filepath.FromSlash(f.Name)
  if f.Typeflag!=tar.TypeReg||!filepath.IsLocal(name){return fmt.Errorf("invalid package path")}
  dst:=filepath.Join(root,name)
  if err:=os.MkdirAll(filepath.Dir(dst),0700);err!=nil{return err}
  out,err:=os.OpenFile(dst,os.O_CREATE|os.O_EXCL|os.O_WRONLY,os.FileMode(f.Mode)&0700)
  if err!=nil{return err}
  _,err=io.Copy(out,files)
  if closeErr:=out.Close();err==nil{err=closeErr}
  if err!=nil{return err}
 }
}

func runtime() (string,error) {
 cache,err:=os.UserCacheDir()
 if err!=nil{return "",err}
 base:=filepath.Join(cache,"overdrive")
 if err:=os.MkdirAll(base,0700);err!=nil{return "",err}
 sum:=sha256.Sum256(payload)
 root:=filepath.Join(base,"runtime-"+hex.EncodeToString(sum[:8]))
 if _,err:=os.Stat(root);err==nil{return root,nil}
 fmt.Fprintln(os.Stderr,"Overdrive: preparing the first start...")
 // Unpack beside it and rename, so an interrupted first start never leaves half a runtime.
 part,err:=os.MkdirTemp(base,"unpack-")
 if err!=nil{return "",err}
 defer os.RemoveAll(part)
 if err:=unpack(part);err!=nil{return "",err}
 if err:=os.Rename(part,root);err!=nil{
  if _,statErr:=os.Stat(root);statErr!=nil{return "",err}
 }
 return root,nil
}

func main(){
 root,err:=runtime()
 if err==nil{
  python:=filepath.Join(root,"python","bin","python3.12")
  // -I keeps the user's own Python settings and packages out.
  err=syscall.Exec(python,append([]string{python,"-I",filepath.Join(root,"start.py")},os.Args[1:]...),os.Environ())
 }
 fmt.Fprintln(os.Stderr,"Overdrive:",err)
 os.Exit(1)
}
