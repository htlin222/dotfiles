package turso

import (
	"os"
	"path/filepath"
)

// DefaultDBPath returns the canonical local replica path.
func DefaultDBPath() string {
	home, _ := os.UserHomeDir()
	return filepath.Join(home, ".claude", "state", "prompts.db")
}
