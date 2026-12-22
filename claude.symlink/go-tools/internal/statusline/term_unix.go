//go:build unix

package statusline

import (
	"os"
	"syscall"
	"unsafe"
)

// getTermWidth returns the terminal width in columns, or 0 if unknown.
func getTermWidth() int {
	// Open /dev/tty directly — works even when all fds are piped
	tty, err := os.Open("/dev/tty")
	if err != nil {
		return 0
	}
	defer tty.Close()

	var ws struct {
		Row, Col, Xpixel, Ypixel uint16
	}
	_, _, errno := syscall.Syscall(syscall.SYS_IOCTL,
		tty.Fd(),
		syscall.TIOCGWINSZ,
		uintptr(unsafe.Pointer(&ws)))
	if errno == 0 && ws.Col > 0 {
		return int(ws.Col)
	}
	return 0
}
