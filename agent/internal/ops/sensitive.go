package ops

import (
	"errors"
	"path"
	"path/filepath"
	"regexp"
	"runtime"
	"strings"
)

// ErrSensitive is returned for paths the agent never reads, copies or restores over (security phase 0, F0.6).
// The list is compiled in: no setting or app request can widen what the agent hands out.
var ErrSensitive = errors.New("refused: sensitive path")

// Directories (and everything below them), as clean slash paths. On Windows they are compared in lower case
// without the drive letter.
var sensitiveDirs = []string{
	"/var/lib/mcp-management-node", "/etc/mcp-management-node", "/opt/mcp-management-node",
	"/etc/ssl/private", "/etc/mmn-agent", "/etc/pve/priv", "/root/.ssh",
}

var sensitiveDirsWindows = []string{
	"/windows/system32/config/sam", "/windows/system32/config/system", "/windows/system32/config/security",
	"/programdata/stackpilot/agent",
}

var sensitiveFiles = []string{"/etc/shadow", "/etc/shadow-", "/etc/gshadow", "/etc/gshadow-"}

var sensitiveBases = []string{"ntds.dit", "login data", "logins.json", "key4.db"}

var homeSSH = regexp.MustCompile(`^/home/[^/]+/\.ssh(/|$)`)

var homeDir = regexp.MustCompile(`^/home(/[^/]+)?$`)

// normPath turns a path into a clean slash path; on Windows lower case, without the drive letter or \\?\.
func normPath(p string, windows bool) string {
	p = strings.TrimSpace(p)
	if windows {
		p = strings.ToLower(strings.ReplaceAll(p, `\`, "/"))
		p = strings.TrimPrefix(p, "//?/")
		p = strings.TrimPrefix(p, "//./")
		if len(p) >= 2 && p[1] == ':' {
			p = p[2:]
		}
	}
	if !strings.HasPrefix(p, "/") {
		p = "/" + p
	}
	return path.Clean(p)
}

func under(p, dir string) bool {
	return p == dir || strings.HasPrefix(p, dir+"/")
}

// sensitiveNorm checks one normalised path.
func sensitiveNorm(p string, windows bool) bool {
	for _, f := range sensitiveFiles {
		if p == f {
			return true
		}
	}
	if strings.HasPrefix(p, "/etc/sudoers") || homeSSH.MatchString(p) {
		return true
	}
	dirs := sensitiveDirs
	if windows {
		dirs = append(append([]string{}, sensitiveDirs...), sensitiveDirsWindows...)
	}
	for _, d := range dirs {
		if under(p, d) {
			return true
		}
	}
	base := path.Base(p)
	lb := strings.ToLower(base)
	for _, b := range sensitiveBases {
		if lb == b {
			return true
		}
	}
	for _, k := range []string{"id_rsa", "id_ed25519", "id_ecdsa", "id_dsa"} {
		if strings.HasPrefix(lb, k) {
			return true
		}
	}
	if strings.HasSuffix(lb, ".key") {
		return true
	}
	// Certificates under a certs folder stay readable; other .pem files may hold private keys.
	return strings.HasSuffix(lb, ".pem") && !strings.Contains(p+"/", "/certs/")
}

// containsNorm: the path is sensitive or is a folder that holds a fixed sensitive location.
func containsNorm(p string, windows bool) bool {
	if sensitiveNorm(p, windows) || p == "/" || homeDir.MatchString(p) {
		return true
	}
	all := append(append([]string{}, sensitiveDirs...), sensitiveFiles...)
	all = append(all, "/etc/sudoers")
	if windows {
		all = append(all, sensitiveDirsWindows...)
	}
	for _, d := range all {
		if strings.HasPrefix(d, p+"/") {
			return true
		}
	}
	return false
}

// resolved returns the path with symlinks resolved; for a path that does not exist (yet) its nearest existing
// parent is resolved.
func resolved(p string) string {
	p = filepath.Clean(p)
	cur, rest := p, ""
	for {
		if r, err := filepath.EvalSymlinks(cur); err == nil {
			if rest == "" {
				return r
			}
			return filepath.Join(r, rest)
		}
		parent := filepath.Dir(cur)
		if parent == cur {
			return p
		}
		rest = filepath.Join(filepath.Base(cur), rest)
		cur = parent
	}
}

func isWindows() bool { return runtime.GOOS == "windows" }

// SensitivePath reports whether the agent must refuse to read, copy or overwrite this path. The path as given
// and the path with symlinks resolved are both checked.
func SensitivePath(p string) bool {
	w := isWindows()
	return sensitiveNorm(normPath(p, w), w) || sensitiveNorm(normPath(resolved(p), w), w)
}

// CheckPath returns ErrSensitive for a sensitive path.
func CheckPath(p string) error {
	if SensitivePath(p) {
		return ErrSensitive
	}
	return nil
}

// CheckTree returns ErrSensitive for a path that is sensitive or holds a sensitive location (copying /etc would
// copy /etc/shadow).
func CheckTree(p string) error {
	w := isWindows()
	if containsNorm(normPath(p, w), w) || containsNorm(normPath(resolved(p), w), w) {
		return ErrSensitive
	}
	return nil
}
