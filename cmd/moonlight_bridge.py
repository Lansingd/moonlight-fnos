#!/usr/bin/python3
import grp
import json
import os
from pathlib import Path
import pwd
import shutil
import signal
import socket
import stat
import subprocess
import threading
import time


APP = Path('/var/apps/moonlight-fnos')
GATEWAY_SOCKET = APP / 'target/app.sock'
OWNER = pwd.getpwnam('moonlight-fnos')
WEB_USER = pwd.getpwnam('nobody')
BASE = APP / 'var/client'
HDMI = APP / 'cmd/hdmi'
UNIT = 'moonlight-fnos-client.service'
SYSTEMCTL = '/usr/bin/systemctl'
HOST_PATH = '/usr/sbin:/usr/bin:/sbin:/bin'
COMMANDS = {'start', 'restart', 'stop', 'status', 'check', 'install-official',
            'install-vplus', 'uninstall', 'update'}
operation = {}
checks = {}
checking = set()


def run(args, timeout=22):
    return subprocess.run(args, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=timeout, check=False)


def current_state():
    result = run([SYSTEMCTL, 'show', UNIT, '-p', 'ActiveState', '--value'], timeout=4)
    state = result.stdout.strip()
    if state in {'active', 'activating', 'deactivating', 'inactive', 'failed'}:
        return state
    return 'unknown'


def files(command, *args, timeout=6):
    result = subprocess.run(
        ['/usr/bin/python3', '-I', '-B', str(APP / 'cmd/client_files.py'), str(BASE), command, *args],
        stdout=subprocess.PIPE, text=True, timeout=timeout, check=True,
        user=OWNER.pw_uid, group=OWNER.pw_gid, extra_groups=(),
        env={'HOME': OWNER.pw_dir, 'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'},
    )
    response = json.loads(result.stdout)
    if not response['ok']:
        raise RuntimeError(response['error'])
    return response


def hdmi(action):
    state = current_state()
    if action == 'restart' and state == 'active':
        result = run([SYSTEMCTL, 'restart', UNIT])
    elif action in {'start', 'restart'}:
        result = run([str(HDMI), 'start'])
    else:
        result = run([str(HDMI), 'stop'])
    if result.returncode != 0:
        print(f'{action}: exit {result.returncode}\n{result.stdout[-2400:]}', flush=True)
        raise RuntimeError('HDMI 会话操作失败，请查看飞牛应用日志。')
    if action != 'stop':
        try:
            wait_for_moonlight()
        except RuntimeError:
            run([str(HDMI), 'stop'])
            raise
    expected = 'inactive' if action == 'stop' else 'active'
    if current_state() != expected:
        raise RuntimeError('HDMI 会话未进入预期状态。')


def wait_for_moonlight():
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        group = run([SYSTEMCTL, 'show', UNIT, '-p', 'ControlGroup', '--value'], timeout=3).stdout.strip()
        if not group:
            break
        try:
            pids = (Path('/sys/fs/cgroup') / group.lstrip('/') / 'cgroup.procs').read_text().split()
        except OSError:
            pids = []
        for pid in pids:
            try:
                if Path(os.readlink(f'/proc/{pid}/exe')).name == 'moonlight':
                    return
            except OSError:
                continue
        time.sleep(0.3)
    raise RuntimeError('Moonlight 未能启动，请检查电视 HDMI 连接和应用日志。')


def check_latest(edition):
    try:
        version = files('latest', edition, timeout=38)['version']
        checks[edition] = {'version': version, 'time': time.time()}
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as error:
        checks[edition] = {'error': str(error), 'time': time.time()}
    finally:
        checking.discard(edition)


def version_numbers(version):
    return tuple(map(int, version.split('.')))


def dependencies(edition):
    missing = [name for name in ('weston', 'dbus-run-session', 'fuser', 'chvt')
               if not shutil.which(name, path=HOST_PATH)]
    seat_socket = Path('/run/seatd.sock')
    if seat_socket.is_socket():
        info = seat_socket.stat()
        groups = set(os.getgrouplist(OWNER.pw_name, OWNER.pw_gid))
        for name in ('video', 'render', 'audio', 'input', '_seatd', 'seatd'):
            try:
                groups.add(grp.getgrnam(name).gr_gid)
            except KeyError:
                continue
        if info.st_uid == OWNER.pw_uid:
            access = stat.S_IWUSR
        elif info.st_gid in groups:
            access = stat.S_IWGRP
        else:
            access = stat.S_IWOTH
        if not info.st_mode & access:
            missing.append('seatd socket permission')
    elif not shutil.which('seatd', path=HOST_PATH):
        missing.append('seatd')
    if edition == 'official' and not shutil.which('Xwayland', path=HOST_PATH):
        missing.append('Xwayland')
    if not Path('/sys/class/tty/tty0/active').is_file():
        missing.append('Linux VT')
    if not any(Path('/dev/dri').glob('card[0-9]*')):
        missing.append('DRM/KMS')
    return missing


def snapshot():
    info = files('status')
    installed = info['installed']
    edition = installed['edition'] if installed else None
    cached = checks.get(edition, {})
    available = cached.get('version')
    return {'ok': True, 'state': current_state(),
            'ready': bool(shutil.which('curl', path=HOST_PATH)), 'missing': dependencies(edition),
            'installed': installed,
            'job': operation, 'update': {'checking': edition in checking, **cached,
                'available': bool(available and version_numbers(available) > version_numbers(installed['version']))}}


def perform(action, edition, previous):
    global operation
    try:
        if action == 'uninstall':
            hdmi('stop')
            files('uninstall', timeout=40)
            message = '已卸载，配对和设置已保留。'
        else:
            stage = files('stage', edition, action, timeout=1100)
            checks[edition] = {'version': stage['version'], 'time': time.time()}
            if stage.get('unchanged'):
                message = '当前已使用最新版本。'
            else:
                operation = {**operation, 'message': '正在切换版本…'}
                was_running = current_state() == 'active'
                previous_token = previous['token'] if previous else 'none'
                files('activate', stage['token'])
                try:
                    if was_running:
                        hdmi('restart')
                except (RuntimeError, OSError, subprocess.SubprocessError):
                    files('activate', previous_token)
                    try:
                        hdmi('restart')
                    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
                        raise RuntimeError('新版本启动失败，已恢复旧版本文件，请重新启动 HDMI 会话。') from error
                    raise RuntimeError('新版本启动失败，已恢复并启动上一版本。')
                try:
                    files('prune', stage['token'], timeout=45)
                except (RuntimeError, OSError, subprocess.SubprocessError) as error:
                    print(f'package cleanup: {error}', flush=True)
                message = f'Moonlight {stage["version"]} 已安装。'
        operation = {'state': 'done', 'message': message}
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as error:
        print(f'{action}: {error}', flush=True)
        message = str(error) if isinstance(error, RuntimeError) else '操作未完成，请查看飞牛应用日志。'
        operation = {'state': 'error', 'message': message}


def control(action):
    global operation
    if action == 'status':
        return snapshot()
    info = files('status')
    previous = info['installed']
    if action == 'check':
        if not previous:
            raise RuntimeError('请先安装 Moonlight。')
        edition = previous['edition']
        if edition not in checking:
            checking.add(edition)
            threading.Thread(target=check_latest, args=(edition,), daemon=True).start()
        return snapshot()
    if operation.get('state') == 'running':
        raise RuntimeError('已有安装或卸载操作正在执行。')
    if action in {'start', 'restart', 'stop'}:
        if action != 'stop' and not previous:
            raise RuntimeError('请先安装 Moonlight。')
        if action != 'stop':
            missing = dependencies(previous['edition'])
            if missing:
                raise RuntimeError('缺少 HDMI 运行环境组件：' + '、'.join(missing))
        hdmi(action)
        return snapshot()
    if action != 'uninstall' and not shutil.which('curl', path=HOST_PATH):
        raise RuntimeError('需要先安装 curl 才能下载 Moonlight。')
    if action in {'uninstall', 'update'} and not previous:
        raise RuntimeError('请先安装 Moonlight。')
    edition = action.removeprefix('install-') if action.startswith('install-') else previous['edition']
    message = '正在关闭并卸载 Moonlight…' if action == 'uninstall' else '正在从 GitHub 下载并校验安装包…'
    operation = {'state': 'running', 'message': message}
    threading.Thread(target=perform, args=(action, edition, previous), daemon=True).start()
    return snapshot()


def bind_socket(path, mode, group):
    try:
        if not stat.S_ISSOCK(path.lstat().st_mode):
            raise RuntimeError(f'Expected a socket at {path}')
        path.unlink()
    except FileNotFoundError:
        pass
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    os.chown(path, 0, group)
    path.chmod(mode)
    server.listen(16)
    return server


def handle(bridge, message):
    action = message.decode('ascii')
    if action not in COMMANDS:
        response = {'ok': False, 'state': 'unknown', 'error': '无效的操作。'}
    else:
        try:
            response = control(action)
        except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as error:
            print(f'{action}: {error}', flush=True)
            message = str(error) if isinstance(error, RuntimeError) else '操作未完成，请查看飞牛应用日志。'
            response = {'ok': False, 'state': 'unknown', 'error': message}
    bridge.send(json.dumps(response, ensure_ascii=False).encode('utf-8'))


def shutdown(_signal, _frame):
    raise SystemExit(0)


def main():
    gateway_gid = grp.getgrnam('www-data').gr_gid
    os.umask(0o077)
    os.chown(BASE.parent, 0, OWNER.pw_gid)
    BASE.parent.chmod(0o750)
    BASE.mkdir(exist_ok=True)
    os.chown(BASE, OWNER.pw_uid, OWNER.pw_gid)
    BASE.chmod(0o700)
    signal.signal(signal.SIGTERM, shutdown)
    broker, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with broker:
        with bind_socket(GATEWAY_SOCKET, 0o660, gateway_gid) as gateway:
            frontend = subprocess.Popen(
                ['/usr/bin/python3', '-I', '-B', str(APP / 'target/web.py'),
                 str(gateway.fileno()), str(child.fileno())],
                pass_fds=(gateway.fileno(), child.fileno()), user=WEB_USER.pw_uid,
                group=WEB_USER.pw_gid, extra_groups=(),
            )
        child.close()
        broker.settimeout(1)
        try:
            while frontend.poll() is None:
                try:
                    message = broker.recv(32)
                    if not message:
                        break
                    handle(broker, message)
                except (TimeoutError, OSError, UnicodeError):
                    continue
            raise SystemExit(frontend.returncode or 1)
        finally:
            if frontend.poll() is None:
                frontend.terminate()
                try:
                    frontend.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    frontend.kill()
            GATEWAY_SOCKET.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
