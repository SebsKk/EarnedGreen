# Install the awbp command

Earned Green's command line is `awbp`. It reads `Knowledge/`, `Core/`, `Runtime/` and the rest of
its clone, so it is installed **editable, from a clone**, and the clone stays where it is. There is
no other install: a regular wheel or a PyPI package would cut `awbp` off from those folders.

## Prerequisites

- Python 3.11 or newer.
- git.
- One of [uv](https://docs.astral.sh/uv/) or [pipx](https://pipx.pypa.io/). Neither is needed for the
  fallback at the end of this page.

## Install

Clone once, into a folder you will keep:

```sh
git clone https://github.com/Hermes-Intelligence/EarnedGreen.git earned-green
```

Then, from the folder that holds the clone, with uv:

```sh
uv tool install -e ./earned-green
```

or with pipx:

```sh
pipx install -e ./earned-green
```

The same lines work in bash, zsh, cmd.exe, Windows PowerShell and pwsh. If the shell then says
`awbp` is not found, put the tool folder on PATH once (`uv tool update-shell` or `pipx ensurepath`)
and open a new terminal.

## Check it

From any folder:

```sh
awbp --version
awbp demo
```

`awbp --version` prints the release of the clone's `Runtime/stable/manifest.json`. `awbp demo` runs
a short demo on the fixture shipped in the clone, never on the folder you are in.

## Update, move, remove

- **Update:** `git pull` in the clone. The install is editable, so `awbp` runs the new code at once.
- **Moved or deleted the clone:** install again from the new place, with `--reinstall` for uv
  (`uv tool install -e ./earned-green --reinstall`) or `--force` for pipx
  (`pipx install -e ./earned-green --force`).
- **Remove:** `uv tool uninstall earned-green` or `pipx uninstall earned-green`. The clone is untouched.

## What awbp prints

Every next step awbp prints, and the `cli` that the MCP tool `eg_status` returns, is a plain
`awbp ...` only when the first `awbp` on PATH is the editable install of that same clone. Otherwise
it prints the fallback below with the full paths, so a printed command always runs as shown. Set
`AWBP_CLI_FORM=path` to always get the full-path form.

## Fallback: no install

Everything works without installing. Run the script of the clone with Python 3.11 or newer:

```sh
python -B <earned-green>/awbp/awbp.py --version
```

`<earned-green>` is the path of the clone. On macOS and Linux the interpreter may be called
`python3`. Every `awbp <subcommand>` in the guides is the same as
`python -B <earned-green>/awbp/awbp.py <subcommand>`.
