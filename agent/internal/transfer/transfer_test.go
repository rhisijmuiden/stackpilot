package transfer

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestPackUnpack(t *testing.T) {
	src := t.TempDir()
	os.MkdirAll(filepath.Join(src, "site", "img"), 0o755)
	os.WriteFile(filepath.Join(src, "site", "index.html"), []byte("<h1>hi</h1>"), 0o644)
	os.WriteFile(filepath.Join(src, "site", "img", "a.png"), bytes.Repeat([]byte{1}, 5000), 0o600)
	os.Symlink("index.html", filepath.Join(src, "site", "home.html"))
	os.Symlink("/etc/passwd", filepath.Join(src, "site", "evil"))
	var buf bytes.Buffer
	log := func(string) {}
	r, err := Pack(context.Background(), &buf, []string{filepath.Join(src, "site")}, log)
	if err != nil || r.Files != 2 {
		t.Fatalf("%v %+v", err, r)
	}
	dst := t.TempDir()
	data := buf.Bytes()
	u, err := Unpack(context.Background(), bytes.NewReader(data), dst, false, log)
	if err != nil || u.Files != 2 || u.Bytes != 5011 {
		t.Fatalf("%v %+v", err, u)
	}
	if b, _ := os.ReadFile(filepath.Join(dst, "site", "index.html")); string(b) != "<h1>hi</h1>" {
		t.Fatal("content")
	}
	if fi, _ := os.Stat(filepath.Join(dst, "site", "img", "a.png")); fi.Mode().Perm() != 0o600 {
		t.Fatal("mode", fi.Mode())
	}
	if l, _ := os.Readlink(filepath.Join(dst, "site", "home.html")); l != "index.html" {
		t.Fatal("symlink inside should be kept")
	}
	if _, err := os.Lstat(filepath.Join(dst, "site", "evil")); err == nil {
		t.Fatal("symlink outside should be skipped")
	}
	// Existing files are not replaced without overwrite.
	if _, err := Unpack(context.Background(), bytes.NewReader(data), dst, false, log); err == nil || !strings.Contains(err.Error(), "exists") {
		t.Fatal(err)
	}
	if _, err := Unpack(context.Background(), bytes.NewReader(data), dst, true, log); err != nil {
		t.Fatal(err)
	}
}

func TestUnpackRefusesTraversal(t *testing.T) {
	var buf bytes.Buffer
	gz := gzip.NewWriter(&buf)
	tw := tar.NewWriter(gz)
	tw.WriteHeader(&tar.Header{Name: "../escape.txt", Mode: 0o644, Size: 1, Typeflag: tar.TypeReg})
	tw.Write([]byte("x"))
	tw.Close()
	gz.Close()
	if _, err := Unpack(context.Background(), &buf, t.TempDir(), true, func(string) {}); err == nil {
		t.Fatal("traversal accepted")
	}
}

func TestPackSkipsSensitiveFiles(t *testing.T) {
	src := t.TempDir()
	site := filepath.Join(src, "site")
	if err := os.MkdirAll(filepath.Join(site, ".ssh"), 0o755); err != nil {
		t.Fatal(err)
	}
	for name, body := range map[string]string{"index.html": "hi", "tls.key": "PRIVATE", "id_rsa": "PRIVATE"} {
		if err := os.WriteFile(filepath.Join(site, name), []byte(body), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	var buf bytes.Buffer
	if _, err := Pack(context.Background(), &buf, []string{site}, func(string) {}); err != nil {
		t.Fatal(err)
	}
	dst := t.TempDir()
	if _, err := Unpack(context.Background(), &buf, dst, false, func(string) {}); err != nil {
		t.Fatal(err)
	}
	if _, err := os.Stat(filepath.Join(dst, "site", "index.html")); err != nil {
		t.Fatal("ordinary files are copied")
	}
	for _, name := range []string{"tls.key", "id_rsa"} {
		if _, err := os.Stat(filepath.Join(dst, "site", name)); err == nil {
			t.Fatalf("%s must not be copied", name)
		}
	}
	if _, err := Pack(context.Background(), &buf, []string{"/etc"}, func(string) {}); err == nil {
		t.Fatal("copying /etc must be refused")
	}
	if _, err := Unpack(context.Background(), &buf, "/root/.ssh", true, func(string) {}); err == nil {
		t.Fatal("restoring into /root/.ssh must be refused")
	}
}
