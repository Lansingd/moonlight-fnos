'use strict';

const prefix = '/app/moonlight-fnos';
const statusText = document.querySelector('#state');
const installedText = document.querySelector('#installed');
const editionSelect = document.querySelector('#edition');
const updateRow = document.querySelector('#update-row');
const releaseStatus = document.querySelector('#release-status');
const feedback = document.querySelector('#feedback');
const packageFeedback = document.querySelector('#package-feedback');
const confirmDialog = document.querySelector('#confirm');
const confirmText = document.querySelector('#confirm-text');
const buttons = [...document.querySelectorAll('[data-action]')];
const states = {
  active: '运行中', inactive: '已关闭', failed: '启动失败',
  activating: '启动中', deactivating: '关闭中', unknown: '状态未知',
};
const sessionActions = { start: '启动', restart: '重启', stop: '关闭' };
const editions = { official: '原版', vplus: 'V+' };
let data = null;
let pending = false;
let polling = false;
let checkedEdition = null;
let packageError = '';

function render() {
  const state = data?.state ?? 'unknown';
  const installed = data?.installed;
  const update = data?.update;
  const job = data?.job;
  const busy = pending || job?.state === 'running';
  const changing = state === 'activating' || state === 'deactivating';
  statusText.textContent = states[state] ?? states.unknown;
  statusText.dataset.state = state;
  installedText.textContent = installed ? `${editions[installed.edition]} ${installed.version}` :
    data ? '未安装' : '读取中';
  updateRow.hidden = !installed;
  releaseStatus.textContent = update?.checking ? '正在检查…' :
    update?.error ? '检查失败' :
    update?.available ? `发现新版 ${update.version}` :
    update?.version ? '已是最新版本' : '等待检查';
  releaseStatus.title = update?.error || '';
  packageFeedback.textContent = packageError || job?.message ||
    (data && !data.ready ? '下载需要 curl。' : '');
  packageFeedback.dataset.error = !!packageError || job?.state === 'error';
  editionSelect.disabled = busy || !data?.ready;
  document.querySelector('#hdmi-dependencies').textContent = data?.missing?.length
    ? `HDMI 需要 ${data.missing.join('、')}` : '';
  for (const button of buttons) {
    const action = button.dataset.action;
    if (action in sessionActions) {
      button.disabled = busy || changing || !data ||
        (action !== 'stop' && (!installed || data.missing?.length)) ||
        (action === 'start' && state === 'active') || (action === 'stop' && state === 'inactive');
    } else if (action === 'check') {
      button.disabled = busy || !installed || update?.checking;
    } else if (action === 'update') {
      button.hidden = !update?.available;
      button.disabled = busy || !update?.available;
    } else if (action === 'uninstall') {
      button.hidden = !installed;
      button.disabled = busy || !installed;
    } else {
      button.textContent = installed ? '切换到最新版' : '安装最新版';
      button.disabled = busy || !data?.ready || installed?.edition === editionSelect.value;
    }
  }
}

async function request(path, options) {
  const response = await fetch(`${prefix}${path}`, { credentials: 'same-origin', ...options });
  if (response.status === 401 || response.status === 403) {
    throw new Error('请使用飞牛管理员账户登录后打开。');
  }
  const result = await response.json().catch(() => ({}));
  if (!response.ok || !result.ok) {
    throw new Error(result.error || '暂时无法连接控制服务。');
  }
  return result;
}

function send(action) {
  return request('/api/control', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Moonlight-Action': '1' },
    body: JSON.stringify({ action }),
  });
}

function confirmAction(message) {
  confirmText.textContent = message;
  confirmDialog.returnValue = '';
  confirmDialog.showModal();
  return new Promise(resolve => {
    confirmDialog.addEventListener('close', () => resolve(confirmDialog.returnValue === 'continue'), { once: true });
  });
}

async function refresh() {
  if (pending || polling) return;
  polling = true;
  try {
    const result = await request('/api/status');
    if (pending) return;
    const edition = result.installed?.edition ?? null;
    if (edition && edition !== data?.installed?.edition) editionSelect.value = edition;
    data = result;
    if (!edition) {
      checkedEdition = null;
    } else if (edition !== checkedEdition && !result.update.checking && result.job?.state !== 'running') {
      checkedEdition = edition;
      if (!result.update.time || Date.now() / 1000 - result.update.time > 3600) data = await send('check');
    }
  } catch (error) {
    if (!pending && !data) feedback.textContent = error.message;
  } finally {
    polling = false;
    render();
  }
}

for (const button of buttons) {
  button.addEventListener('click', async () => {
    if (pending || confirmDialog.open) return;
    const action = button.dataset.action;
    if (action === 'uninstall' && !await confirmAction('卸载会关闭 Moonlight，并保留配对和设置。继续吗？')) return;
    if ((action === 'update' || action === 'install') && data?.state === 'active' &&
        !await confirmAction('安装完成后会重启 Moonlight，当前串流将断开。继续吗？')) return;
    const isSession = action in sessionActions;
    pending = true;
    packageError = '';
    if (isSession) feedback.textContent = `正在${sessionActions[action]}…`;
    render();
    try {
      data = await send(action === 'install' ? `install-${editionSelect.value}` : action);
      if (isSession) feedback.textContent = `${sessionActions[action]}完成。`;
    } catch (error) {
      if (isSession) feedback.textContent = error.message;
      else packageError = error.message;
    } finally {
      pending = false;
      render();
      refresh();
    }
  });
}

editionSelect.addEventListener('change', render);
refresh();
setInterval(refresh, 3500);
