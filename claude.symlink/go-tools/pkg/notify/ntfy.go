// Package notify plays a short synthesized beep and optionally pushes
// the message to a remote ntfy topic for phone delivery.
//
// Remote ntfy path: `ntfy publish` to the NTFY_TOPIC topic (env var or
// Keychain, see pkg/dotenv). Only runs when a topic is found, so a private topic value never lives
// in the source tree. Failures are silent and fire-and-forget.
package notify

import (
	"os"
	"os/exec"
	"strings"

	"github.com/htlin/claude-tools/pkg/dotenv"
)

// topic resolves NTFY_TOPIC via pkg/dotenv: env var, then macOS Keychain
// (service claude-go-tools), then the go-tools .env.
func topic() string {
	return dotenv.Get("NTFY_TOPIC")
}

// ntfyCmd builds an ntfy command with NTFY_TOPIC stripped from the child
// environment. The ntfy CLI reads $NTFY_TOPIC as the topic and, when set,
// treats ALL positional args as the message — so our explicit topic arg
// would be folded into the body ("<topic> <message>").
func ntfyCmd(args ...string) *exec.Cmd {
	cmd := exec.Command("ntfy", args...)
	var env []string
	for _, e := range os.Environ() {
		if !strings.HasPrefix(e, "NTFY_TOPIC=") {
			env = append(env, e)
		}
	}
	cmd.Env = env
	return cmd
}

// Send plays the notification sound and, if $NTFY_TOPIC is set, publishes
// to that topic for remote (phone) delivery (fire-and-forget).
func Send(title, body string) error {
	return SendWithTags(title, body, "")
}

// SendWithTags plays the notification sound and publishes to ntfy with
// comma-separated tags (fire-and-forget). Known emoji shortcodes (e.g.
// "file_folder") render as emojis; other values render as labels beneath
// the message. No-op for ntfy when NTFY_TOPIC is unset.
func SendWithTags(title, body, tags string) error {
	playSound()
	t := topic()
	if t == "" {
		return nil
	}
	args := []string{"publish", "--markdown", "--title", title}
	if tags != "" {
		args = append(args, "--tags", tags)
	}
	args = append(args, t, body)
	return ntfyCmd(args...).Start()
}

// SendToTopic publishes to a specific ntfy topic (fire-and-forget).
// Skipped silently if t is empty.
func SendToTopic(t, title, body string) error {
	if t == "" {
		return nil
	}
	cmd := ntfyCmd("publish", "--markdown", "--title", title, t, body)
	return cmd.Start()
}

// SendSimple plays the notification sound and, if $NTFY_TOPIC is
// set, publishes to ntfy with an empty title (fire-and-forget).
func SendSimple(body string) error {
	playSound()
	t := topic()
	if t == "" {
		return nil
	}
	cmd := ntfyCmd("publish", "--markdown", t, body)
	return cmd.Start()
}

// toneArgs makes sox synthesize a short electronic beep live (-n = no input
// file, -d = default audio device): 0.15 s sine wave at 880 Hz, faded at both
// ends to avoid clicks.
var toneArgs = []string{"-q", "-n", "-d", "synth", "0.15", "sine", "880", "fade", "0.01", "0.15", "0.03", "vol", "0.3"}

// playSound plays the beep (fire-and-forget) the same way on every OS.
// Without sox it rings the terminal bell.
func playSound() {
	if exec.Command("sox", toneArgs...).Start() == nil {
		return
	}
	if tty, err := os.OpenFile("/dev/tty", os.O_WRONLY, 0); err == nil {
		_, _ = tty.WriteString("\a")
		_ = tty.Close()
	}
}
