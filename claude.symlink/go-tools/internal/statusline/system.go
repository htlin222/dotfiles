package statusline

import (
	"fmt"
	"os"
	"strconv"
	"strings"
	"time"

	"github.com/htlin/claude-tools/internal/config"
)

// getUserHost returns user@hostname string.
func getUserHost() string {
	user := os.Getenv("USER")
	if user == "" {
		user = "unknown"
	}

	host, err := os.Hostname()
	if err != nil {
		host = "localhost"
	}
	host = strings.TrimSuffix(host, ".local")

	return user + "@" + host
}

func getUnixTime() int64 {
	return time.Now().Unix()
}

func getSessionDuration() int {
	sessionFile := config.TempPath(fmt.Sprintf("claude_session_start_%d", os.Getppid()))
	data, err := os.ReadFile(sessionFile)
	if err != nil {
		// Create new session
		now := fmt.Sprintf("%d", getUnixTime())
		os.WriteFile(sessionFile, []byte(now), 0644)
		return 0
	}

	startTime, err := strconv.ParseInt(strings.TrimSpace(string(data)), 10, 64)
	if err != nil {
		return 0
	}

	return int((getUnixTime() - startTime) / 60) // minutes
}

func sessionDuration2String(minutes int) string {
	return fmt.Sprintf("%dm", minutes)
}
