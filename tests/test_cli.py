import io
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from email import policy
from email.parser import BytesParser
from unittest.mock import patch

import runmail


class InformationTests(unittest.TestCase):
    def test_non_utf8_help(self):
        with patch('sys.stdout', new_callable=io.StringIO) as output, \
                patch.object(runmail, 'config_path') as config, self.assertRaises(SystemExit) as stop:
            runmail.main(['--help'])
        self.assertEqual(stop.exception.code, 0)
        config.assert_not_called()
        self.assertIn('notify ./omp.sh', output.getvalue())

    def test_help_and_version_without_setup(self):
        for flag in ('-h', '--help', '-V', '--version'):
            with self.subTest(flag=flag), patch('sys.stdout', new_callable=io.StringIO) as output, \
                    patch.object(runmail, 'config_path') as config, self.assertRaises(SystemExit) as stop:
                runmail.main([flag])
            self.assertEqual(stop.exception.code, 0)
            config.assert_not_called()
            if flag in ('-V', '--version'):
                self.assertEqual(output.getvalue().splitlines(), [
                    f'RunMail Notify {runmail.__version__}',
                    'Affiliation: National University of Defense Technology (NUDT)',
                    'Developer: liangshiwen', 'Email: liangshiwen@nudt.edu.cn'])
            else:
                for item in ('--version', '--setup', '--test', 'notify ./omp.sh'):
                    self.assertIn(item, output.getvalue())


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / 'config.json'
        self.c = dict(sender='sender@example.org', recipient='to@example.org',
                      host='localhost', port=465, tls='ssl', source='env')
        runmail.save(self.path, self.c)
        for p in (patch.object(runmail, 'config_path', return_value=self.path),
                  patch.dict(os.environ, RUNMAIL_SMTP_PASSWORD='local-fixture')):
            p.start()
            self.addCleanup(p.stop)

    def test_setup(self):
        with patch('builtins.input', side_effect=['yes', 'me@qq.com', '', '', '', '', 'env']):
            self.assertEqual(runmail.main(['--setup']), 0)
        self.assertIn('smtp.qq.com', self.path.read_text())
        self.assertNotIn('local-fixture', self.path.read_text())

    def test_child_and_privacy(self):
        code = "import os,sys;sys.exit(7 if 'RUNMAIL_SMTP_PASSWORD' not in os.environ and sys.argv[1]=='a b' else 9)"
        with patch.object(runmail, 'send') as mail:
            self.assertEqual(runmail.main([sys.executable, '-c', code, 'a b']), 7)
            body = mail.call_args.args[-1]
            self.assertIn('Exit code 7', body)
            self.assertNotIn('RUNMAIL', body)

    def test_mail_failure(self):
        with patch.object(runmail, 'send', side_effect=TimeoutError):
            self.assertEqual(runmail.main(['--test']), 1)
            self.assertEqual(runmail.main([sys.executable, '-c', 'pass']), 0)
            self.assertEqual(runmail.main(['missing-runmail-xyz-123']), 127)

    def test_no_config(self):
        self.path.unlink()
        with patch.object(runmail, 'run') as run:
            self.assertEqual(runmail.main(['abc']), 2)
            run.assert_not_called()

    def test_starttls(self):
        runmail.save(self.path, dict(self.c, tls='starttls', port=587))
        with patch('smtplib.SMTP') as smtp:
            self.assertEqual(runmail.main(['--test']), 0)
            calls = smtp.return_value.method_calls
            self.assertEqual([x[0] for x in calls], ['starttls', 'login', 'send_message'])

    @unittest.skipIf(sys.platform == 'darwin', 'self-signed socket fixture is unstable on macOS runners')
    @unittest.skipUnless(shutil.which('openssl'), 'requires OpenSSL CLI')
    def test_local_tls_delivery(self):
        cert, key = self.root / 'cert.pem', self.root / 'key.pem'
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                        '-keyout', str(key), '-out', str(cert), '-days', '1', '-subj',
                        '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost'],
                       check=True, stderr=subprocess.DEVNULL)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        received = []

        def serve():
            with listener.accept()[0] as sock, tls.wrap_socket(sock, server_side=True) as conn:
                conn.settimeout(5)
                with conn.makefile('rb') as lines:
                    conn.sendall(b'220 localhost ready\r\n')
                    for line in lines:
                        verb = line.split()[0].upper()
                        if verb == b'EHLO':
                            conn.sendall(b'250-localhost\r\n250 AUTH PLAIN\r\n')
                        elif verb == b'AUTH':
                            conn.sendall(b'235 ok\r\n')
                        elif verb == b'DATA':
                            conn.sendall(b'354 go\r\n')
                            for data in lines:
                                if data == b'.\r\n':
                                    break
                                received.append(data)
                            conn.sendall(b'250 queued\r\n')
                        elif verb == b'QUIT':
                            conn.sendall(b'221 bye\r\n')
                            return
                        else:
                            conn.sendall(b'250 ok\r\n')

        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            listener.listen(1)
            listener.settimeout(10)
            runmail.save(self.path, dict(self.c, port=listener.getsockname()[1]))
            thread = threading.Thread(target=serve, daemon=True)
            thread.start()
            ctx = ssl.create_default_context(cafile=str(cert))
            with patch('ssl.create_default_context', return_value=ctx):
                self.assertEqual(runmail.main(['--name', 'test run', sys.executable, '-c', 'pass']), 0)
            thread.join(5)
        msg = BytesParser(policy=policy.default).parsebytes(b''.join(received))
        self.assertEqual(msg['To'], self.c['recipient'])
        self.assertIn('Success · test run', msg['Subject'])
        self.assertIn('Exit code 0', msg.get_content())
