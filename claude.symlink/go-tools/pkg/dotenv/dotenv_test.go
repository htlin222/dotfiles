package dotenv

import (
	"os"
	"path/filepath"
	"testing"
)

func TestParse(t *testing.T) {
	tests := []struct {
		name    string
		content string
		want    string
	}{
		{"plain", "GROQ_API_KEY=gsk_abc123", "gsk_abc123"},
		{"double quoted", `GROQ_API_KEY="gsk_abc123"`, "gsk_abc123"},
		{"single quoted", `GROQ_API_KEY='gsk_abc123'`, "gsk_abc123"},
		{"export prefix", "export GROQ_API_KEY=gsk_abc123", "gsk_abc123"},
		{"with comments and other keys", "# comment\nOTHER=x\nGROQ_API_KEY=gsk_abc123\n", "gsk_abc123"},
		{"spaces around equals value", "GROQ_API_KEY= gsk_abc123 ", "gsk_abc123"},
		{"missing", "OTHER=x", ""},
		{"empty", "", ""},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			if got := Parse(tt.content, "GROQ_API_KEY"); got != tt.want {
				t.Errorf("Parse() = %q, want %q", got, tt.want)
			}
		})
	}
}

func TestGetOrder(t *testing.T) {
	writeEnv := func(t *testing.T, content string) {
		home := t.TempDir()
		t.Setenv("HOME", home)
		dir := filepath.Join(home, ".claude", "go-tools")
		if err := os.MkdirAll(dir, 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(dir, ".env"), []byte(content), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	stubKeychain := func(t *testing.T, val string) {
		orig := keychainLookup
		keychainLookup = func(string) string { return val }
		t.Cleanup(func() { keychainLookup = orig })
	}
	tests := []struct {
		name, env, keychain, file, want string
	}{
		{"env wins", "from-env", "from-kc", "K=from-file", "from-env"},
		{"op ref in env ignored, keychain used", "op://Env/x/K", "from-kc", "K=from-file", "from-kc"},
		{"keychain before file", "", "from-kc", "K=from-file", "from-kc"},
		{"file fallback", "", "", "K=from-file", "from-file"},
		{"op ref in file never returned", "", "", "K=op://Env/x/K", ""},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			t.Setenv("K", tt.env)
			stubKeychain(t, tt.keychain)
			writeEnv(t, tt.file)
			if got := Get("K"); got != tt.want {
				t.Errorf("Get() = %q, want %q", got, tt.want)
			}
		})
	}
}
