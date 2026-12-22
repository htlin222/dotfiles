//go:build !(darwin && cgo)

package statusline

// Input-method switching uses the macOS Carbon API; elsewhere it is off.
func nativeGetCurrentIM() string       { return "" }
func nativeSetIM(sourceID string) bool { return false }
func nativeIMAvailable() bool          { return false }
