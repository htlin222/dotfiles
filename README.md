---
title: "htlin's dotfiles"
slug: "readme"
date: "2023-02-16"
enableToc: false
---

<div align="center">

# htlin's dotfiles

> Your dotfiles are how you personalize your system. These are mine.

[![GitHub stars](https://img.shields.io/github/stars/htlin222/dotfiles?style=flat-square&logo=github)](https://github.com/htlin222/dotfiles/stargazers)
[![Last Commit](https://img.shields.io/github/last-commit/htlin222/dotfiles?style=flat-square&logo=git&logoColor=white)](https://github.com/htlin222/dotfiles/commits/master)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg?style=flat-square)](LICENSE.md)
[![macOS](https://img.shields.io/badge/macOS-supported-brightgreen?style=flat-square&logo=apple&logoColor=white)](#)
[![The Terminal Way](https://img.shields.io/badge/docs-The%20Terminal%20Way-orange?style=flat-square&logo=netlify&logoColor=white)](https://the-terminal-way.netlify.app/)

Personal dotfiles for macOS development environment, featuring **Zsh**, **Neovim**, **tmux**, **Hammerspoon**, and modern CLI tools.

**[繁體中文版 README](README_zh-TW.md)**

</div>

---

## Table of Contents

- [Screenshots](#screenshots)
- [Features](#features)
- [Quick Start](#quick-start)
- [What's Included](#whats-included)
- [Optional: Fix Homebrew PATH](#optional-fix-homebrew-path)
- [Optional: Python Setup with pyenv](#optional-python-setup-with-pyenv)
- [macOS Settings](#macos-settings)
- [Troubleshooting](#troubleshooting)
- [Documentation](#documentation)
- [Disclaimer](#disclaimer)
- [License](#license)
- [Acknowledgments](#acknowledgments)

## Screenshots

<!-- Add your terminal screenshots here -->
<!-- Example: -->
<!-- ![Terminal](screenshots/terminal.png) -->
<!-- ![Neovim](screenshots/neovim.png) -->
<!-- ![tmux](screenshots/tmux.png) -->

> Screenshots coming soon. In the meantime, check out [The Terminal Way](https://the-terminal-way.netlify.app/) for a full walkthrough.

## Features

- **Zsh** with Oh-My-Zsh and Powerlevel10k theme
- **Neovim** configuration
- **tmux** for terminal multiplexing
- **Hammerspoon** for macOS automation and window management
- **Git** configuration with useful aliases
- **Modern CLI tools**: fzf, ripgrep, fd, lsd, lazygit, and more
- **One-command setup** via `install.sh`
- **Homebrew** package management with Brewfile

## Quick Start

```bash
git clone https://github.com/htlin222/dotfiles.git ~/.dotfiles
~/.dotfiles/install.sh
```

That's all: the same command on macOS and Linux (apt). It installs the packages, sets up zsh and tmux, and links the dotfiles. It never asks questions beyond your system password, moves any file it would replace to `*.backup`, and is safe to re-run.

| Command | What it does |
| --- | --- |
| `./install.sh` | Everything |
| `./install.sh --full` | Everything, with all ~600 packages in `Brewfile` instead of the essentials in `Brewfile.core` |
| `./install.sh link` | Only link the dotfiles |
| `./install.sh check` | Report what is missing, change nothing |

Steps can be combined, e.g. `./install.sh packages hooks`. See `./install.sh --help`.

## What's Included

| Category    | Files                            |
| ----------- | -------------------------------- |
| Shell       | `.zshrc`, `.zshenv`, `.zprofile` |
| Git         | `.gitconfig`, `.gitignore`       |
| tmux        | `.tmux.conf`                     |
| Neovim      | `.config/nvim/`                  |
| Hammerspoon | `.hammerspoon/`                  |
| R           | `.Rprofile`                      |

## Optional: Fix Homebrew PATH

If Homebrew binaries don't appear in `/usr/local/bin`:

```bash
sudo mkdir -p /usr/local/bin && \
sudo ln -s /opt/homebrew/bin/im-select /usr/local/bin/im-select && \
sudo ln -s /opt/homebrew/bin/nvim /usr/local/bin/nvim && \
sudo ln -s /opt/homebrew/bin/node /usr/local/bin/node
```

## Optional: Python Setup with pyenv

```bash
# Find and install Python version
pyenv install -l | grep 3\\.12\\.
pyenv install 3.12.0

# Create virtualenv for Neovim
pyenv virtualenv 3.12.0 neovim3
pyenv activate neovim3
pip install neovim pynvim
pyenv deactivate
```

## macOS Settings

Optional, and not run by `install.sh`. Read it first: among other things it turns off the warning macOS shows before opening downloaded apps.

```bash
~/.dotfiles/osx/set-defaults.sh
```

## Troubleshooting

### App shows "damaged, can't be opened"

```bash
sudo xattr -r -d com.apple.quarantine /path/to/app.app
```

## Documentation

For a comprehensive guide to terminal-based development workflow, see the [docs](docs/) directory, which contains "The Terminal Way" - a complete guide covering:

- Shell configuration and customization
- tmux for terminal multiplexing
- Neovim setup and usage
- Modern CLI tools (fzf, ripgrep, fd, etc.)
- Git workflow optimization
- And much more...

Read the full guide at **[the-terminal-way.netlify.app](https://the-terminal-way.netlify.app/)**.

## Disclaimer

**USE AT YOUR OWN RISK.** This repository contains my personal configuration files and scripts. Before using:

1. **Review the code** - Understand what each script does before running it
2. **Backup your data** - These scripts may overwrite existing configuration files
3. **No warranty** - This software is provided "as is", without warranty of any kind
4. **Not responsible** - I am not responsible for any damage or data loss caused by using these dotfiles
5. **Test first** - Consider testing on a virtual machine before applying to your main system

The scripts include operations that:

- Modify system preferences
- Create/overwrite symlinks in your home directory
- Install software packages
- Change shell configurations

**Always backup your existing dotfiles before running the installer.**

## License

MIT License - See [LICENSE.md](LICENSE.md) for details.

## Acknowledgments

Inspired by various dotfiles repositories in the community. Special thanks to all the open-source tools and their maintainers.
