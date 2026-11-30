from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote


REPOSITORIES = {
    'official': ('moonlight-stream/moonlight-qt', 'Moonlight'),
    'vplus': ('qiin2333/moonlight-qt', 'Moonlight-VPlus'),
}
VERSION = r'[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}'
CLIENT = re.compile(rf'(official|vplus)-({VERSION})')
BASE = Path(sys.argv[1])
STATE = BASE / 'state'
CLIENTS = BASE / 'clients'
MARKER = STATE / 'managed-client'
GITHUB = 'https://api.github.com/repos/'
CURL = ['/usr/bin/curl', '--disable', '--fail', '--silent', '--show-error',
        '--http1.1', '--proto', '=https', '--proto-redir', '=https',
        '--connect-timeout', '8', '--location', '--max-redirs', '3',
        '--user-agent', 'fnOS-Moonlight-Control/1.1']


def installed():
    if MARKER.exists():
        token = MARKER.read_text().strip()
        if token == 'none':
            return None
        match = CLIENT.fullmatch(token)
        if not match or not (CLIENTS / token / 'AppRun').is_file():
            raise RuntimeError('已安装版本记录或文件损坏。')
        return {'edition': match[1], 'version': match[2], 'token': token}
    return None


def latest(edition):
    repo, package = REPOSITORIES[edition]
    try:
        result = subprocess.run(
            [*CURL, '--max-time', '15', '--retry', '1', '--retry-max-time', '20',
             '--max-filesize', '2097152', '--header', 'Accept: application/vnd.github+json',
             f'{GITHUB}{repo}/releases/latest'], capture_output=True, check=True, timeout=36,
        )
        release = json.loads(result.stdout)
    except (ValueError, subprocess.SubprocessError) as error:
        raise RuntimeError('NAS 暂时无法读取 GitHub 发布信息，请稍后再试。') from error
    tag = release.get('tag_name', '')
    if release.get('draft') or release.get('prerelease') or not re.fullmatch(rf'v?{VERSION}', tag):
        raise RuntimeError('GitHub 未返回可安装的正式版本。')
    version = tag.removeprefix('v')
    name = f'{package}-{version}-x86_64.AppImage'
    matches = [entry for entry in release.get('assets', []) if entry.get('name') == name]
    if len(matches) != 1:
        raise RuntimeError('这个正式版没有适用于 NAS 的 Linux x86_64 安装包。')
    asset = matches[0]
    digest = asset.get('digest') or ''
    asset_id = asset.get('id')
    size = asset.get('size')
    if (not re.fullmatch(r'sha256:[a-f0-9]{64}', digest)
            or type(size) is not int or not 1_000_000 <= size <= 300_000_000
            or type(asset_id) is not int or asset_id <= 0):
        raise RuntimeError('发布项目未提供可验证的 AppImage 信息。')
    return {'version': version, 'digest': digest[7:], 'size': size, 'id': asset_id,
            'tag': tag, 'name': name}


def download(edition, release, target):
    repo, _ = REPOSITORIES[edition]
    asset_api = f'{GITHUB}{repo}/releases/assets/{release["id"]}?download=1'
    release_url = f'https://github.com/{repo}/releases/download/{quote(release["tag"])}/{release["name"]}'
    digest_mismatch = False
    if release['size'] >= 64_000_000 and download_in_parts(asset_api, release['size'], target):
        if matches_digest(target, release):
            return
        digest_mismatch = True
    for url, limit in ((asset_api, 600), (release_url, 180)):
        result = subprocess.run(
            [*CURL, '--max-time', str(limit), '--speed-time', '20', '--speed-limit', '1024',
             '--header', 'Accept: application/octet-stream', '--max-filesize', str(release['size']),
             '--output', str(target), url], capture_output=True, timeout=limit + 5,
        )
        if result.returncode:
            print(result.stderr.decode(errors='replace').strip(), file=sys.stderr)
            continue
        if matches_digest(target, release):
            return
        digest_mismatch = True
    if digest_mismatch:
        raise RuntimeError('下载文件未通过 GitHub SHA-256 校验。')
    raise RuntimeError('NAS 暂时无法从 GitHub 下载 AppImage，请稍后再试。')


def matches_digest(target, release):
    if target.stat().st_size != release['size']:
        return False
    with target.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest() == release['digest']


def download_in_parts(url, size, target):
    count = 8
    parts = [target.with_suffix(f'.part-{index}') for index in range(count)]

    def fetch(index):
        start = index * size // count
        end = (index + 1) * size // count - 1
        expected = end - start + 1
        part = parts[index]
        result = subprocess.run(
            [*CURL, '--max-time', '100', '--speed-time', '20', '--speed-limit', '1024',
             '--header', 'Accept: application/octet-stream', '--range', f'{start}-{end}',
             '--max-filesize', str(expected), '--output', str(part), '--write-out', '%{http_code}',
             url], capture_output=True, timeout=105,
        )
        return result.returncode == 0 and result.stdout == b'206' and part.stat().st_size == expected

    try:
        with ThreadPoolExecutor(max_workers=count) as executor:
            complete = all(list(executor.map(fetch, range(count))))
        if complete:
            with target.open('wb') as combined:
                for part in parts:
                    with part.open('rb') as stream:
                        shutil.copyfileobj(stream, combined)
        return complete
    except (OSError, subprocess.SubprocessError) as error:
        print(f'piece download: {error}', file=sys.stderr)
        return False
    finally:
        for part in parts:
            part.unlink(missing_ok=True)


def stage(edition, only_newer):
    release = latest(edition)
    version = release['version']
    current = installed()
    if current and current['edition'] == edition:
        if current['version'] == version and not only_newer:
            return {'unchanged': True, 'version': version}
        if only_newer and version_numbers(version) <= version_numbers(current['version']):
            return {'unchanged': True, 'version': version}
    token = f'{edition}-{version}'
    CLIENTS.mkdir(exist_ok=True)
    # Scratch directories left by an interrupted install are safe to discard here.
    for interrupted in CLIENTS.glob('.download-*'):
        remove(interrupted)
    with tempfile.TemporaryDirectory(prefix='.download-', dir=CLIENTS) as temp:
        work = Path(temp)
        image = work / 'moonlight.AppImage'
        download(edition, release, image)
        image.chmod(0o700)
        with (work / 'extract.log').open('wb') as log:
            result = subprocess.run([str(image), '--appimage-extract'], cwd=work,
                                    stdout=log, stderr=subprocess.STDOUT, timeout=90)
        tree = work / 'squashfs-root'
        runner = tree / 'AppRun'
        binary = tree / 'usr/bin/moonlight'
        if result.returncode or not os.access(runner, os.X_OK) or not os.access(binary, os.X_OK):
            raise RuntimeError('AppImage 解包失败或缺少 Moonlight 可执行文件。')
        with binary.open('rb') as executable:
            header = executable.read(20)
        if not header.startswith(b'\x7fELF\x02\x01') or header[18:20] != b'\x3e\x00':
            raise RuntimeError('Moonlight 可执行文件与 NAS 架构不匹配。')
        destination = CLIENTS / token
        remove(destination)
        tree.rename(destination)
    return {'token': token, 'version': version}


def version_numbers(version):
    return tuple(map(int, version.split('.')))


def atomic_write(path, content, mode):
    fd, name = tempfile.mkstemp(prefix=f'.{path.name}-', dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        temp.chmod(mode)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def activate(token):
    if token != 'none':
        if not CLIENT.fullmatch(token) or not (CLIENTS / token / 'AppRun').is_file():
            raise RuntimeError('要启用的版本尚未准备好。')
    STATE.mkdir(exist_ok=True)
    atomic_write(MARKER, (token + '\n').encode('ascii'), 0o600)


def remove(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def prune(keep):
    if CLIENTS.is_dir():
        for client in CLIENTS.iterdir():
            if client.name != keep and (CLIENT.fullmatch(client.name) or client.name.startswith('.download-')):
                remove(client)


def uninstall():
    activate('none')
    prune('none')


def main(command, args):
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.umask(0o077)
    if command == 'status':
        return {'installed': installed()}
    if command == 'latest':
        return {'version': latest(args[0])['version']}
    if command == 'stage':
        return stage(args[0], args[1] == 'update')
    if command == 'activate':
        activate(args[0])
    elif command == 'prune':
        prune(args[0])
    elif command == 'uninstall':
        uninstall()
    else:
        raise RuntimeError('无效的安装操作。')
    return {}


if __name__ == '__main__':
    try:
        result = {'ok': True, **main(sys.argv[2], sys.argv[3:])}
    except RuntimeError as error:
        print(error.__cause__ or error, file=sys.stderr)
        result = {'ok': False, 'error': str(error)}
    except (OSError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        result = {'ok': False, 'error': '操作未完成，请查看飞牛应用日志。'}
    print(json.dumps(result, ensure_ascii=False))
