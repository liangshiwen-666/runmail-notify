# RunMail Notify

**在命令前加上 `notify`，等程序结束时收一封邮件。** 适合耗时的编译、计算实验和批处理。保留终端实时输出、当前工作目录和任务退出码。支持 Windows、Linux、WSL 与 macOS，基础版只用 Python 3.10+ 标准库。

```bash
notify ./omp.sh
notify --name "训练模型" python train.py --epochs 50
```

邮件示例

```text
[RunMail] 成功 · omp.sh

成功 · omp.sh
退出码 0
耗时 182.64 秒
结束时间 2026-12-15T20:42:36+08:00
```

## 安装

下载源码 ZIP，解压后在含有 `pyproject.toml` 的目录打开终端。推荐使用 [pipx](https://pipx.pypa.io/stable/installation/) 隔离安装，让命令在任意目录可用。

```sh
pipx install .
pipx ensurepath
```

也可以在下载的 wheel 所在目录执行 `pipx install ./runmail_notify-0.1.1-py3-none-any.whl`。重开终端。已有同名命令时用 `runmail-notify` 代替 `notify`。用 `type -a notify` 或 PowerShell 的 `Get-Command notify -All` 检查实际调用的版本。不要覆盖已有的个人脚本。

**快速试用**　没有 pipx 时，在解压目录用 `python3 runmail.py --setup`、`python3 runmail.py --test`、`python3 runmail.py bash ./omp.sh`。Windows 将 `python3` 换成 `py -3`，并使用本机可执行的命令。也支持在已激活的虚拟环境中 `python -m pip install .`。

## 帮助和版本

`notify --help`（简写 `-h`）显示选项和示例。`notify --version`（简写 `-V`）显示以下信息。两者无需配置邮箱，也不会发送邮件。

```text
RunMail Notify 0.1.1
Affiliation: National University of Defense Technology (NUDT)
Developer: liangshiwen
Email: liangshiwen@nudt.edu.cn
```

## 第一次使用

```sh
notify --setup
notify --test
```

1. 输入发件邮箱。收件人留空会发给自己。检查 SMTP 主机是否属于邮箱服务商。QQ、Foxmail、163、126 和 Gmail 有预设，其他服务可以手动填入。
2. QQ 邮箱可用 `smtp.qq.com`、`ssl`、`465`。在邮箱服务商处开启 SMTP，按提示获取专用授权码。也支持 `starttls`，常用端口为 `587`。登录用户名为完整发件地址，仅支持授权码或密码形式的 SMTP 登录。
3. 选择授权码来源。测试邮件需要单独执行 `--test`，设置过程不会发信。看到服务器已接受后，请检查收件箱和垃圾邮件。

| 来源 | 使用方法 |
| --- | --- |
| `ask`（默认） | 每次在程序启动前隐藏输入，任务结束无需等你回来。 |
| `vault` | 安装时用 `pipx install '.[vault]'`，已安装时用 `pipx inject runmail-notify keyring`。配置时输入一次。支持 Windows 凭据管理器、macOS 钥匙串及可用的 Secret Service / KWallet 后端。没有可用后端时改用下列方式。 |
| `env` | 从当前环境读取 `RUNMAIL_SMTP_PASSWORD`。适合 WSL 或自动化。工具会移除传给子命令的该变量。 |

WSL / Bash 选 `env` 时可在当前终端执行以下命令。输入的授权码不会写入命令历史。不要将它粘贴进脚本或 Git 仓库。

```bash
read -rsp 'SMTP 授权码 > ' RUNMAIL_SMTP_PASSWORD; echo
export RUNMAIL_SMTP_PASSWORD
notify --test
notify ./omp.sh
unset RUNMAIL_SMTP_PASSWORD
```

## 日常使用

在项目目录运行，程序的参数原样传递。选项放在命令名之前。

```bash
# Linux / WSL / macOS，脚本没有执行权限时也能用
notify bash ./omp.sh
# 多条命令只发一封邮件
notify --name '编译和运行' bash -c 'gcc -O2 demo.c -o demo && ./demo'
```

```powershell
# Windows PowerShell
notify --name '等待五秒' powershell.exe -NoProfile -Command "Start-Sleep 5"
notify py -3 train.py
```

不要关闭运行中的终端或让电脑关机。工具等待的是直接启动的命令，后台任务或排队提交命令返回时就会通知。不会自动解析管道或 shell 内置命令。任务失败也会通知，发信失败会在标准错误显示提示，保持原任务退出码。启动前配置失败返回 2，找不到命令返回 127，无法启动返回 126，测试发信失败返回 1。

## 隐私与卸载

邮件只包含任务名、状态、耗时、退出码和结束时间。默认名称是可执行文件名，不包含参数、路径或输出。请避免在自定义名称中填写敏感信息。配置文件保存邮箱地址、服务器和授权码来源，禁止把配置文件提交到公开仓库。

| 系统 | 配置位置 |
| --- | --- |
| Linux / WSL | `~/.config/runmail-notify/config.json`，遵循 `XDG_CONFIG_HOME` |
| macOS | `~/Library/Application Support/runmail-notify/config.json` |
| Windows | `%APPDATA%\runmail-notify\config.json` |

重新设置用 `notify --setup`。卸载用 `pipx uninstall runmail-notify`。配置与密钥环条目单独保留，可在上述目录和系统密钥环中按 `runmail-notify` 查找并清理。授权码泄露时请在邮箱服务商处撤销。

## 开发与发布

在仓库根目录运行 `python -m unittest discover -s tests -v`，测试使用模拟 SMTP 和本地回环地址，不发送外部邮件。`python -m pip wheel . --no-deps -w dist` 生成通用 wheel。GitHub Actions 在三个系统测试并上传 wheel 构建产物。发布时将对应版本的 wheel 附加到 GitHub Release，用户也可直接下载源码。

MIT License · RunMail Notify contributors
