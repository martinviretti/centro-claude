# Claude Code Command Center

[![Tests](https://github.com/martinviretti/centro-claude/actions/workflows/pruebas.yml/badge.svg)](https://github.com/martinviretti/centro-claude/actions/workflows/pruebas.yml) · [Español](README.md) · [Architecture (Spanish)](ARQUITECTURA.md)

A `/doctor` with a dashboard. This Claude Code plugin audits your whole setup, shows its state in a local dashboard, and fixes it. It checks your configuration against Anthropic's official documentation and recommends changes based on how you work.

> The dashboard and the docs are in Spanish; this README is the English overview.

![Dashboard overview](docs/resumen.jpg)

## What it does

- **Measures your entire Claude Code setup, read-only.** It covers skills, plugins, agents, hooks, connectors and permissions, plus every global and project `CLAUDE.md`. It also looks at how you used all of that in your last 50 sessions, counting only tool names and never reading what you said.
- **Compares it with the official best practices.** There are 39 practices, more than half of them measured automatically, each linked to its official page. This includes the December 2026 guidance:
  - `deny` rules instead of "never" lines in `CLAUDE.md`;
  - a properly configured `autoMode`;
  - flagging broad `allow` rules;
  - `Stop` hooks as mandatory verification;
  - `REVIEW.md`;
  - skills written as fixed step-by-step recipes instead of goals with a clear "done";
  - scheduled tasks for recurring work;
  - plan mode as the default start mode.
- **Really fixes things, from the dashboard.** Every failing check, unmet practice and component has a **Fix with Claude** button. Claude reads your files and the official docs and proposes the exact change. That might mean sending an unused skill to the trash, rewriting a weak description, trimming a `CLAUDE.md`, or adding or removing a permission. You see what goes out and what comes in. If you apply it, a backup is kept and you can undo it.
- **Batch fix plan.** Claude proposes up to 8 fixes, ranked by impact for your profile. You tick the ones you want, and each one is applied with its own backup.
- **History with undo.** "Arreglos hechos" (fixes done) lists every change, with an Undo button on each.
- **Self-correcting.** Every proposal is validated before you see it. If it can't be applied as written, the exact error goes back to Claude for one corrected attempt.
- **Profile-aware.** A short interview, run with `/centro:entrevista` or from the dashboard assistant, ranks recommendations by your work. For example, client data makes permissions and privacy weigh more.
- **Runs on your own account.** The assistant and the fixes use `claude -p` on your machine. There's no API key and no external server.
- **Checks back on its own.** Once a week it re-measures in the background and tells you on startup if your score dropped or something turned red. Otherwise it stays quiet.
- **Keeps itself up to date, on your account.** Every 15 days your own Claude Code downloads the official docs and compares them with the practice list. It adds what's newly recommended and retires what the docs now call outdated, always citing the official page. It doesn't depend on the author or this repo. It uses a little of your plan (one query every 15 days). Set `CENTRO_DIAS_PRACTICAS=0` to turn it off; there's also a "Revisar ahora" (check now) button.

![Fix with Claude: the exact change before applying it](docs/arreglar.jpg)

![Batch fix plan](docs/plan-arreglos.jpg)

![Practice routine: what your own Claude Code added and retired](docs/rutina.jpg)

## Install

You need Claude Code 2.1.162 or newer (`claude --version`; update with `claude update`) and Python 3.9 or newer. With an older Claude Code the dashboard still measures, but it won't query Claude: from that version on, the rules that keep it from reading secrets also apply to its searches on Windows. It uses only the standard library, so there's nothing to install with pip.

```shell
claude plugin marketplace add martinviretti/centro-claude
claude plugin install centro@centro-claude
```

### Without the plugin

Some companies only allow approved marketplaces; in that case, `claude plugin marketplace add` says "blocked by enterprise policy". The dashboard still works, because it's a local Python program:

1. Clone the repo or download the ZIP.
2. **Windows:** double-click `abrir.cmd`. **macOS or Linux:** run `sh abrir.sh`.
3. The first run measures for about a minute, then opens the browser. Your data is stored in `~/.centro-claude`.
4. A **Centro Claude Code** shortcut is left on your desktop (on macOS, in Applications) for next time.

You get the full dashboard, including fixes, the batch plan, history and the assistant. You don't get the `/centro:*` commands or the weekly startup notice; any task scheduler can run `servidor.py --medir` for that.

### Desktop shortcut

The first time the dashboard opens (with or without the plugin) it adds a **Centro Claude Code** shortcut: a `.lnk` on the Windows desktop, a `.desktop` file on the Linux desktop and app menu, and on macOS an app in `~/Applications` (shows up in Launchpad and Spotlight; the Mac desktop is privacy-protected and writing there would trigger a permission prompt you never asked for). It uses the Claude desktop app's icon if you have it installed, or its own otherwise. If you delete it, it won't come back. To recreate it: `python plugins/centro/app/servidor.py --datos ~/.centro-claude --acceso` (with the plugin, the data folder is `~/.claude/plugins/data/centro-centro-claude`). Set `CENTRO_ACCESO=0` to skip it.

### Its own window

The dashboard opens in its own window, with no tabs or address bar, using Edge or Chrome app mode; without either, it opens in your browser. While that window is open, even minimized or after the PC sleeps, the dashboard stays up; it shuts down half an hour after you close it. `CENTRO_VENTANA=0` opens it in your regular browser. A regular tab may be put to sleep by the browser after a long time in the background; if that happens, the dashboard shuts down after half an hour and reopens from the shortcut.

### While Claude works

When a button asks Claude for something (Fix, the batch plan, reviewing practices), the panel shows the current stage, elapsed time and what Claude just did ("Reading skill X", "Searching … in the docs") live. **Cancel**, or closing the panel, stops it right away and changes nothing. **Apply** and **Undo** work the same way: you see the change being applied and remeasured, and how much your score moved.

## Commands

| Command | What it does |
|---|---|
| `/centro:abrir` | Measures your setup and opens the dashboard |
| `/centro:entrevista` | Interviews you and saves your work profile |
| `/centro:recomendar` | Builds a prioritized improvement plan with official links and helps you apply it |

## How it works

The design rule is **Claude proposes, the dashboard executes**. Claude only reads: it drafts the exact change and cites its official source. Deterministic code applies it. That code validates the whole plan before writing anything and only touches Claude Code configuration. It also keeps a backup, moves deleted items to a trash folder instead of erasing them, and can undo every fix. See [ARQUITECTURA.md](ARQUITECTURA.md) for flow diagrams, design decisions, the security model and the local API.

| File | Role |
|---|---|
| `plugins/centro/app/recolectar.py` | Read-only survey. From `env` it reads variable names only, and it never reads MCP headers, hook commands or conversations. |
| `plugins/centro/app/servidor.py` | Local server: `127.0.0.1` only, with a per-session token and a Host header check. It calls `claude -p` read-only and validates its plans, retrying once on failure. |
| `plugins/centro/app/arreglos.py` | Applies fixes. It validates the whole plan first and touches only `CLAUDE.md`, skills, agents and commands, and permissions by key. It backs up first, uses a trash folder and supports undo. |
| `plugins/centro/app/aviso.py` | `SessionStart` hook for the weekly check. It runs in milliseconds and never fails loudly. |
| `plugins/centro/app/index.html` | The dashboard: one file, no dependencies. |

## Privacy and safety

- Nothing leaves your machine except what Claude Code already sends with your account when you use the assistant or a fix.
- `claude -p` runs with `Read`, `Glob` and `Grep` only, plus deny rules on `settings.json`, `.claude.json`, credentials, `.env*`, `~/.ssh` and `~/.aws`. Claude can't write, run commands or read secrets.
- `arreglos.py` rejects anything outside Claude Code configuration. That includes source code, `.env` files, paths outside your home folder, `settings.json` edited as text, and `env` keys.
- Every plan is treated as untrusted input, since Claude may have read a third-party skill with hidden instructions. In `settings.json` a fix can only **tighten** things: add `deny` or `ask` rules, remove `allow` rules, turn plugins and skills off. The only thing it can open is one concrete `allow` rule for Bash or WebFetch, with no wildcards. In the batch plan those fixes start unticked so you review them. It never touches hooks or `env`, and never turns a plugin on.
- Applying is all or nothing. If something fails halfway (say, a file is open in another program), everything is rolled back.
- Undo won't overwrite a later change to the same file; it tells you where the backup is instead.
- Backups copy whole files, `settings.json` included. They stay on your machine, in the data folder, and only the last 100 are kept.

## Tests

```shell
python pruebas/probar.py
```

The tests build a fake home folder and check, end to end:

- the measurement;
- the weekly notice;
- fixes: apply, undo, rollback on failure, and more than 30 forbidden cases;
- retry and batch planning, with a simulated Claude.

They never touch your real setup. GitHub Actions runs them on every push on Windows (Python 3.9 and 3.13), Linux (3.10 and 3.13) and macOS (3.13). It also installs Claude Code from scratch on clean machines for all three systems and installs the Centro both ways: as a plugin (marketplace, install and startup hook) and without it (`abrir.cmd` / `abrir.sh`, until the dashboard responds and leaves the desktop shortcut). A separate job installs exactly the minimum supported Claude Code, 2.1.162, and checks it has every flag the Centro uses.

## Limitations

- On Windows, the weekly notice needs Git Bash or PowerShell 7.
- The dashboard is in Spanish.
- This is not an Anthropic product. It uses Claude Code's public documentation and commands.

## License

MIT
