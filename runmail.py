"""RunMail Notify — completion email for local commands."""
import argparse
import getpass
import json
import os
from pathlib import Path
import re
import smtplib
import ssl
import subprocess
import sys
import tempfile
import time
import warnings
from datetime import datetime
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

__version__ = '0.1.3'
VERSION_INFO = (
    f'RunMail Notify {__version__}\n'
    'Affiliation: National University of Defense Technology (NUDT)\n'
    'Developer: liangshiwen\n'
    'Email: liangshiwen@nudt.edu.cn'
)


def config_path():
    if os.name == 'nt':
        root = Path(os.getenv('APPDATA') or Path.home() / 'AppData/Roaming')
    elif sys.platform == 'darwin':
        root = Path.home() / 'Library/Application Support'
    else:
        root = Path(os.getenv('XDG_CONFIG_HOME') or Path.home() / '.config')
    if not root.is_absolute():
        raise ValueError('配置根目录必须为绝对路径')
    return root / 'runmail-notify/config.json'


def validate(c):
    fields = {'sender', 'recipient', 'host', 'port', 'tls', 'source'}
    if not isinstance(c, dict) or set(c) != fields:
        raise ValueError('配置不完整，请运行 notify --setup')
    for k in fields - {'port'}:
        if not isinstance(c[k], str):
            raise ValueError('配置格式错误')
    for k in ('sender', 'recipient'):
        if not re.fullmatch(r'[A-Za-z0-9_.+%-]+@[A-Za-z0-9.-]+', c[k]):
            raise ValueError('请填写单个邮箱地址，不带姓名')
    if not re.fullmatch(r'[a-zA-Z0-9.-]+', c['host']):
        raise ValueError('SMTP 主机应为域名，不带协议和端口')
    if type(c['port']) is not int or not 1 <= c['port'] <= 65535:
        raise ValueError('SMTP 端口无效')
    if c['tls'] not in ('ssl', 'starttls') or c['source'] not in ('ask', 'env', 'vault'):
        raise ValueError('加密方式或授权码来源无效')
    return c


def save(path, c):
    validate(c)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(json.dumps(c, indent=2).encode())
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def ask(label, default=''):
    suffix = f' [{default}]' if default else ''
    return input(f'{label}{suffix} > ').strip() or default


def prompt_secret():
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        value = getpass.getpass('邮箱 SMTP 授权码（输入隐藏）> ')
    if not value:
        raise ValueError('授权码为空')
    return value


def vault(c, new=None):
    service = f"runmail-notify/{c['host']}:{c['port']}/{c['tls']}"
    try:
        import keyring
        backend = keyring.get_keyring()
        if type(backend).__module__ not in {'keyring.backends.Windows', 'keyring.backends.macOS',
                                             'keyring.backends.SecretService', 'keyring.backends.kwallet'}:
            raise RuntimeError
        if new is not None:
            backend.set_password(service, c['sender'], new)
        else:
            return backend.get_password(service, c['sender'])
    except Exception:
        raise ValueError('系统密钥环不可用，请安装 vault 扩展或改选 ask / env') from None


def setup(path):
    if path.exists() and ask('覆盖现有设置？输入 yes 确认', 'no') != 'yes':
        print('已保留原设置')
        return
    sender = ask('发件邮箱')
    recipient = ask('接收提醒的邮箱', sender)
    domain = sender.rpartition('@')[2].lower()
    default_host = {'qq.com': 'smtp.qq.com', 'foxmail.com': 'smtp.qq.com',
                    '163.com': 'smtp.163.com', '126.com': 'smtp.126.com',
                    'gmail.com': 'smtp.gmail.com'}.get(domain, '')
    host = ask('SMTP 主机（请核对服务商域名）', default_host)
    tls = ask('加密方式 ssl / starttls', 'ssl').lower()
    port = int(ask('端口', '465' if tls == 'ssl' else '587'))
    source = ask('授权码来源 ask 每次输入 / env 环境变量 / vault 系统密钥环', 'ask')
    c = validate(dict(sender=sender, recipient=recipient, host=host, tls=tls, port=port, source=source))
    if source == 'vault':
        vault(c, prompt_secret())
    save(path, c)
    print(f'配置已保存到 {path}')
    if source == 'env':
        print('运行前请在当前终端设置 RUNMAIL_SMTP_PASSWORD')
    print('运行 notify --test 发送测试邮件')


def secret(c):
    if c['source'] == 'ask':
        return prompt_secret()
    value = os.getenv('RUNMAIL_SMTP_PASSWORD') if c['source'] == 'env' else vault(c)
    if not value:
        raise ValueError('未找到 SMTP 授权码，请检查来源或重新运行 notify --setup')
    return value


def send(c, password, subject, body):
    msg = EmailMessage()
    msg['From'], msg['To'] = c['sender'], c['recipient']
    msg['Subject'] = f'[RunMail] {subject}'
    msg['Date'] = formatdate(localtime=True)
    msg['Message-ID'] = make_msgid(domain=c['sender'].split('@')[1])
    msg.set_content(body)
    context = ssl.create_default_context()
    args = (c['host'], c['port'])
    if c['tls'] == 'ssl':
        client = smtplib.SMTP_SSL(*args, context=context, timeout=15)
    else:
        client = smtplib.SMTP(*args, timeout=15)
    with client:
        if c['tls'] == 'starttls':
            client.starttls(context=context)
        client.login(c['sender'], password)
        client.send_message(msg)


def run(command):
    env = os.environ.copy()
    env.pop('RUNMAIL_SMTP_PASSWORD', None)
    try:
        rc = subprocess.run(command, env=env, check=False).returncode
        return 128 - rc if rc < 0 else rc
    except FileNotFoundError:
        print('找不到命令，请检查路径', file=sys.stderr)
        return 127
    except OSError as exc:
        print(f'无法启动命令 ({type(exc).__name__})', file=sys.stderr)
        return 126
    except KeyboardInterrupt:
        return 130


def _prepare_output():
    """Avoid crashing when a redirected Windows stream cannot encode Chinese."""
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream is not None and hasattr(stream, 'reconfigure'):
                stream.reconfigure(errors='replace')
        except (AttributeError, OSError, ValueError):
            pass


def main(argv=None):
    _prepare_output()
    parser = argparse.ArgumentParser(
        prog='notify', description='运行命令，结束后通过邮件报告状态、耗时和退出码。',
        formatter_class=argparse.RawTextHelpFormatter,
        epilog='首次使用\n  notify --setup\n  notify --test\n\n'
               '运行示例\n  notify ./omp.sh\n  notify --name "计算实验" python train.py --epochs 50',
    )
    parser.add_argument('-V', '--version', action='version', version=VERSION_INFO,
                        help='显示版本和开发者信息')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--setup', action='store_true', help='配置邮箱')
    mode.add_argument('--test', action='store_true', help='发送测试邮件')
    parser.add_argument('--name', help='邮件中的任务名，默认只显示可执行文件名')
    parser.add_argument('command', nargs=argparse.REMAINDER, help='要运行的命令及参数')
    a = parser.parse_args(argv)
    cmd = a.command
    if cmd[:1] == ['--']:
        cmd = cmd[1:]
    if (a.setup or a.test) and cmd:
        parser.error('配置和测试模式不接受命令')
    if not (a.setup or a.test or cmd):
        parser.print_help()
        return 2
    try:
        path = config_path()
        if a.setup:
            setup(path)
            return 0
        if not path.is_file():
            raise ValueError('请先运行 notify --setup')
        c = validate(json.loads(path.read_text(encoding='utf-8')))
        password = secret(c)
    except (OSError, EOFError, ValueError, getpass.GetPassWarning) as exc:
        print(f'配置失败，任务未启动。{exc}', file=sys.stderr)
        return 2

    rc = 0
    if a.test:
        subject, body = '测试通知', '收到这封邮件说明通知链路已打通。'
    else:
        name = ' '.join((a.name or Path(cmd[0]).name).split())[:100] or '任务'
        start = time.monotonic()
        rc = run(cmd)
        duration = time.monotonic() - start
        status = '成功' if rc == 0 else ('中断' if rc == 130 else '失败')
        subject = f'{status} · {name}'
        body = (f'{subject}\n退出码 {rc}\n耗时 {duration:.2f} 秒\n'
                f'结束时间 {datetime.now().astimezone().isoformat(timespec="seconds")}')
        print(body, file=sys.stderr)
    try:
        send(c, password, subject, body)
        print('SMTP 服务器已接受邮件', file=sys.stderr)
    except Exception as exc:
        print(f'邮件通知失败 ({type(exc).__name__})，请用 notify --test 检查设置', file=sys.stderr)
        if a.test:
            return 1
    return rc


if __name__ == '__main__':
    sys.exit(main())
