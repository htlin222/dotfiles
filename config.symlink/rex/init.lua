-- Rex config — keyboard shortcuts aligned with ~/.config/herdr/config.toml
-- Docs: https://www.superlogical.com/rex/docs/customize/keyboard-shortcuts
-- Reload: `rex config reload`   Check: `rex config check`   Inspect: `rex keymap`
--
-- Concept mapping:  herdr workspace = Rex session
--                   herdr tab       = Rex tab
--                   herdr pane      = Rex pane
-- herdr's `prefix = "ctrl+a"` becomes a Rex key sequence: "ctrl+a>KEY".
-- Rex's own cmd+… defaults are left untouched, so both styles work.

local P = "ctrl+a>"
local function pb(key, action, args) rex.bind(P .. key, action, args) end

-- ctrl+a twice sends a literal ctrl+a (readline beginning-of-line)
pb("ctrl+a", "pane.send_key", { key = "ctrl+a" })

-- ── App ───────────────────────────────────────────────────────────────
pb("shift+/", "client.palette.toggle")        -- herdr help        = prefix+? (palette lists every shortcut)
pb("s", "client.settings")                    -- herdr settings    = prefix+s
pb("r", "client.config.reload")               -- herdr reload      = prefix+r
pb("g", "pane.go_to")                         -- herdr goto        = prefix+g
pb("shift+b", "client.sidebar.toggle")        -- herdr sidebar     = prefix+shift+b

-- ── Workspaces → sessions ─────────────────────────────────────────────
pb("w", "session.switch")                     -- workspace_picker  = prefix+w
pb("p", "session.previous")                   -- previous_workspace= prefix+p
pb("n", "session.next")                       -- next_workspace    = prefix+n
pb("shift+n", "session.new")                  -- new_workspace     = prefix+shift+n
pb("shift+w", "session.rename")               -- rename_workspace  = prefix+shift+w
pb("shift+d", "session.close")                -- close_workspace   = prefix+shift+d

-- ── Tabs ──────────────────────────────────────────────────────────────
pb("c", "client.tab.new")                     -- new_tab           = prefix+c
pb("shift+t", "client.tab.rename")            -- rename_tab        = prefix+shift+t
pb("shift+x", "client.tab.close")             -- close_tab         = prefix+shift+x
rex.bind("shift+left", "client.tab.previous") -- previous_tab      = shift+left
rex.bind("shift+right", "client.tab.next")    -- next_tab          = shift+right
for i = 1, 9 do                               -- switch_tab        = prefix+1..9
  pb("[Digit" .. i .. "]", "client.tab.goto", { index = i })
end

-- ── Agents ────────────────────────────────────────────────────────────
-- herdr next_agent/previous_agent (shift+down/up) has no exact Rex action;
-- closest is "jump to the tab with unread activity".
rex.bind("shift+down", "client.tab.unread")

-- ── Panes: focus ──────────────────────────────────────────────────────
-- Same trade-off as herdr: ctrl+h/j/k/l and alt+arrows no longer reach the
-- shell (C-l clear, C-k kill-line, alt+←/→ word jump). Use cmd+←/→ or
-- prefix+ctrl+l style passthrough below if needed.
local dirs = { h = "left", j = "down", k = "up", l = "right" }
for key, dir in pairs(dirs) do
  pb(key, "pane.focus", { direction = dir })            -- prefix+h/j/k/l
  rex.bind("ctrl+" .. key, "pane.focus", { direction = dir })  -- ctrl+h/j/k/l
  rex.bind("alt+" .. dir, "pane.focus", { direction = dir })   -- alt+arrows
  pb("ctrl+" .. key, "pane.send_key", { key = "ctrl+" .. key }) -- prefix+ctrl+X sends raw C-X
end
pb("tab", "client.navigate.back")             -- last_pane         = prefix+tab

-- ── Panes: split / close / zoom ───────────────────────────────────────
pb("b", "pane.split", { direction = "right" }) -- split_vertical   = prefix+b (side-by-side)
pb("v", "pane.split", { direction = "down" })  -- split_horizontal = prefix+v (stacked)
pb("x", "pane.close")                         -- close_pane        = prefix+x
pb("z", "pane.zoom")                          -- zoom              = prefix+z
pb("shift+p", "pane.rename")                  -- rename_pane       = prefix+shift+p
pb("e", "pane.copy_mode.enter")               -- edit_scrollback   = prefix+e (vi copy mode)
pb("i", "pane.new_floating")                  -- floax popup       = prefix+i

-- ── Panes: resize (herdr prefix+shift+h/j/k/l custom commands) ────────
-- Rex amount = percent of the split (herdr used 0.015 L/R, 0.05 U/D).
pb("shift+h", "pane.resize", { direction = "left",  amount = 2 })
pb("shift+j", "pane.resize", { direction = "down",  amount = 5 })
pb("shift+k", "pane.resize", { direction = "up",    amount = 5 })
pb("shift+l", "pane.resize", { direction = "right", amount = 2 })
pb("=", "pane.balance")

-- ═════════════════════════════════════════════════════════════════════
-- Migrated 2026-12-07 (backup: init.lua.bak-2026-12-07)
-- Conflicts resolved by user: alt+arrows / shift+left/right and every
-- Herdr key keep the lines above; Ghostty wins over Alacritty;
-- cmd+k stays Rex's session picker.
-- ═════════════════════════════════════════════════════════════════════

-- ── tmux (~/.tmux.conf) ───────────────────────────────────────────────
-- tmux's real prefix is C-a (prefix None + `bind -n C-a switch-client -T prefix`),
-- so "prefix" bindings use ctrl+a>. Keys already bound above keep those lines
-- (user decision): ctrl+a>ctrl+a/r/b/v/c/h/j/k/l and ctrl+a>shift+h/j/k/l.
rex.bind("alt+shift+h", "client.tab.previous")                            -- :87
rex.bind("alt+shift+l", "client.tab.next")                                -- :88
rex.bind("ctrl+a>a", "pane.split", { direction = "down" })                -- :95
-- bind -r (repeatable :104-107): "repeat" mode, ctrl+a>ctrl+r enters
rex.mode("repeat", { exclusive = true })
rex.bind("ctrl+a>ctrl+r", "client.mode.enter", { name = "repeat" })
rex.bind("repeat/enter", "client.mode.exit")
rex.bind("repeat/escape", "client.mode.exit")
rex.bind("repeat/shift+h", "pane.resize", { amount = 5, direction = "left" })
rex.bind("repeat/shift+j", "pane.resize", { amount = 5, direction = "down" })
rex.bind("repeat/shift+k", "pane.resize", { amount = 5, direction = "up" })
rex.bind("repeat/shift+l", "pane.resize", { amount = 5, direction = "right" })

-- ── Herdr (~/.config/herdr/config.toml) ───────────────────────────────
-- Every Herdr key is already bound above (user kept the existing lines).

-- ── Ghostty (~/.config/ghostty/config) ────────────────────────────────
rex.bind("shift+cmd+r", "client.config.reload")                           -- :85
rex.bind("cmd+n", "client.tab.new")                                       -- :89 (replaces session.new)
rex.bind("cmd+enter", "pane.zoom")                                        -- :109 (replaces split auto)
rex.bind("ctrl+shift+h", "pane.focus", { direction = "left" })            -- :113
rex.bind("ctrl+shift+l", "pane.focus", { direction = "right" })           -- :114
rex.bind("ctrl+shift+k", "pane.focus", { direction = "up" })              -- :115
rex.bind("ctrl+shift+j", "pane.focus", { direction = "down" })            -- :116

-- ── kitty (~/.config/kitty/kitty.conf) ────────────────────────────────
-- No key mappings in this file.

-- ── Alacritty (~/.config/alacritty/alacritty.yml) ─────────────────────
rex.bind("shift+end", "client.scroll.bottom")                             -- :73
rex.bind("shift+home", "client.scroll.top")                               -- :74
rex.bind("cmd+u", "client.font.increase")                                 -- :76-93
rex.bind("alt+d", "pane.send_key", { key = "alt+d" })                     -- :120
rex.bind("alt+z", "pane.send_key", { key = "alt+z" })                     -- :121

-- ── iTerm2 (com.googlecode.iterm2.plist) ──────────────────────────────
-- No GlobalKeyMap, profile Keyboard Map or Hotkey entries.

-- ── Font: match Ghostty (~/.config/ghostty/config:4-6) ────────────────
-- Client settings can't be set from the file; run this once from the
-- command palette ("Apply Ghostty Font") or with ctrl+a>shift+f.
rex.action{
  name  = "ghostty_font",
  title = "Apply Ghostty Font",
  run   = function(ctx, args)
    rex.client.queue("client.setting.terminal.typography.font", { value = "JetBrainsMono NF" })
    rex.client.queue("client.setting.terminal.typography.size", { value = 18 })
    rex.client.queue("client.setting.terminal.advanced_fonts.fallback_fonts", { value = "Noto Sans CJK TC" })
  end,
}
rex.bind("ctrl+a>shift+f", "ghostty_font")
