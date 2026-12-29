
# --- from Arch_DotFiles ---
export PATH="$HOME/.local/bin:$PATH"
if [[ $- == *i* ]]; then
  command -v starship > /dev/null && eval "$(starship init bash)"

  # Animated Arch logo (~/.local/bin/archfetch). It plays until a key is pressed, so only a
  # single frame where a program may be waiting for the shell: "bash -ic" and VS Code.
  if [[ $- == *c* || $TERM_PROGRAM == vscode ]]; then
    archfetch --still
  else
    archfetch --startup
    unset STARSHIP_START_TIME  # or the first prompt says how long the animation took
  fi
fi
# --- end of Arch_DotFiles ---
