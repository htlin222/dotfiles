// Package dotenv reads secrets from the environment with a fallback to
// the git-ignored .env file next to the go-tools sources
// (~/.claude/go-tools/.env), so keys never live in the repo.
package dotenv

import (
	"context"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
)

// File returns the path to the git-ignored .env next to the go-tools
// sources (~/.claude/go-tools/.env).
func File() string {
	home, err := os.UserHomeDir()
	if err != nil {
		return ""
	}
	return filepath.Join(home, ".claude", "go-tools", ".env")
}

// KeychainService is the macOS Keychain service name holding go-tools
// secrets (one generic-password item per key, account = key name).
const KeychainService = "claude-go-tools"

// keychainLookup is a var so tests can stub it.
var keychainLookup = func(key string) string {
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	out, err := exec.CommandContext(ctx, "/usr/bin/security", "find-generic-password",
		"-s", KeychainService, "-a", key, "-w").Output()
	if err != nil {
		return ""
	}
	return strings.TrimSpace(string(out))
}

// Get returns the value for key from, in order: the process environment,
// the macOS Keychain (service KeychainService), or the go-tools .env file.
// Empty string when unavailable.
func Get(key string) string {
	if v := strings.TrimSpace(os.Getenv(key)); v != "" && !strings.HasPrefix(v, "op://") {
		return v
	}
	if v := keychainLookup(key); v != "" {
		return v
	}
	data, err := os.ReadFile(File())
	if err != nil {
		return ""
	}
	v := Parse(string(data), key)
	// An unresolved 1Password reference (op://...) is only usable when the
	// process was launched via `op run`; never send it as a credential.
	if strings.HasPrefix(v, "op://") {
		return ""
	}
	return v
}

// Parse extracts the value for key from dotenv-style content.
// Supports comments, "export " prefixes, and single/double quotes.
func Parse(content, key string) string {
	for _, line := range strings.Split(content, "\n") {
		line = strings.TrimSpace(line)
		if line == "" || strings.HasPrefix(line, "#") {
			continue
		}
		line = strings.TrimPrefix(line, "export ")
		k, v, ok := strings.Cut(line, "=")
		if !ok || strings.TrimSpace(k) != key {
			continue
		}
		v = strings.TrimSpace(v)
		if len(v) >= 2 {
			if (v[0] == '"' && v[len(v)-1] == '"') || (v[0] == '\'' && v[len(v)-1] == '\'') {
				v = v[1 : len(v)-1]
			}
		}
		return v
	}
	return ""
}
