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

__version__ = '0.2.0'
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
        raise ValueError('Configuration root must be an absolute path.')
    return root / 'runmail-notify/config.json'


def validate(c):
    fields = {'sender', 'recipient', 'host', 'port', 'tls', 'source'}
    if not isinstance(c, dict) or set(c) != fields:
        raise ValueError('Configuration is incomplete; run notify --setup.')
    for k in fields - {'port'}:
        if not isinstance(c[k], str):
            raise ValueError('Invalid configuration format.')
    for k in ('sender', 'recipient'):
        if not re.fullmatch(r'[A-Za-z0-9_.+%-]+@[A-Za-z0-9.-]+', c[k]):
            raise ValueError('Enter a single email address without a display name.')
    if not re.fullmatch(r'[a-zA-Z0-9.-]+', c['host']):
        raise ValueError('SMTP host must be a hostname without a scheme or port.')
    if type(c['port']) is not int or not 1 <= c['port'] <= 65535:
        raise ValueError('Invalid SMTP port.')
    if c['tls'] not in ('ssl', 'starttls') or c['source'] not in ('ask', 'env', 'vault'):
        raise ValueError('Invalid encryption mode or secret source.')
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
        value = getpass.getpass('SMTP authorization code (hidden input) > ')
    if not value:
        raise ValueError('Authorization code is empty.')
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
        raise ValueError('System keyring is unavailable; install the vault extra or choose ask / env.') from None


def setup(path):
    if path.exists() and ask('Overwrite existing settings? type yes to confirm', 'no') != 'yes':
        print('Existing settings kept.')
        return
    sender = ask('Sender email')
    recipient = ask('Recipient email', sender)
    domain = sender.rpartition('@')[2].lower()
    default_host = {'qq.com': 'smtp.qq.com', 'foxmail.com': 'smtp.qq.com',
                    '163.com': 'smtp.163.com', '126.com': 'smtp.126.com',
                    'gmail.com': 'smtp.gmail.com'}.get(domain, '')
    host = ask('SMTP host (verify your email provider)', default_host)
    tls = ask('Encryption ssl / starttls', 'ssl').lower()
    port = int(ask('Port', '465' if tls == 'ssl' else '587'))
    source = ask('Secret source: ask (prompt each time) / env (environment variable) / vault (system keyring)', 'ask')
    c = validate(dict(sender=sender, recipient=recipient, host=host, tls=tls, port=port, source=source))
    if source == 'vault':
        vault(c, prompt_secret())
    save(path, c)
    print(f'Configuration saved to {path}')
    if source == 'env':
        print('Set RUNMAIL_SMTP_PASSWORD in the current terminal before running.')
    print('Run notify --test to send a test email.')


def secret(c):
    if c['source'] == 'ask':
        return prompt_secret()
    value = os.getenv('RUNMAIL_SMTP_PASSWORD') if c['source'] == 'env' else vault(c)
    if not value:
        raise ValueError('SMTP authorization code not found; check the source or rerun notify --setup.')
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
        print('Command not found; check the path.', file=sys.stderr)
        return 127
    except OSError as exc:
        print(f'Could not start command ({type(exc).__name__}).', file=sys.stderr)
        return 126
    except KeyboardInterrupt:
        return 130


def _prepare_output():
    """Avoid crashing when a redirected Windows stream cannot encode non-ASCII text."""
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream is not None and hasattr(stream, 'reconfigure'):
                stream.reconfigure(errors='replace')
        except (AttributeError, OSError, ValueError):
            pass


def main(argv=None):
    _prepare_output()
    parser = argparse.ArgumentParser(
        prog='notify', description='Run a command and email its status, duration, and exit code when it finishes.',
        formatter_class=argparse.RawTextHelpFormatter,
        epilog='First time\n  notify --setup\n  notify --test\n\n'
               'Examples\n  notify ./omp.sh\n  notify --name "training run" python train.py --epochs 50',
    )
    parser.add_argument('-V', '--version', action='version', version=VERSION_INFO,
                        help='Show version and developer information')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--setup', action='store_true', help='Configure email settings')
    mode.add_argument('--test', action='store_true', help='Send a test email')
    parser.add_argument('--name', help='Task name shown in the email; defaults to the executable name')
    parser.add_argument('command', nargs=argparse.REMAINDER, help='Command and arguments to run')
    a = parser.parse_args(argv)
    cmd = a.command
    if cmd[:1] == ['--']:
        cmd = cmd[1:]
    if (a.setup or a.test) and cmd:
        parser.error('Setup and test modes do not accept a command.')
    if not (a.setup or a.test or cmd):
        parser.print_help()
        return 2
    try:
        path = config_path()
        if a.setup:
            setup(path)
            return 0
        if not path.is_file():
            raise ValueError('Run notify --setup first.')
        c = validate(json.loads(path.read_text(encoding='utf-8')))
        password = secret(c)
    except (OSError, EOFError, ValueError, getpass.GetPassWarning) as exc:
        print(f'Configuration failed; the command was not started. {exc}', file=sys.stderr)
        return 2

    rc = 0
    if a.test:
        subject, body = 'Test notification', 'If you received this email, the notification pipeline is working.'
    else:
        name = ' '.join((a.name or Path(cmd[0]).name).split())[:100] or 'task'
        start = time.monotonic()
        rc = run(cmd)
        duration = time.monotonic() - start
        status = 'Success' if rc == 0 else ('Interrupted' if rc == 130 else 'Failed')
        subject = f'{status} · {name}'
        body = (f'{subject}\nExit code {rc}\nDuration {duration:.2f} seconds\n'
                f'Finished at {datetime.now().astimezone().isoformat(timespec="seconds")}')
        print(body, file=sys.stderr)
    try:
        send(c, password, subject, body)
        print('SMTP server accepted the email.', file=sys.stderr)
    except Exception as exc:
        print(f'Email notification failed ({type(exc).__name__}); run notify --test to check settings.', file=sys.stderr)
        if a.test:
            return 1
    return rc


if __name__ == '__main__':
    sys.exit(main())
