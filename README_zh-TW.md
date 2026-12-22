---
title: "htlin 的 dotfiles"
slug: "readme-zh-tw"
date: "2023-02-16"
enableToc: false
---

# htlin 的 dotfiles

> Dotfiles 是你個人化系統的方式，這是我的設定檔。

這是我個人的 macOS 開發環境設定檔，包含 Zsh、Neovim、tmux 以及各種現代化命令列工具的配置。

**[English README](README.md)**

## 功能特色

- **Zsh** 搭配 Oh-My-Zsh 與 Powerlevel10k 主題
- **Neovim** 編輯器配置
- **tmux** 終端多工管理
- **Git** 設定檔與實用別名
- **現代化命令列工具**：fzf、ripgrep、fd、lsd、lazygit 等
- **自動化安裝**：`install.sh` 一鍵設定
- **Homebrew** 套件管理與 Brewfile

## 快速開始

```bash
git clone https://github.com/htlin222/dotfiles.git ~/.dotfiles
~/.dotfiles/install.sh
```

這樣就好，macOS 和 Linux（apt）用同一個指令。它會安裝套件、設定 zsh 與 tmux，再連結設定檔。除了系統密碼不會問任何問題，原有檔案會移到 `*.backup`，重複執行也沒關係。

| 指令 | 作用 |
| --- | --- |
| `./install.sh` | 全部執行 |
| `./install.sh --full` | 全部執行，並安裝 `Brewfile` 的約 600 個套件，而不是只裝 `Brewfile.core` 的必備套件 |
| `./install.sh link` | 只連結設定檔 |
| `./install.sh check` | 只回報缺了什麼，不做任何變更 |

步驟可以組合，例如 `./install.sh packages hooks`。詳見 `./install.sh --help`。

## 包含內容

| 類別   | 檔案                             |
| ------ | -------------------------------- |
| Shell  | `.zshrc`、`.zshenv`、`.zprofile` |
| Git    | `.gitconfig`、`.gitignore`       |
| tmux   | `.tmux.conf`                     |
| Neovim | `.config/nvim/`                  |
| R      | `.Rprofile`                      |

## 選用：修復 Homebrew PATH

如果 Homebrew 安裝的程式沒有出現在 `/usr/local/bin`：

```bash
sudo mkdir -p /usr/local/bin && \
sudo ln -s /opt/homebrew/bin/im-select /usr/local/bin/im-select && \
sudo ln -s /opt/homebrew/bin/nvim /usr/local/bin/nvim && \
sudo ln -s /opt/homebrew/bin/node /usr/local/bin/node
```

## 選用：使用 pyenv 設定 Python

```bash
# 尋找並安裝 Python 版本
pyenv install -l | grep 3\\.12\\.
pyenv install 3.12.0

# 為 Neovim 建立虛擬環境
pyenv virtualenv 3.12.0 neovim3
pyenv activate neovim3
pip install neovim pynvim
pyenv deactivate
```

## macOS 系統設定

選用，`install.sh` 不會自動執行。請先看過內容：其中一項會關閉 macOS 開啟下載 App 前的警告。

```bash
~/.dotfiles/osx/set-defaults.sh
```

## 疑難排解

### 應用程式顯示「已損毀，無法打開」

```bash
sudo xattr -r -d com.apple.quarantine /path/to/app.app
```

## 文件

如需完整的終端機開發工作流程指南，請參閱 [docs](docs/) 目錄，其中包含《終端人生》(The Terminal Way) 完整指南，涵蓋：

- Shell 設定與客製化
- tmux 終端多工管理
- Neovim 設定與使用
- 現代化命令列工具（fzf、ripgrep、fd 等）
- Git 工作流程優化
- 以及更多內容

## 免責聲明

**使用風險自負。** 此儲存庫包含我個人的設定檔與腳本。使用前請注意：

1. **檢視程式碼** - 在執行任何腳本前，請先了解其功能
2. **備份資料** - 這些腳本可能會覆蓋現有的設定檔
3. **無保固** - 本軟體以「現狀」提供，不提供任何形式的保證
4. **不負責任** - 對於使用這些 dotfiles 造成的任何損害或資料遺失，本人概不負責
5. **先行測試** - 建議先在虛擬機器上測試，再套用到主系統

這些腳本包含的操作：

- 修改系統偏好設定
- 在家目錄建立或覆蓋符號連結
- 安裝軟體套件
- 變更 Shell 設定

**在執行安裝腳本前，請務必備份現有的 dotfiles。**

## 授權條款

MIT 授權條款 - 詳細授權資訊請參閱各別檔案。

## 致謝

靈感來自社群中眾多 dotfiles 專案。特別感謝所有開源工具及其維護者。
