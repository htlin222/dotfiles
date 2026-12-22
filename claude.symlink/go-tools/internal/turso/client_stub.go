//go:build !(cgo && (darwin || linux))

package turso

import "errors"

// errUnsupported: go-libsql needs cgo and ships only macOS/Linux libraries.
// Prompts still reach the local prompts.jsonl.
var errUnsupported = errors.New("turso: not supported by this build")

// Client is a no-op stand-in on platforms without libSQL.
type Client struct{}

func Open(dbPath, syncURL, token string) (*Client, error)        { return nil, errUnsupported }
func OpenReplica(dbPath, syncURL, token string) (*Client, error) { return nil, errUnsupported }

func (c *Client) Close() error                                               { return nil }
func (c *Client) EnsureSchema() error                                        { return errUnsupported }
func (c *Client) InsertPrompt(deviceID, sessionID, cwd, prompt string) error { return errUnsupported }
func (c *Client) Sync() error                                                { return errUnsupported }
