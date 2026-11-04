# 1Password-backed credentials for CLIs without an official op shell plugin.
# Nothing here calls `op` at shell startup; secrets are resolved only when a
# wrapped command runs (Touch ID via the 1Password app integration).
#
# Items (see each item's notes for scope / rotation):
#   op://Dev/Netlify CLI token/credential
#   op://Dev/npm publish token/credential
#   op://Personal/API PyPi/credential
#   op://Dev/Hugging Face token/credential
#   op://Dev/rclone config password/password

# --- Netlify ---------------------------------------------------------------
# netlify CLI honors NETLIFY_AUTH_TOKEN; token no longer in its config.json.
# `op run` resolves the op:// ref only in the child env (not in this shell).
netlify() {
  NETLIFY_AUTH_TOKEN='op://Dev/Netlify CLI token/credential' \
    op run --no-masking -- command netlify "$@"
}

# --- npm / pnpm ------------------------------------------------------------
# ~/.npmrc holds no token, so installs never need 1Password. Commands that
# need auth run with a throwaway userconfig rendered by `op inject` (0600,
# private dir, removed on exit/interrupt). Uses `command rm` on purpose: a
# trash/graveyard copy of the secret file would defeat the point.
#   npm-auth whoami | npm-auth token list | npm-publish [--access public]
#   pnpm-publish [--no-git-checks]
_op_with_npm_token() (
  emulate -L zsh
  umask 077
  local dir rcfile
  dir="$(mktemp -d "${TMPDIR:-/tmp}/op-npmrc.XXXXXX")" || exit 1
  rcfile="$dir/npmrc"
  trap 'command rm -rf -- "$dir"' EXIT
  trap 'exit 130' INT TERM
  {
    [[ -r "$HOME/.npmrc" ]] && command cat -- "$HOME/.npmrc" && print
    print -r -- '//registry.npmjs.org/:_authToken={{ op://Dev/npm publish token/credential }}'
  } | op inject -o "$rcfile" >/dev/null || exit 1
  npm_config_userconfig="$rcfile" "$@"
)
npm-auth()     { _op_with_npm_token npm "$@"; }
npm-publish()  { _op_with_npm_token npm publish "$@"; }
pnpm-publish() { _op_with_npm_token pnpm publish "$@"; }

# --- PyPI --------------------------------------------------------------------
# ~/.pypirc keeps username=__token__ only.
#   pypi-publish [dist/*]        -> uv publish
#   pypi-twine upload dist/*     -> twine (via uvx)
pypi-publish() {
  UV_PUBLISH_TOKEN='op://Personal/API PyPi/credential' \
    op run --no-masking -- uv publish "$@"
}
pypi-twine() {
  TWINE_USERNAME='__token__' TWINE_PASSWORD='op://Personal/API PyPi/credential' \
    op run --no-masking -- uvx twine "$@"
}

# --- Hugging Face ------------------------------------------------------------
# Token file (~/.cache/huggingface/token) removed; huggingface_hub reads HF_TOKEN.
# Public models and the local cache work without it; gated/private repos and
# uploads need the token -> run through hf / huggingface-cli / hf-env.
#   hf-env python train.py | hf-env uv run app.py | hf-env jupyter lab
hf-env() {
  HF_TOKEN='op://Dev/Hugging Face token/credential' \
    op run --no-masking -- "$@"
}
hf()              { hf-env command hf "$@"; }
huggingface-cli() { hf-env command huggingface-cli "$@"; }

# --- rclone ------------------------------------------------------------------
# rclone.conf is encrypted; rclone runs this command only when it needs to
# decrypt (lazy). rclone splits it like CSV on spaces, so use double quotes.
export RCLONE_PASSWORD_COMMAND='op read --no-newline "op://Dev/rclone config password/password"'
