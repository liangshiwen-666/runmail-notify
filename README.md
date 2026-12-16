# RunMail Notify

**Prefix a command with `notify` and receive an email when it finishes.** Built for long compilations, computation jobs, and batch tasks. It preserves live terminal output, the current working directory, and the task exit code. It supports Windows, Linux, WSL, and macOS, and the core package uses only the Python 3.10+ standard library.

```bash
notify ./omp.sh
notify --name "training run" python train.py --epochs 50
```

Example email:

```text
[RunMail] Success · omp.sh

Success · omp.sh
Exit code 0
Duration 182.64 seconds
Finished at 2026-12-15T20:42:36+08:00
```

## Installation

Download the source ZIP, extract it, and open a terminal in the directory containing `pyproject.toml`. [pipx](https://pipx.pypa.io/stable/installation/) is recommended for an isolated installation that makes the command available from any directory.

```sh
pipx install .
pipx ensurepath
```

You can also run `pipx install ./runmail_notify-0.2.0-py3-none-any.whl` from the directory containing the downloaded wheel. Reopen your terminal. If another command named `notify` already exists, use `runmail-notify` instead. Check which executable is being called with `type -a notify` or `Get-Command notify -All` in PowerShell. Do not overwrite an existing personal script.

**Quick try** — without pipx, run `python3 runmail.py --setup`, `python3 runmail.py --test`, and `python3 runmail.py bash ./omp.sh` from the extracted directory. On Windows, use `py -3` instead of `python3` and use commands executable on that system. You can also run `python -m pip install .` inside an activated virtual environment.

## Help and version

`notify --help` (or `-h`) shows the options and examples. `notify --version` (or `-V`) prints the following details. Neither requires email configuration, and neither sends a message.

```text
RunMail Notify 0.2.0
Affiliation: National University of Defense Technology (NUDT)
Developer: liangshiwen
Email: liangshiwen@nudt.edu.cn
```

## First run

```sh
notify --setup
notify --test
```

1. Enter the sender email address. Leave the recipient blank to send to yourself. Check that the SMTP host belongs to your email provider. QQ Mail, Foxmail, 163, 126, and Gmail have presets; other providers can be entered manually.
2. For QQ Mail, use `smtp.qq.com`, `ssl`, and port `465`. Enable SMTP in your provider's settings and obtain the dedicated authorization code as instructed. `starttls` is also supported, usually on port `587`. The login username is the full sender address; only authorization-code or password-based SMTP login is supported.
3. Choose where the authorization code comes from. Run `notify --test` explicitly to send a test message; setup itself does not send email. After the server accepts the message, check your inbox and spam folder.

| Source | How it works |
| --- | --- |
| `ask` (default) | Hidden input before the command starts. No action is needed when the task ends. |
| `vault` | Install with `pipx install '.[vault]'`, or run `pipx inject runmail-notify keyring` if already installed. Enter the code once during setup. Uses Windows Credential Manager, macOS Keychain, or an available Secret Service / KWallet backend. If no backend is available, choose another source. |
| `env` | Reads `RUNMAIL_SMTP_PASSWORD` from the current environment. Useful for WSL and automation. The variable is removed before passing the environment to child commands. |

For WSL or Bash with `env`, run the following in the current terminal. The authorization code will not appear in shell history. Do not paste it into scripts or Git repositories.

```bash
read -rsp 'SMTP authorization code > ' RUNMAIL_SMTP_PASSWORD; echo
export RUNMAIL_SMTP_PASSWORD
notify --test
notify ./omp.sh
unset RUNMAIL_SMTP_PASSWORD
```

## Daily usage

Run from the project directory. Arguments for the task are passed through unchanged. Put options before the command name.

```bash
# Linux / WSL / macOS; works even if the script is not executable
notify bash ./omp.sh
# One email for multiple commands
notify --name 'build and run' bash -c 'gcc -O2 demo.c -o demo && ./demo'
```

```powershell
# Windows PowerShell
notify --name 'wait five seconds' powershell.exe -NoProfile -Command "Start-Sleep 5"
notify py -3 train.py
```

Do not close the running terminal or shut down the computer. The tool waits for the directly launched command; background jobs or queued submissions trigger the notification when the submission command returns. Pipes and shell built-ins are not interpreted automatically. Failed tasks also trigger notifications. If sending email fails, a message is written to standard error while the original task exit code is preserved. Configuration failures before launch return 2, command not found returns 127, failure to start returns 126, and a failed test email returns 1.

## Privacy and uninstall

The email contains only the task name, status, duration, exit code, and finish time. The default name is the executable filename and does not include arguments, paths, or output. Avoid sensitive information in custom task names. The configuration file stores email addresses, the server, and the authorization-code source; never commit it to a public repository.

| System | Configuration location |
| --- | --- |
| Linux / WSL | `~/.config/runmail-notify/config.json`, honoring `XDG_CONFIG_HOME` |
| macOS | `~/Library/Application Support/runmail-notify/config.json` |
| Windows | `%APPDATA%\runmail-notify\config.json` |

Run `notify --setup` to reconfigure. Uninstall with `pipx uninstall runmail-notify`. The configuration file and keyring entry remain separately; look for `runmail-notify` in the locations above and in your system keyring. If an authorization code is exposed, revoke it with your email provider.

## Development and release

From the repository root, run `python -m unittest discover -s tests -v`. Tests use mocked SMTP and a local loopback server; they do not send external email. Run `python -m pip wheel . --no-deps -w dist` to build a universal wheel. GitHub Actions tests on all three operating systems and uploads the wheel artifact. Attach the wheel for each version to a GitHub Release; users can also download the source archive.

MIT License · RunMail Notify contributors
