package logsearch

import (
	"context"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
)

// SecPiet review v0.34.0: search_logs with source=files must not read sensitive files (it read /etc/shadow).
func TestSearchSkipsSensitiveFiles(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip()
	}
	dir := t.TempDir()
	_ = os.WriteFile(filepath.Join(dir, "app.log"), []byte("hello world\n"), 0o644)
	_ = os.WriteFile(filepath.Join(dir, "server.key"), []byte("hello PRIVATE KEY\n"), 0o600)
	if err := os.Symlink(filepath.Join(dir, "server.key"), filepath.Join(dir, "innocent.log")); err != nil {
		t.Fatal(err)
	}
	for _, paths := range [][]string{{dir}, {filepath.Join(dir, "*")}, {filepath.Join(dir, "innocent.log")},
		{"/etc/shadow"}} {
		r, err := Search(context.Background(), Query{Paths: paths, Pattern: "."})
		if err != nil {
			t.Fatal(err)
		}
		for _, m := range r.Matches {
			if strings.Contains(m.Text, "PRIVATE") || strings.HasPrefix(m.File, "/etc/shadow") {
				t.Fatalf("%v: read a sensitive file: %+v", paths, m)
			}
		}
	}
}
