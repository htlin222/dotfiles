package config

import (
	"os"
	"path/filepath"
)

// TempDir holds state shared between hooks, the statusline and shell scripts.
// It is /tmp wherever that exists, because the shell scripts read fixed /tmp
// paths and macOS's os.TempDir() differs; elsewhere it is the OS default.
var TempDir = func() string {
	if fi, err := os.Stat("/tmp"); err == nil && fi.IsDir() && filepath.Separator == '/' {
		return "/tmp"
	}
	return os.TempDir()
}()

// TempPath returns name inside TempDir.
func TempPath(name string) string {
	return filepath.Join(TempDir, name)
}
