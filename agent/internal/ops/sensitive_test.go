package ops

import (
	"errors"
	"os"
	"path/filepath"
	"runtime"
	"testing"
)

func TestSensitiveLinux(t *testing.T) {
	yes := []string{"/etc/shadow", "/etc/gshadow", "/etc/sudoers", "/etc/sudoers.d/90-init", "/root/.ssh",
		"/root/.ssh/authorized_keys", "/home/piet/.ssh/id_rsa", "/srv/id_ed25519.pub", "/etc/ssl/private/x.key",
		"/opt/app/tls.pem", "/var/lib/mcp-management-node/vault.key", "/etc/mmn-agent/agent.crt",
		"/etc/pve/priv/authkey.key", "/etc/pve/nodes/pve1/pve-ssl.key", "/etc/../etc/shadow", "/tmp/../root/.ssh/x"}
	no := []string{"/etc/passwd", "/var/log/syslog", "/etc/nginx/nginx.conf", "/etc/ssl/certs/ca.pem", "/root/notes"}
	for _, p := range yes {
		if !sensitiveNorm(normPath(p, false), false) {
			t.Errorf("%s should be sensitive", p)
		}
	}
	for _, p := range no {
		if sensitiveNorm(normPath(p, false), false) {
			t.Errorf("%s should not be sensitive", p)
		}
	}
	// Linux paths are case sensitive.
	if sensitiveNorm(normPath("/ETC/SHADOW", false), false) {
		t.Error("/ETC/SHADOW is another file on Linux")
	}
	for _, p := range []string{"/", "/etc", "/home", "/home/piet", "/var/lib", "/etc/pve"} {
		if !containsNorm(normPath(p, false), false) {
			t.Errorf("%s holds a sensitive path", p)
		}
	}
	for _, p := range []string{"/var/www", "/srv/data", "/etc/nginx"} {
		if containsNorm(normPath(p, false), false) {
			t.Errorf("%s holds nothing sensitive", p)
		}
	}
}

func TestSensitiveWindows(t *testing.T) {
	yes := []string{`C:\Windows\System32\config\SAM`, `c:\windows\system32\CONFIG\security`,
		`\\?\C:\Windows\System32\config\SYSTEM`, `D:\NTDS\ntds.dit`,
		`C:\Users\x\AppData\Local\Google\Chrome\User Data\Default\Login Data`,
		`C:\Users\x\AppData\Roaming\Mozilla\Firefox\Profiles\a.default\logins.json`,
		`C:\Users\x\AppData\Roaming\Mozilla\Firefox\Profiles\a.default\KEY4.DB`, `C:\ProgramData\Stackpilot\agent\agent.key`}
	no := []string{`C:\inetpub\logs\LogFiles\u_ex.log`, `C:\Windows\System32\drivers\etc\hosts`}
	for _, p := range yes {
		if !sensitiveNorm(normPath(p, true), true) {
			t.Errorf("%s should be sensitive", p)
		}
	}
	for _, p := range no {
		if sensitiveNorm(normPath(p, true), true) {
			t.Errorf("%s should not be sensitive", p)
		}
	}
	if !containsNorm(normPath(`C:\Windows\System32\config`, true), true) {
		t.Error("the config folder holds the registry hives")
	}
}

func TestSymlinksAreResolved(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("symlinks need privileges on Windows")
	}
	dir := t.TempDir()
	keys := filepath.Join(dir, "keys")
	if err := os.Mkdir(keys, 0o700); err != nil {
		t.Fatal(err)
	}
	secret := filepath.Join(keys, "server.key")
	if err := os.WriteFile(secret, []byte("PRIVATE"), 0o600); err != nil {
		t.Fatal(err)
	}
	link := filepath.Join(dir, "innocent.txt")
	if err := os.Symlink(secret, link); err != nil {
		t.Fatal(err)
	}
	if !SensitivePath(link) {
		t.Fatal("a symlink to a key must be refused")
	}
	if _, err := ReadFile(link, 0, false); !errors.Is(err, ErrSensitive) {
		t.Fatalf("ReadFile through a symlink: %v", err)
	}
	// A symlinked folder that leads into a sensitive place.
	if err := os.Symlink("/etc", filepath.Join(dir, "conf")); err != nil {
		t.Fatal(err)
	}
	if !SensitivePath(filepath.Join(dir, "conf", "shadow")) {
		t.Fatal("conf/shadow resolves to /etc/shadow")
	}
	if CheckTree(filepath.Join(dir, "conf")) == nil {
		t.Fatal("copying a link to /etc must be refused")
	}
	// Ordinary files stay readable, also when they do not exist yet.
	plain := filepath.Join(dir, "plain.txt")
	_ = os.WriteFile(plain, []byte("hi"), 0o644)
	if SensitivePath(plain) || SensitivePath(filepath.Join(dir, "new", "file.txt")) {
		t.Fatal("plain files are not sensitive")
	}
	if r, err := ReadFile(plain, 0, false); err != nil || r["content"] != "hi" {
		t.Fatalf("ReadFile: %v %v", r, err)
	}
}

func TestReadFileRefusesShadow(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip()
	}
	if _, err := ReadFile("/etc/shadow", 0, false); !errors.Is(err, ErrSensitive) {
		t.Fatalf("got %v", err)
	}
}

func TestSensitiveWindowsTricks(t *testing.T) {
	// SecPiet review v0.34.0: streams, trailing dots/spaces, shadow copies and admin shares.
	yes := []string{`C:\Users\x\AppData\Roaming\Mozilla\Firefox\Profiles\a\logins.json::$DATA`,
		`C:\Users\x\AppData\Roaming\Mozilla\Firefox\Profiles\a\logins.json:x`, `D:\NTDS\ntds.dit.`,
		`D:\NTDS\ntds.dit . `, `C:\Windows\System32\config\SAM::$DATA`, `C:\Windows\System32\config\SAM.`,
		`\\?\GLOBALROOT\Device\HarddiskVolumeShadowCopy1\Windows\System32\config\SAM`,
		`\\localhost\C$\ProgramData\Stackpilot\agent\config.json`,
		`\\?\UNC\localhost\C$\Windows\System32\config\SYSTEM`, `C:\ProgramData\Stackpilot\agent.\config.json`,
		`C:\certs\server.key::$DATA`}
	for _, p := range yes {
		if !sensitiveNorm(normPath(p, true), true) {
			t.Errorf("%s should be sensitive", p)
		}
	}
	for _, p := range []string{`C:\inetpub\logs\LogFiles\u_ex.log`, `\\fileserver\share\report.docx`,
		`C:\Windows\System32\configuration\x.txt`} {
		if sensitiveNorm(normPath(p, true), true) {
			t.Errorf("%s should not be sensitive", p)
		}
	}
}

func TestSensitiveProxmoxAndSSHHostKeys(t *testing.T) {
	for _, p := range []string{"/var/lib/pve-cluster/config.db", "/var/lib/pve-cluster/config.db-wal",
		"/etc/ssh/ssh_host_ed25519_key", "/etc/ssh/ssh_host_rsa_key", "/etc/proxmox-backup/token.shadow"} {
		if !sensitiveNorm(normPath(p, false), false) {
			t.Errorf("%s should be sensitive", p)
		}
	}
	if sensitiveNorm(normPath("/etc/ssh/ssh_host_ed25519_key.pub", false), false) {
		t.Error("public host keys stay readable")
	}
}
