//go:build !unix

package userprompt

import "syscall"

// detachSysProcAttr: no session detach is needed outside Unix.
func detachSysProcAttr() *syscall.SysProcAttr { return nil }
