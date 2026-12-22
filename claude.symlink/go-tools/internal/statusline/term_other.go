//go:build !unix

package statusline

import (
	"os"
	"strconv"
)

// getTermWidth returns $COLUMNS, or 0 if unknown.
func getTermWidth() int {
	n, _ := strconv.Atoi(os.Getenv("COLUMNS"))
	return n
}
