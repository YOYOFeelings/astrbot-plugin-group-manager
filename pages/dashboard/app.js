async function apiGet(path, params = {}) {
  const url = new URL(`/api/${path}`, window.location.origin);
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null) url.searchParams.set(k, v);
  });
  const res = await fetch(url.toString());
  const data = await res.json();
  if (data.status === 'error' && data.message === 'unauthorized') {
    window.location.href = '/login';
    throw new Error('未登录');
  }
  if (data.status !== 'ok') {
    throw new Error(data.message || '请求失败');
  }
  return data.data;
}

async function apiPost(path, data = {}) {
  const res = await fetch(`/api/${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  const resData = await res.json();
  if (resData.status === 'error' && resData.message === 'unauthorized') {
    window.location.href = '/login';
    throw new Error('未登录');
  }
  if (resData.status !== 'ok') {
    throw new Error(resData.message || '请求失败');
  }
  return resData.data;
}

const PAGE_INFO = {
  overview: { title: '数据概览', desc: '查看群聊整体运营数据' },
  checkin: { title: '打卡排行', desc: '查看群内打卡排行榜' },
  trend: { title: '数据趋势', desc: '查看近7天消息与入群趋势' },
  profile: { title: '个人信息', desc: '查看群成员个人信息' },
  welcome: { title: '入群管理', desc: '配置入群欢迎与验证' },
  reports: { title: '举报记录', desc: '查看和处理群内举报记录' },
  sensitive: { title: '敏感词检测', desc: '管理敏感词库和检测配置' },
  sleep: { title: '睡眠作息', desc: '记录群成员早晚安，统计作息数据' },
  'data-manage': { title: '数据管理', desc: '查看、删除和重置插件数据' },
  settings: { title: '设置', desc: '配置插件各项参数' },
  about: { title: '关于', desc: '关于本插件' },
  logs: { title: '系统日志', desc: '查看系统运行日志' },
};

let currentGroup = '';
let activeUsersCache = [];
let currentReportRecord = null;

async function init() {
  try {
    initTheme();
  } catch (e) {
    console.error('主题初始化失败:', e);
  }
  try {
    bindNav();
  } catch (e) {
    console.error('绑定导航失败:', e);
  }
  try {
    bindRefresh();
  } catch (e) {
    console.error('绑定刷新失败:', e);
  }
  try {
    bindGroupSelect();
  } catch (e) {
    console.error('绑定群选择失败:', e);
  }
  try {
    bindLogs();
  } catch (e) {
    console.error('绑定日志功能失败:', e);
  }
  try {
    loadUserIdentity();
  } catch (e) {
    console.error('加载用户身份失败:', e);
  }
  try {
    bindProfileSelect();
  } catch (e) {
    console.error('绑定个人信息选择失败:', e);
  }
  try {
    bindPersonalSettings();
  } catch (e) {
    console.error('绑定个人设置失败:', e);
  }
  try {
    bindReports();
  } catch (e) {
    console.error('绑定举报功能失败:', e);
  }
  try {
    bindWelcome();
  } catch (e) {
    console.error('绑定入群管理功能失败:', e);
  }
  try {
    bindSettings();
  } catch (e) {
    console.error('绑定设置功能失败:', e);
  }
  try {
    bindDataManage();
  } catch (e) {
    console.error('绑定数据管理功能失败:', e);
  }
  try {
    bindSleep();
  } catch (e) {
    console.error('绑定睡眠作息功能失败:', e);
  }
  try {
    bindSensitive();
  } catch (e) {
    console.error('绑定敏感词检测功能失败:', e);
  }
  try {
    await loadGroups();
  } catch (e) {
    console.error('加载群列表失败:', e);
  }
}

function bindNav() {
  document.querySelectorAll('.nav-item').forEach(item => {
    item.addEventListener('click', () => {
      const page = item.dataset.page;
      if (page) switchPage(page);
    });
  });
  const savedState = {};
  try {
    const s = localStorage.getItem('nav_group_state');
    if (s) Object.assign(savedState, JSON.parse(s));
  } catch (e) {}

  document.querySelectorAll('.nav-group-header').forEach(header => {
    const group = header.parentElement;
    const groupName = header.dataset.group;
    if (groupName && savedState[groupName] === 'closed') {
      group.classList.remove('open');
    }
    header.addEventListener('click', (e) => {
      e.stopPropagation();
      group.classList.toggle('open');
      if (groupName) {
        savedState[groupName] = group.classList.contains('open') ? 'open' : 'closed';
        try {
          localStorage.setItem('nav_group_state', JSON.stringify(savedState));
        } catch (e) {}
      }
    });
  });
}

function switchPage(page) {
  document.querySelectorAll('.nav-item').forEach(i => i.classList.remove('active'));
  document.querySelector(`.nav-item[data-page="${page}"]`)?.classList.add('active');
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.getElementById(`page-${page}`)?.classList.add('active');
  const info = PAGE_INFO[page];
  if (info) {
    document.getElementById('pageTitle').textContent = info.title;
    document.getElementById('pageDesc').textContent = info.desc;
  }
  if (page === 'checkin' && currentGroup) {
    loadCheckinData(currentGroup);
  }
  if (page === 'profile' && currentGroup) {
    loadProfileSelect(currentGroup);
  }
  if (page === 'reports' && currentGroup) {
    loadReports(currentGroup);
  }
  if (page === 'welcome') {
    loadWelcomeConfig();
    if (currentGroup) {
      loadWelcomeStats(currentGroup);
    }
  }
  if (page === 'settings') {
    loadSettings();
  }
  if (page === 'data-manage') {
    loadDataOverview();
    loadCurrentDmTab();
  }
  if (page === 'sleep' && currentGroup) {
    loadSleepData(currentGroup);
  }
  if (page === 'sensitive' && currentGroup) {
    loadSensitiveData(currentGroup);
  }
  if (page === 'trend') {
    bindChartsUI();
    loadCharts();
  }
  if (page === 'logs') {
    loadLogs();
  }
}

// ===== 主题系统 =====

let _themeMediaQuery = null;

function initTheme() {
  const savedTheme = localStorage.getItem('theme_mode') || 'system';
  const savedColor = localStorage.getItem('theme_color') || 'blue';

  applyTheme(savedTheme);
  setPrimaryColor(savedColor);

  document.querySelectorAll('.theme-switch-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const theme = btn.dataset.themeValue;
      if (theme) switchTheme(theme);
    });
  });

  document.querySelectorAll('.swatch').forEach(swatch => {
    swatch.addEventListener('click', () => {
      const color = swatch.dataset.color;
      if (color) setPrimaryColor(color);
    });
  });

  if (window.matchMedia) {
    _themeMediaQuery = window.matchMedia('(prefers-color-scheme: dark)');
    _themeMediaQuery.addEventListener('change', () => {
      const mode = localStorage.getItem('theme_mode') || 'system';
      if (mode === 'system') {
        applyTheme('system');
      }
    });
  }
}

function applyTheme(mode) {
  const isDark = mode === 'dark' ||
    (mode === 'system' && _themeMediaQuery && _themeMediaQuery.matches);

  document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');

  document.querySelectorAll('.theme-switch-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.themeValue === mode);
  });

  localStorage.setItem('theme_mode', mode);
}

function switchTheme(theme) {
  applyTheme(theme);
}

function setPrimaryColor(color) {
  const validColors = ['blue', 'emerald', 'violet', 'rose', 'orange'];
  if (!validColors.includes(color)) color = 'blue';

  const theme = document.documentElement.getAttribute('data-theme') || 'light';
  document.documentElement.setAttribute('data-primary', color);

  document.querySelectorAll('.swatch').forEach(sw => {
    sw.classList.toggle('active', sw.dataset.color === color);
  });

  localStorage.setItem('theme_color', color);
}

// ===== 日志功能 =====

let _logsCache = [];

function bindLogs() {
  const refreshBtn = document.getElementById('refreshLogsBtn');
  if (refreshBtn) {
    refreshBtn.addEventListener('click', () => loadLogs());
  }
  const exportBtn = document.getElementById('exportLogsBtn');
  if (exportBtn) {
    exportBtn.addEventListener('click', () => exportLogs());
  }
  const clearBtn = document.getElementById('clearLogsBtn');
  if (clearBtn) {
    clearBtn.addEventListener('click', () => clearLogs());
  }
  const levelSel = document.getElementById('logLevelFilter');
  if (levelSel) {
    levelSel.addEventListener('change', () => filterLogs());
  }
  const timeSel = document.getElementById('logTimeFilter');
  if (timeSel) {
    timeSel.addEventListener('change', () => filterLogs());
  }
  const searchInput = document.getElementById('logSearchInput');
  if (searchInput) {
    searchInput.addEventListener('input', () => filterLogs());
  }
}

async function loadLogs() {
  const listEl = document.getElementById('logsList');
  if (!listEl) return;
  listEl.innerHTML = '<div class="empty-state">加载中...</div>';

  try {
    const logs = await apiGet('logs', { limit: 500 });
    _logsCache = Array.isArray(logs) ? logs : [];
    updateLogStats(_logsCache);
    filterLogs();
  } catch (e) {
    console.error('加载日志失败:', e);
    listEl.innerHTML = '<div class="empty-state">加载日志失败：' + escapeHtml(e.message || e) + '</div>';
  }
}

function updateLogStats(logs) {
  const total = logs.length;
  const errorCount = logs.filter(l => l.level === 'ERROR').length;
  const warnCount = logs.filter(l => l.level === 'WARNING').length;
  const infoCount = logs.filter(l => l.level === 'INFO').length;

  const totalEl = document.getElementById('logTotalCount');
  const errorEl = document.getElementById('logErrorCount');
  const warnEl = document.getElementById('logWarnCount');
  const infoEl = document.getElementById('logInfoCount');

  if (totalEl) totalEl.textContent = total;
  if (errorEl) errorEl.textContent = errorCount;
  if (warnEl) warnEl.textContent = warnCount;
  if (infoEl) infoEl.textContent = infoCount;
}

function filterLogs() {
  const listEl = document.getElementById('logsList');
  if (!listEl) return;

  const levelFilter = document.getElementById('logLevelFilter')?.value || '';
  const timeFilter = document.getElementById('logTimeFilter')?.value || '';
  const keyword = (document.getElementById('logSearchInput')?.value || '').trim().toLowerCase();

  let filtered = _logsCache.slice();

  if (levelFilter) {
    filtered = filtered.filter(l => l.level === levelFilter);
  }

  if (timeFilter) {
    const now = Math.floor(Date.now() / 1000);
    const ranges = { '1h': 3600, '24h': 86400, '7d': 604800 };
    const secs = ranges[timeFilter];
    if (secs) {
      filtered = filtered.filter(l => {
        const ts = l.timestamp || 0;
        return (now - ts) <= secs;
      });
    }
  }

  if (keyword) {
    filtered = filtered.filter(l => {
      const msg = (l.message || '').toLowerCase();
      const src = (l.source || '').toLowerCase();
      return msg.includes(keyword) || src.includes(keyword);
    });
  }

  renderLogs(filtered);
}

function renderLogs(logs) {
  const listEl = document.getElementById('logsList');
  if (!listEl) return;

  if (!logs || !logs.length) {
    listEl.innerHTML = '<div class="empty-state">暂无日志记录</div>';
    return;
  }

  let html = '<table class="log-table"><thead><tr>';
  html += '<th style="width: 160px;">时间</th>';
  html += '<th style="width: 100px;">级别</th>';
  html += '<th>消息</th>';
  html += '<th style="width: 160px;">来源</th>';
  html += '</tr></thead><tbody>';

  logs.forEach(log => {
    html += '<tr>';
    html += `<td class="log-time">${formatTime(log.timestamp)}</td>`;
    html += `<td><span class="log-level ${log.level || 'INFO'}">${log.level || 'INFO'}</span></td>`;
    html += `<td class="log-message">${escapeHtml(log.message || '-')}</td>`;
    html += `<td class="log-source">${escapeHtml(log.source || '-')}</td>`;
    html += '</tr>';
  });

  html += '</tbody></table>';
  listEl.innerHTML = html;
}

async function exportLogs() {
  if (!_logsCache.length) {
    alert('暂无日志可导出');
    return;
  }
  try {
    const data = {
      exported_at: new Date().toISOString(),
      total: _logsCache.length,
      logs: _logsCache,
    };
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `system_logs_${Date.now()}.json`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  } catch (e) {
    alert('导出失败：' + (e.message || e));
  }
}

async function clearLogs() {
  if (!_logsCache.length) {
    alert('暂无日志可清空');
    return;
  }
  if (!confirm('确认清空所有系统日志？此操作不可恢复。')) return;

  try {
    await apiPost('logs', { action: 'clear' });
    _logsCache = [];
    updateLogStats([]);
    renderLogs([]);
    alert('日志已清空');
  } catch (e) {
    console.error('清空日志失败:', e);
    _logsCache = [];
    updateLogStats([]);
    renderLogs([]);
    alert('本地日志已清空' + (e.message ? '，服务端清空失败：' + e.message : ''));
  }
}

// ===== 用户身份 =====

async function loadUserIdentity() {
  try {
    const data = await apiGet('auth/status');
    if (data && data.authenticated) {
      const el = document.getElementById('userIdentity');
      if (el) el.style.display = 'flex';
      const nameEl = document.getElementById('userNameMini');
      if (nameEl && data.user_name) {
        nameEl.textContent = data.user_name;
      }
      const roleEl = document.getElementById('userRoleBadge');
      if (roleEl && data.role) {
        roleEl.textContent = data.role;
      }
    }
  } catch (e) {
    console.error('加载用户身份失败:', e);
  }
}

function bindRefresh() {
  document.getElementById('refreshBtn').addEventListener('click', () => {
    if (currentGroup) {
      loadGroupData(currentGroup, true);
      loadCheckinData(currentGroup, true);
      const activePage = document.querySelector('.page.active')?.id;
      if (activePage === 'page-profile') {
        loadProfileSelect(currentGroup, true);
      }
      if (activePage === 'page-reports') {
        loadReports(currentGroup, true);
      }
    }
  });
}

function bindProfileSelect() {
  document.getElementById('profileSelect').addEventListener('change', e => {
    const userId = e.target.value;
    if (userId && currentGroup) {
      loadProfile(currentGroup, userId);
    }
  });
}

function bindGroupSelect() {
  document.getElementById('groupSelect').addEventListener('change', e => {
    const groupId = e.target.value;
    if (groupId) {
      currentGroup = groupId;
      loadGroupData(groupId);
      loadCheckinData(groupId);
      const activePage = document.querySelector('.page.active')?.id;
      if (activePage === 'page-welcome') {
        loadWelcomeStats(groupId);
      }
      if (activePage === 'page-sleep') {
        loadSleepData(groupId);
      }
      if (activePage === 'page-trend') {
        bindChartsUI();
        loadCharts();
      }
    }
  });
}

async function loadGroups() {
  try {
    const groups = await apiGet('groups') || [];
    const select = document.getElementById('groupSelect');
    select.innerHTML = '';

    if (groups.length === 0) {
      select.innerHTML = '<option value="">暂无群数据</option>';
      return;
    }

    groups.forEach(group => {
      const opt = document.createElement('option');
      opt.value = group.group_id;
      opt.textContent = group.group_name || group.group_id;
      select.appendChild(opt);
    });

    currentGroup = groups[0].group_id;
    await loadGroupData(currentGroup);
    await loadCheckinData(currentGroup);
  } catch (e) {
    console.error('加载群列表失败', e);
    const select = document.getElementById('groupSelect');
    select.innerHTML = '<option value="">加载失败</option>';
  }
}

async function loadGroupData(groupId, force = false) {
  try {
    const params = { group_id: groupId };
    if (force) params._ = Date.now();
    const data = await apiGet('stats', params);
    if (!data) return;
    renderOverview(data);
    renderTrend(data);
    renderMembers(data);
    activeUsersCache = data.active_users || [];
    const activePage = document.querySelector('.page.active')?.id;
    if (activePage === 'page-profile') {
      updateProfileSelect();
    }
  } catch (e) {
    console.error('加载群数据失败', e);
  }
}

async function loadCheckinData(groupId, force = false) {
  try {
    const params = { group_id: groupId };
    if (force) params._ = Date.now();
    const data = await apiGet('checkin', params);
    if (!data) return;
    renderCheckinOverview(data);
    renderCheckinRank(data);
  } catch (e) {
    console.error('加载打卡数据失败', e);
  }
}

function renderOverview(data) {
  document.getElementById('totalActiveUsers').textContent = data.total_active_users ?? 0;
  document.getElementById('dailyActive').textContent = data.daily_active ?? 0;
  document.getElementById('dailyActiveHours').textContent = `近${data.daily_active_hours || 24}小时`;
  document.getElementById('todayJoin').textContent = data.today_join ?? 0;
  document.getElementById('yesterdayJoin').textContent = `昨日：${data.yesterday_join ?? 0}`;
  document.getElementById('todayMessages').textContent = data.today_messages ?? 0;
  document.getElementById('todayCheckin').textContent = data.today_checkin ?? 0;
  document.getElementById('totalCheckinUsers').textContent = `累计 ${data.total_checkin_users ?? 0} 人`;
  document.getElementById('nightOwls').textContent = data.night_owl_count ?? 0;
  document.getElementById('pendingReports').textContent = data.pending_reports ?? 0;
  document.getElementById('avgMessages').textContent = data.avg_messages_per_user ?? 0;
}

function renderCheckinOverview(data) {
  document.getElementById('checkinToday').textContent = data.today_checkin ?? 0;
  document.getElementById('checkinTotal').textContent = data.total_checkin_users ?? 0;
}

function renderCheckinRank(data) {
  const tbody = document.getElementById('checkinRankBody');
  const rank = data.rank || [];
  if (rank.length === 0) {
    tbody.innerHTML = '<tr><td colspan="5" class="loading">暂无打卡数据</td></tr>';
    return;
  }
  tbody.innerHTML = rank.map((u, idx) => `
    <tr>
      <td><span class="rank rank-${Math.min(idx + 1, 4)}">${idx + 1}</span></td>
      <td>${escapeHtml(u.user_name || u.user_id || '-')}</td>
      <td><span class="badge badge-amber">${u.streak || 0} 天</span></td>
      <td>${u.count || 0} 次</td>
      <td class="muted">${formatDate(u.last_date)}</td>
    </tr>`).join('');
}

function renderTrend(data) {
  const chart = document.getElementById('trendChart');
  const daily = data.days_data || data.daily_stats || [];

  if (daily.length === 0) {
    chart.innerHTML = '<div class="chart-empty">暂无趋势数据</div>';
    return;
  }

  const maxVal = Math.max(...daily.map(d => Math.max(d.messages || 0, d.joins || 0)), 1);

  let barsHtml = '';
  daily.forEach(day => {
    const msgHeight = Math.round(((day.messages || 0) / maxVal) * 100);
    const joinHeight = Math.round(((day.joins || 0) / maxVal) * 100);
    const dateLabel = day.date ? day.date.slice(5) : '';
    barsHtml += `
      <div class="chart-bar-col">
        <div class="chart-bars">
          <div class="chart-bar bar-emerald" style="height:${msgHeight}%" title="消息数: ${day.messages || 0}">
            <span class="bar-value">${day.messages || 0}</span>
          </div>
          <div class="chart-bar bar-amber" style="height:${joinHeight}%" title="入群数: ${day.joins || 0}">
            <span class="bar-value">${day.joins || 0}</span>
          </div>
        </div>
        <div class="chart-label">${dateLabel}</div>
      </div>`;
  });

  chart.innerHTML = `<div class="chart-bars-wrap">${barsHtml}</div>`;
}

function renderMembers(data) {
  const tbody = document.getElementById('activeUsersBody');
  const users = data.active_users || [];
  if (users.length === 0) {
    tbody.innerHTML = '<tr><td colspan="6" class="loading">暂无活跃数据</td></tr>';
    return;
  }
  tbody.innerHTML = users.map((u, idx) => `
    <tr>
      <td><span class="rank rank-${Math.min(idx + 1, 4)}">${idx + 1}</span></td>
      <td class="mono">${u.user_id || u.user_name || '-'}</td>
      <td>${escapeHtml(u.user_name || u.nickname || '-')}</td>
      <td>${u.message_count || 0}</td>
      <td>${u.checkin_streak ? `<span class="badge">${u.checkin_streak}天</span>` : '-'}</td>
      <td class="muted">${formatTime(u.last_seen)}</td>
    </tr>`).join('');
}

function escapeHtml(str) {
  if (str == null) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

function formatTime(ts) {
  if (!ts) return '-';
  const d = new Date(ts * 1000);
  const pad = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function formatDate(dateStr) {
  if (!dateStr) return '-';
  return dateStr;
}

async function loadProfileSelect(groupId, force = false) {
  if (activeUsersCache.length === 0 || force) {
    try {
      const params = { group_id: groupId };
      if (force) params._ = Date.now();
      const data = await apiGet('stats', params);
      if (data && data.active_users) {
        activeUsersCache = data.active_users;
      }
    } catch (e) {
      console.error('加载用户列表失败', e);
    }
  }
  updateProfileSelect();
}

function updateProfileSelect() {
  const select = document.getElementById('profileSelect');
  if (!select) return;
  if (activeUsersCache.length === 0) {
    select.innerHTML = '<option value="">暂无成员数据</option>';
    return;
  }
  const prev = select.value;
  select.innerHTML = '';
  activeUsersCache.forEach(u => {
    const opt = document.createElement('option');
    opt.value = u.user_id;
    opt.textContent = u.user_name || u.user_id;
    select.appendChild(opt);
  });
  if (prev && activeUsersCache.some(u => u.user_id === prev)) {
    select.value = prev;
    loadProfile(currentGroup, prev);
  } else if (activeUsersCache.length > 0) {
    select.value = activeUsersCache[0].user_id;
    loadProfile(currentGroup, activeUsersCache[0].user_id);
  }
}

async function loadProfile(groupId, userId) {
  try {
    const data = await apiGet('profile', { group_id: groupId, user_id: userId });
    if (data) {
      renderProfile(data);
    }
  } catch (e) {
    console.error('加载个人信息失败', e);
  }
}

function renderProfile(data) {
  document.getElementById('profileName').textContent = data.user_name || data.user_id || '-';
  document.getElementById('profileMessages').textContent = data.message_count ?? 0;
  document.getElementById('profileCheckin').textContent = data.checkin_count ?? 0;
  document.getElementById('profileStreak').textContent = `连续 ${data.checkin_streak ?? 0} 天`;
  document.getElementById('profileRole').textContent = data.role || '普通成员';
  document.getElementById('profileCoins').textContent = data.coins ?? 0;
  document.getElementById('profileReports').textContent = data.report_count ?? 0;
  document.getElementById('profileFirstSeen').textContent = formatTime(data.first_seen);
  document.getElementById('profileLastSeen').textContent = formatTime(data.last_seen);

  const personalSettings = data.personal_settings || {};
  document.getElementById('personalNickname').value = personalSettings.nickname || '';
  document.getElementById('personalWelcome').checked = personalSettings.welcome_msg !== false;
  document.getElementById('personalCheckinRemind').checked = personalSettings.checkin_remind !== false;
  document.getElementById('personalSleepVisibility').value = personalSettings.sleep_visibility || 'public';
}

function bindPersonalSettings() {
  const btn = document.getElementById('savePersonalSettingsBtn');
  if (btn) {
    btn.addEventListener('click', async () => {
      const userId = document.getElementById('profileSelect').value;
      if (!userId || !currentGroup) {
        alert('请先选择群成员');
        return;
      }
      const settings = {
        nickname: document.getElementById('personalNickname').value,
        welcome_msg: document.getElementById('personalWelcome').checked,
        checkin_remind: document.getElementById('personalCheckinRemind').checked,
        sleep_visibility: document.getElementById('personalSleepVisibility').value,
      };
      try {
        const res = await apiPost('profile/settings', {
          group_id: currentGroup,
          user_id: userId,
          settings: settings,
        });
        if (res && res.status === 'ok') {
          alert('个人设置保存成功');
          loadProfile(currentGroup, userId);
        } else {
          alert('保存失败：' + (res?.message || '未知错误'));
        }
      } catch (e) {
        alert('保存失败：' + (e.message || e));
      }
    });
  }
}

function bindReports() {
  const btn = document.getElementById('refreshReportsBtn');
  if (btn) {
    btn.addEventListener('click', () => {
      if (currentGroup) loadReports(currentGroup, true);
    });
  }
  const sel = document.getElementById('reportStatusFilter');
  if (sel) {
    sel.addEventListener('change', () => {
      if (currentGroup) loadReports(currentGroup, true);
    });
  }
  const listEl = document.getElementById('reportsList');
  if (listEl) {
    listEl.addEventListener('click', async (e) => {
      const target = e.target instanceof Element ? e.target.closest('[data-action]') : null;
      if (!target || !currentGroup) return;
      const action = target.dataset.action;
      const id = target.dataset.id;
      if (!action || !id) return;
      if (action === 'handle' || action === 'view') {
        const reports = await getReportsCache();
        const record = reports.find(r => String(r.id) === String(id));
        if (record) {
          openReportModal(record);
        } else {
          alert('未找到该举报记录，请刷新后重试');
        }
      } else if (action === 'delete') {
        const ok = confirm('确认删除该举报记录？此操作不可恢复。');
        if (!ok) return;
        try {
          await apiPost('reports', { id, action: 'delete', group_id: currentGroup });
          loadReports(currentGroup, true);
        } catch (err) {
          alert('删除失败：' + (err.message || err));
        }
      }
    });
  }

  const modal = document.getElementById('reportHandleModal');
  if (modal) {
    modal.addEventListener('click', (e) => {
      if (e.target === modal) {
        closeReportModal();
      }
    });
  }

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      const modal = document.getElementById('reportHandleModal');
      if (modal && modal.classList.contains('show')) {
        closeReportModal();
      }
    }
  });

  const presetBtns = document.querySelectorAll('.preset-btn');
  presetBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      const minutes = parseInt(btn.dataset.minutes) || 0;
      const input = document.getElementById('modalMuteMinutes');
      if (input && !input.disabled) {
        input.value = minutes;
      }
    });
  });

  const modalCloseBtn = document.getElementById('modalCloseBtn');
  if (modalCloseBtn) {
    modalCloseBtn.addEventListener('click', closeReportModal);
  }
  const modalCancelBtn = document.getElementById('modalCancelBtn');
  if (modalCancelBtn) {
    modalCancelBtn.addEventListener('click', closeReportModal);
  }
  const modalSubmitBtn = document.getElementById('modalSubmitBtn');
  if (modalSubmitBtn) {
    modalSubmitBtn.addEventListener('click', submitReportHandle);
  }
}

let reportsCache = [];

async function getReportsCache() {
  return reportsCache;
}

function openReportModal(record) {
  currentReportRecord = record;
  const modal = document.getElementById('reportHandleModal');
  if (!modal) return;

  document.getElementById('modalReporter').textContent = `${record.reporter_name || record.reporter_id} (${record.reporter_id})`;
  document.getElementById('modalTarget').textContent = `${record.target_name || record.target_id} (${record.target_id})`;
  document.getElementById('modalReason').textContent = record.reason || '-';
  document.getElementById('modalTime').textContent = formatTime(record.created_at);

  const isPending = record.status === 'pending';
  const titleEl = document.getElementById('modalTitle');
  const resultSelect = document.getElementById('modalResult');
  const warnCheckbox = document.getElementById('modalWarn');
  const muteInput = document.getElementById('modalMuteMinutes');
  const noteTextarea = document.getElementById('modalNote');
  const submitBtn = document.getElementById('modalSubmitBtn');
  const presetBtns = document.querySelectorAll('.preset-btn');

  if (isPending) {
    titleEl.textContent = '举报处理';
    resultSelect.value = 'resolved';
    warnCheckbox.checked = false;
    muteInput.value = 0;
    noteTextarea.value = '';

    resultSelect.disabled = false;
    warnCheckbox.disabled = false;
    muteInput.disabled = false;
    noteTextarea.disabled = false;
    submitBtn.style.display = '';
    presetBtns.forEach(btn => btn.disabled = false);
  } else {
    titleEl.textContent = '举报详情';
    resultSelect.value = record.status === 'resolved' ? 'resolved' : 'rejected';
    warnCheckbox.checked = !!record.warned;
    muteInput.value = record.mute_minutes || 0;
    noteTextarea.value = record.handle_note || '';

    resultSelect.disabled = true;
    warnCheckbox.disabled = true;
    muteInput.disabled = true;
    noteTextarea.disabled = true;
    submitBtn.style.display = 'none';
    presetBtns.forEach(btn => btn.disabled = true);
  }

  modal.classList.add('show');
}

function closeReportModal() {
  currentReportRecord = null;
  const modal = document.getElementById('reportHandleModal');
  if (modal) {
    modal.classList.remove('show');
  }
}

async function submitReportHandle() {
  if (!currentReportRecord || !currentGroup) return;

  const result = document.getElementById('modalResult').value;
  const warn = document.getElementById('modalWarn').checked;
  const muteMinutes = parseInt(document.getElementById('modalMuteMinutes').value) || 0;
  const note = document.getElementById('modalNote').value;

  try {
    await apiPost('reports', {
      id: currentReportRecord.id,
      action: 'handle',
      result: result,
      warn: warn,
      mute_minutes: muteMinutes,
      note: note,
      handler: 'webui',
      group_id: currentGroup
    });
    closeReportModal();
    loadReports(currentGroup, true);
  } catch (err) {
    alert('处理失败：' + (err.message || err));
  }
}

async function loadReports(groupId, force = false) {
  const statusFilter = document.getElementById('reportStatusFilter')?.value || '';
  const params = { group_id: groupId };
  if (statusFilter) params.status = statusFilter;

  let reports = [];
  try {
    reports = await apiGet('reports', params) || [];
    reportsCache = reports;
  } catch (e) {
    console.error('加载举报记录失败:', e);
  }

  const listEl = document.getElementById('reportsList');
  if (!listEl) return;

  const total = reports.length;
  const pending = reports.filter(r => r.status === 'pending').length;
  const resolved = reports.filter(r => r.status === 'resolved').length;
  const rejected = reports.filter(r => r.status === 'rejected').length;

  const totalEl = document.getElementById('reportTotal');
  const pendingEl = document.getElementById('reportPending');
  const resolvedEl = document.getElementById('reportResolved');
  const rejectedEl = document.getElementById('reportRejected');
  if (totalEl) totalEl.textContent = total;
  if (pendingEl) pendingEl.textContent = pending;
  if (resolvedEl) resolvedEl.textContent = resolved;
  if (rejectedEl) rejectedEl.textContent = rejected;

  if (!reports.length) {
    listEl.innerHTML = '<div class="empty-state">暂无举报记录</div>';
    return;
  }

  const statusMap = {
    pending: { text: '待处理', cls: 'status-pending' },
    resolved: { text: '已处理', cls: 'status-resolved' },
    rejected: { text: '已驳回', cls: 'status-rejected' },
  };

  let html = '<table class="data-table"><thead><tr>';
  html += '<th style="width:60px">编号</th>';
  html += '<th>举报人</th><th>被举报人</th><th>举报理由</th>';
  html += '<th style="width:100px">状态</th><th style="width:150px">时间</th>';
  html += '<th style="width:140px">操作</th>';
  html += '</tr></thead><tbody>';

  for (const r of reports) {
    const st = statusMap[r.status] || statusMap.pending;
    const t = formatTime(r.created_at);
    const isPending = r.status === 'pending';
    html += `<tr>
      <td>#${r.id}</td>
      <td>${escapeHtml(r.reporter_name || r.reporter_id)}<br><span style="color:#94a3b8;font-size:12px">${escapeHtml(r.reporter_id)}</span></td>
      <td>${escapeHtml(r.target_name || r.target_id)}<br><span style="color:#94a3b8;font-size:12px">${escapeHtml(r.target_id)}</span></td>
      <td style="max-width:300px">${escapeHtml(r.reason || '')}</td>
      <td><span class="tag ${st.cls}">${st.text}</span></td>
      <td>${t}</td>
      <td>
        <div class="action-icons">
          <button class="icon-btn ${isPending ? 'primary' : 'info'}" data-action="${isPending ? 'handle' : 'view'}" data-id="${r.id}" title="${isPending ? '处理' : '查看详情'}">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              ${isPending 
                ? '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline>'
                : '<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="12" r="3"></circle>'
              }
            </svg>
          </button>
          <button class="icon-btn danger" data-action="delete" data-id="${r.id}" title="删除">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <polyline points="3 6 5 6 21 6"></polyline>
              <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
            </svg>
          </button>
        </div>
      </td>
    </tr>`;
  }
  html += '</tbody></table>';
  listEl.innerHTML = html;
}

function bindWelcome() {
  const saveBtn = document.getElementById('saveWelcomeBtn');
  if (saveBtn) {
    saveBtn.addEventListener('click', saveWelcomeConfig);
  }
}

async function loadWelcomeStats(groupId) {
  try {
    const params = { group_id: groupId };
    const data = await apiGet('stats', params);
    if (!data) return;
    renderWelcomeStats(data);
  } catch (e) {
    console.error('加载入群统计数据失败:', e);
  }
}

function renderWelcomeStats(data) {
  const todayEl = document.getElementById('welcomeTodayJoin');
  const yesterdayEl = document.getElementById('welcomeYesterdayJoin');
  const totalEl = document.getElementById('welcomeTotalJoin');
  if (todayEl) todayEl.textContent = data.today_join ?? 0;
  if (yesterdayEl) yesterdayEl.textContent = data.yesterday_join ?? 0;
  if (totalEl) totalEl.textContent = data.total_join ?? 0;
}

async function loadWelcomeConfig() {
  try {
    const config = await apiGet('config');
    if (!config) return;
    const welcomeConfig = config.welcome_config || {};

    const fields = {
      welcomeEnabled: 'welcome_enabled',
      welcomeGroup: 'welcome_group',
      welcomePrivate: 'welcome_private',
      welcomeMessage: 'welcome_message',
      verifyEnabled: 'verify_enabled',
      verifyMode: 'verify_mode',
      verifyQuestion: 'verify_question',
      verifyAnswer: 'verify_answer',
      verifyTimeout: 'verify_timeout',
      verifyMaxRetries: 'verify_max_retries',
      verifyWarningTime: 'verify_warning_time',
      verifyKickDelay: 'verify_kick_delay',
      verifyFailAction: 'verify_fail_action',
      verifyMuteDuration: 'verify_mute_duration',
      newMemberPrompt: 'new_member_prompt',
      verifySuccessMsg: 'verify_success_msg',
      wrongAnswerPrompt: 'wrong_answer_prompt',
      countdownWarningPrompt: 'countdown_warning_prompt',
      failureMessage: 'failure_message',
      kickMessage: 'kick_message',
    };

    for (const [id, key] of Object.entries(fields)) {
      const el = document.getElementById(id);
      if (!el) continue;
      const val = welcomeConfig[key];
      if (el.type === 'checkbox') {
        el.checked = !!val;
      } else if (el.type === 'number') {
        el.value = val ?? (id === 'verifyTimeout' ? 300 : '');
      } else {
        el.value = val ?? '';
      }
    }

    const enabledGroupsEl = document.getElementById('verifyEnabledGroups');
    if (enabledGroupsEl) {
      const groups = welcomeConfig.enabled_groups || [];
      enabledGroupsEl.value = Array.isArray(groups) ? groups.join('\n') : '';
    }

    const verifyModeEl = document.getElementById('verifyMode');
    const customFields = document.getElementById('customVerifyFields');
    if (verifyModeEl && customFields) {
      const toggleCustom = () => {
        customFields.style.display = verifyModeEl.value === 'custom' ? 'block' : 'none';
      };
      verifyModeEl.addEventListener('change', toggleCustom);
      toggleCustom();
    }
  } catch (e) {
    console.error('加载入群配置失败:', e);
    alert('加载配置失败：' + (e.message || e));
  }
}

async function saveWelcomeConfig() {
  try {
    const updates = [];

    const boolFields = {
      welcomeEnabled: 'welcome_enabled',
      welcomeGroup: 'welcome_group',
      welcomePrivate: 'welcome_private',
      verifyEnabled: 'verify_enabled',
    };

    const strFields = {
      welcomeMessage: 'welcome_message',
      verifyMode: 'verify_mode',
      verifyQuestion: 'verify_question',
      verifyAnswer: 'verify_answer',
      verifyFailAction: 'verify_fail_action',
      newMemberPrompt: 'new_member_prompt',
      verifySuccessMsg: 'verify_success_msg',
      wrongAnswerPrompt: 'wrong_answer_prompt',
      countdownWarningPrompt: 'countdown_warning_prompt',
      failureMessage: 'failure_message',
      kickMessage: 'kick_message',
    };

    const intFields = {
      verifyTimeout: 'verify_timeout',
      verifyMaxRetries: 'verify_max_retries',
      verifyWarningTime: 'verify_warning_time',
      verifyKickDelay: 'verify_kick_delay',
      verifyMuteDuration: 'verify_mute_duration',
    };

    for (const [id, key] of Object.entries(boolFields)) {
      const el = document.getElementById(id);
      if (el) updates.push({ key_path: `welcome_config.${key}`, value: el.checked });
    }
    for (const [id, key] of Object.entries(strFields)) {
      const el = document.getElementById(id);
      if (el) updates.push({ key_path: `welcome_config.${key}`, value: el.value || '' });
    }
    for (const [id, key] of Object.entries(intFields)) {
      const el = document.getElementById(id);
      if (el) {
        const val = parseInt(el.value);
        updates.push({ key_path: `welcome_config.${key}`, value: isNaN(val) ? 0 : val });
      }
    }

    const enabledGroupsEl = document.getElementById('verifyEnabledGroups');
    if (enabledGroupsEl) {
      const lines = enabledGroupsEl.value.split('\n').map(l => l.trim()).filter(l => l);
      updates.push({ key_path: 'welcome_config.enabled_groups', value: lines });
    }

    await apiPost('config', { updates });
    alert('保存成功！');
  } catch (e) {
    console.error('保存入群配置失败:', e);
    alert('保存失败：' + (e.message || e));
  }
}

function bindSettings() {
  const saveBtn = document.getElementById('saveSettingsBtn');
  if (saveBtn) {
    saveBtn.addEventListener('click', saveSettings);
  }

  document.querySelectorAll('.form-slider').forEach(slider => {
    const key = slider.dataset.configKey;
    const numberInput = document.querySelector(`.form-number-input[data-config-key="${key}"]`);
    if (numberInput) {
      slider.addEventListener('input', () => {
        numberInput.value = slider.value;
      });
      numberInput.addEventListener('input', () => {
        const val = parseInt(numberInput.value) || 0;
        const min = parseInt(slider.min) || 0;
        const max = parseInt(slider.max) || 100;
        if (val >= min && val <= max) {
          slider.value = val;
        }
      });
    }
  });
}

function getNestedValue(obj, path) {
  return path.split('.').reduce((o, k) => (o && o[k] !== undefined) ? o[k] : undefined, obj);
}

function setNestedValue(obj, path, value) {
  const keys = path.split('.');
  const lastKey = keys.pop();
  const target = keys.reduce((o, k) => {
    if (!o[k]) o[k] = {};
    return o[k];
  }, obj);
  target[lastKey] = value;
}

async function loadSettings() {
  try {
    const config = await apiGet('config');
    if (!config) return;

    document.querySelectorAll('[data-config-key]').forEach(el => {
      const key = el.dataset.configKey;
      const value = getNestedValue(config, key);
      if (value === undefined) return;

      if (el.type === 'checkbox') {
        el.checked = !!value;
      } else if (el.tagName === 'SELECT') {
        el.value = String(value);
      } else if (el.tagName === 'TEXTAREA' && Array.isArray(value)) {
        el.value = value.join('\n');
      } else {
        el.value = String(value);
      }
    });
  } catch (e) {
    console.error('加载设置失败:', e);
    alert('加载设置失败：' + (e.message || e));
  }
}

async function saveSettings() {
  try {
    const updates = [];
    const processed = new Set();

    document.querySelectorAll('[data-config-key]').forEach(el => {
      const key = el.dataset.configKey;
      if (processed.has(key)) return;
      processed.add(key);

      let value;
      if (el.type === 'checkbox') {
        value = el.checked;
      } else if (el.type === 'number' || el.type === 'range') {
        value = parseFloat(el.value);
        if (isNaN(value)) value = 0;
      } else if (el.tagName === 'TEXTAREA' && (
        key.endsWith('admin_emails') ||
        key.endsWith('word_list') ||
        key.endsWith('patterns') ||
        key.endsWith('whitelist') ||
        key.endsWith('blacklist') ||
        el.dataset.configType === 'list'
      )) {
        value = el.value
          .split(/[\n,]/)
          .map(s => s.trim())
          .filter(s => s.length > 0);
      } else {
        value = el.value;
      }

      updates.push({ key_path: key, value });
    });

    await apiPost('config', { updates });
    alert('保存成功！');
  } catch (e) {
    console.error('保存设置失败:', e);
    alert('保存失败：' + (e.message || e));
  }
}

let dmCurrentTab = 'stat';

function bindDataManage() {
  const refreshBtn = document.getElementById('refreshDataManageBtn');
  if (refreshBtn) {
    refreshBtn.addEventListener('click', () => {
      loadDataOverview();
      loadCurrentDmTab();
    });
  }

  document.querySelectorAll('.dm-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      const tabName = tab.dataset.tab;
      if (!tabName) return;
      switchDmTab(tabName);
    });
  });

  const statGroupSel = document.getElementById('dmStatGroupSelect');
  if (statGroupSel) {
    statGroupSel.addEventListener('change', () => {
      loadDmStatDetail(statGroupSel.value);
    });
  }
  const checkinGroupSel = document.getElementById('dmCheckinGroupSelect');
  if (checkinGroupSel) {
    checkinGroupSel.addEventListener('change', () => {
      loadDmCheckinDetail(checkinGroupSel.value);
    });
  }
  const reportGroupSel = document.getElementById('dmReportGroupSelect');
  if (reportGroupSel) {
    reportGroupSel.addEventListener('change', () => {
      loadDmReportDetail(reportGroupSel.value);
    });
  }

  const rsStat = document.getElementById('dmResetStatBtn');
  if (rsStat) rsStat.addEventListener('click', () => dmResetData('reset_stat', dmStatGroupSelectValue()));
  const rsAllStat = document.getElementById('dmResetAllStatBtn');
  if (rsAllStat) rsAllStat.addEventListener('click', () => dmResetData('reset_stat', '', '确认重置全部统计数据？此操作不可恢复。'));
  const rsCheckin = document.getElementById('dmResetCheckinBtn');
  if (rsCheckin) rsCheckin.addEventListener('click', () => dmResetData('reset_checkin', dmCheckinGroupSelectValue()));
  const rsAllCheckin = document.getElementById('dmResetAllCheckinBtn');
  if (rsAllCheckin) rsAllCheckin.addEventListener('click', () => dmResetData('reset_checkin', '', '确认重置全部打卡数据？此操作不可恢复。'));
  const rsReport = document.getElementById('dmResetReportBtn');
  if (rsReport) rsReport.addEventListener('click', () => dmResetData('reset_report', dmReportGroupSelectValue()));
  const rsAllReport = document.getElementById('dmResetAllReportBtn');
  if (rsAllReport) rsAllReport.addEventListener('click', () => dmResetData('reset_report', '', '确认重置全部举报数据？此操作不可恢复。'));
  const rsAdmin = document.getElementById('dmResetAdminSessionsBtn');
  if (rsAdmin) rsAdmin.addEventListener('click', () => dmResetData('reset_admin_sessions', '', '确认重置管理员会话数据？此操作不可恢复。'));
  const rsAll = document.getElementById('dmResetAllBtn');
  if (rsAll) rsAll.addEventListener('click', () => dmResetData('reset_all', '', '确认重置所有数据？此操作不可恢复！'));

  const dmEditModal = document.getElementById('dmEditModal');
  if (dmEditModal) {
    dmEditModal.addEventListener('click', (e) => {
      if (e.target === dmEditModal) closeDmEditModal();
    });
  }
  const dmEditCloseBtn = document.getElementById('dmEditCloseBtn');
  if (dmEditCloseBtn) dmEditCloseBtn.addEventListener('click', closeDmEditModal);
  const dmEditCancelBtn = document.getElementById('dmEditCancelBtn');
  if (dmEditCancelBtn) dmEditCancelBtn.addEventListener('click', closeDmEditModal);
  const dmEditSaveBtn = document.getElementById('dmEditSaveBtn');
  if (dmEditSaveBtn) dmEditSaveBtn.addEventListener('click', saveDmEdit);
}

function dmStatGroupSelectValue() {
  return document.getElementById('dmStatGroupSelect')?.value || '';
}
function dmCheckinGroupSelectValue() {
  return document.getElementById('dmCheckinGroupSelect')?.value || '';
}
function dmReportGroupSelectValue() {
  return document.getElementById('dmReportGroupSelect')?.value || '';
}

function switchDmTab(tabName) {
  dmCurrentTab = tabName;
  document.querySelectorAll('.dm-tab').forEach(t => t.classList.remove('active'));
  document.querySelector(`.dm-tab[data-tab="${tabName}"]`)?.classList.add('active');
  document.querySelectorAll('.dm-tab-panel').forEach(p => p.classList.remove('active'));
  document.querySelector(`.dm-tab-panel[data-panel="${tabName}"]`)?.classList.add('active');
  loadCurrentDmTab();
}

function loadCurrentDmTab() {
  switch (dmCurrentTab) {
    case 'stat': loadDmStatDetail(dmStatGroupSelectValue()); break;
    case 'checkin': loadDmCheckinDetail(dmCheckinGroupSelectValue()); break;
    case 'report': loadDmReportDetail(dmReportGroupSelectValue()); break;
    case 'admin': loadDmAdminSessions(); break;
  }
}

async function loadDataOverview() {
  try {
    const data = await apiGet('data-manage', { action: 'overview' });
    if (!data) return;
    const el = id => document.getElementById(id);
    if (el('dmStatGroups')) el('dmStatGroups').textContent = data.stat_groups || 0;
    if (el('dmStatUsers')) el('dmStatUsers').textContent = data.total_stat_users || 0;
    if (el('dmCheckinUsers')) el('dmCheckinUsers').textContent = data.total_checkin_users || 0;
    if (el('dmTotalReports')) el('dmTotalReports').textContent = data.total_reports || 0;
    if (el('dmPendingReports')) el('dmPendingReports').textContent = data.pending_reports || 0;
    if (el('dmAdminSessions')) el('dmAdminSessions').textContent = data.admin_session_count || 0;
  } catch (e) {
    console.error('加载数据总览失败:', e);
  }
}

async function loadDmStatDetail(groupId) {
  try {
    const data = await apiGet('data-manage', { action: 'stat_detail', group_id: groupId || '' });
    if (!data) return;

    const sel = document.getElementById('dmStatGroupSelect');
    if (sel && Array.isArray(data) && !groupId) {
      const prev = sel.value;
      sel.innerHTML = '<option value="">全部群</option>';
      data.forEach(g => {
        const opt = document.createElement('option');
        opt.value = g.group_id;
        opt.textContent = `${g.group_name || g.group_id} (${g.user_count}人)`;
        sel.appendChild(opt);
      });
      if (prev) sel.value = prev;
    }

    const listEl = document.getElementById('dmStatList');
    if (!listEl) return;

    if (Array.isArray(data)) {
      if (data.length === 0) {
        listEl.innerHTML = '<div class="empty-state">暂无统计数据</div>';
        return;
      }
      let html = '<table class="data-table"><thead><tr>';
      html += '<th>群号</th><th>群名</th><th>用户数</th><th>入群数</th>';
      html += '</tr></thead><tbody>';
      for (const g of data) {
        html += `<tr>
          <td class="mono">${g.group_id}</td>
          <td>${escapeHtml(g.group_name || '-')}</td>
          <td>${g.user_count || 0}</td>
          <td>${g.join_count || 0}</td>
        </tr>`;
      }
      html += '</tbody></table>';
      listEl.innerHTML = html;
    } else {
      const users = data.users || [];
      if (users.length === 0) {
        listEl.innerHTML = '<div class="empty-state">该群暂无统计数据</div>';
        return;
      }
      let html = `<div style="margin-bottom:10px;color:var(--text-muted);font-size:0.8125rem;">共 ${data.total_users || 0} 位用户，显示前200名</div>`;
      html += '<table class="data-table"><thead><tr>';
      html += '<th style="width:60px">#</th><th>用户ID</th><th>昵称</th><th>消息数</th><th>首次活跃</th><th>最后活跃</th><th style="width:100px">操作</th>';
      html += '</tr></thead><tbody>';
      users.forEach((u, idx) => {
        html += `<tr>
          <td>${idx + 1}</td>
          <td class="mono">${u.user_id}</td>
          <td>${escapeHtml(u.user_name || '-')}</td>
          <td>${u.message_count || 0}</td>
          <td>${formatTime(u.first_seen)}</td>
          <td>${formatTime(u.last_seen)}</td>
          <td><div class="action-icons">
            <button class="icon-btn info dm-edit-user" data-type="stat" data-user="${u.user_id}" data-group="${data.group_id || ''}" title="编辑">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path>
                <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path>
              </svg>
            </button>
            <button class="icon-btn danger dm-delete-user" data-type="stat" data-user="${u.user_id}" data-group="${data.group_id || ''}" title="删除">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <polyline points="3 6 5 6 21 6"></polyline>
                <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
              </svg>
            </button>
          </div></td>
        </tr>`;
      });
      html += '</tbody></table>';
      listEl.innerHTML = html;

      bindDmEditEvents();
    }
  } catch (e) {
    console.error('加载统计详情失败:', e);
  }
}

async function loadDmCheckinDetail(groupId) {
  try {
    const data = await apiGet('data-manage', { action: 'checkin_detail', group_id: groupId || '' });
    if (!data) return;

    const sel = document.getElementById('dmCheckinGroupSelect');
    if (sel && Array.isArray(data) && !groupId) {
      const prev = sel.value;
      sel.innerHTML = '<option value="">全部群</option>';
      data.forEach(g => {
        const opt = document.createElement('option');
        opt.value = g.group_id;
        opt.textContent = `${g.group_id} (${g.user_count}人)`;
        sel.appendChild(opt);
      });
      if (prev) sel.value = prev;
    }

    const listEl = document.getElementById('dmCheckinList');
    if (!listEl) return;

    if (Array.isArray(data)) {
      if (data.length === 0) {
        listEl.innerHTML = '<div class="empty-state">暂无打卡数据</div>';
        return;
      }
      let html = '<table class="data-table"><thead><tr>';
      html += '<th>群号</th><th>打卡用户数</th>';
      html += '</tr></thead><tbody>';
      for (const g of data) {
        html += `<tr>
          <td class="mono">${g.group_id}</td>
          <td>${g.user_count || 0}</td>
        </tr>`;
      }
      html += '</tbody></table>';
      listEl.innerHTML = html;
    } else {
      const users = data.users || [];
      if (users.length === 0) {
        listEl.innerHTML = '<div class="empty-state">该群暂无打卡数据</div>';
        return;
      }
      let html = `<div style="margin-bottom:10px;color:var(--text-muted);font-size:0.8125rem;">共 ${data.total_users || 0} 位用户，显示前200名</div>`;
      html += '<table class="data-table"><thead><tr>';
      html += '<th style="width:60px">#</th><th>用户ID</th><th>昵称</th><th>累计次数</th><th>连续天数</th><th>金币</th><th>最后打卡</th><th style="width:100px">操作</th>';
      html += '</tr></thead><tbody>';
      users.forEach((u, idx) => {
        html += `<tr>
          <td>${idx + 1}</td>
          <td class="mono">${u.user_id}</td>
          <td>${escapeHtml(u.user_name || '-')}</td>
          <td>${u.count || 0}</td>
          <td><span class="badge badge-amber">${u.streak || 0} 天</span></td>
          <td>${u.coins || 0}</td>
          <td>${u.last_date || '-'}</td>
          <td><div class="action-icons">
            <button class="icon-btn info dm-edit-user" data-type="checkin" data-user="${u.user_id}" data-group="${data.group_id || ''}" title="编辑">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path>
                <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path>
              </svg>
            </button>
            <button class="icon-btn danger dm-delete-user" data-type="checkin" data-user="${u.user_id}" data-group="${data.group_id || ''}" title="删除">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <polyline points="3 6 5 6 21 6"></polyline>
                <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
              </svg>
            </button>
          </div></td>
        </tr>`;
      });
      html += '</tbody></table>';
      listEl.innerHTML = html;

      bindDmEditEvents();
    }
  } catch (e) {
    console.error('加载打卡详情失败:', e);
  }
}

async function loadDmReportDetail(groupId) {
  try {
    const data = await apiGet('data-manage', { action: 'report_detail', group_id: groupId || '' });
    if (!data) return;

    const sel = document.getElementById('dmReportGroupSelect');
    if (sel && Array.isArray(data) && !groupId) {
      const prev = sel.value;
      sel.innerHTML = '<option value="">全部群</option>';
      data.forEach(g => {
        const opt = document.createElement('option');
        opt.value = g.group_id;
        opt.textContent = `${g.group_id} (${g.total_count}条, 待处理${g.pending_count})`;
        sel.appendChild(opt);
      });
      if (prev) sel.value = prev;
    }

    const listEl = document.getElementById('dmReportList');
    if (!listEl) return;

    if (Array.isArray(data)) {
      if (data.length === 0) {
        listEl.innerHTML = '<div class="empty-state">暂无举报数据</div>';
        return;
      }
      let html = '<table class="data-table"><thead><tr>';
      html += '<th>群号</th><th>总举报数</th><th>待处理</th>';
      html += '</tr></thead><tbody>';
      for (const g of data) {
        html += `<tr>
          <td class="mono">${g.group_id}</td>
          <td>${g.total_count || 0}</td>
          <td><span class="tag status-pending">${g.pending_count || 0}</span></td>
        </tr>`;
      }
      html += '</tbody></table>';
      listEl.innerHTML = html;
    } else {
      const records = data.records || [];
      if (records.length === 0) {
        listEl.innerHTML = '<div class="empty-state">该群暂无举报数据</div>';
        return;
      }
      const statusMap = {
        pending: { text: '待处理', cls: 'status-pending' },
        resolved: { text: '已处理', cls: 'status-resolved' },
        rejected: { text: '已驳回', cls: 'status-rejected' },
      };
      let html = `<div style="margin-bottom:10px;color:var(--text-muted);font-size:0.8125rem;">共 ${data.total_count || 0} 条举报，显示最近200条</div>`;
      html += '<table class="data-table"><thead><tr>';
      html += '<th style="width:60px">编号</th><th>举报人</th><th>被举报人</th><th>理由</th><th style="width:100px">状态</th><th style="width:150px">时间</th>';
      html += '</tr></thead><tbody>';
      for (const r of records.slice().reverse()) {
        const st = statusMap[r.status] || statusMap.pending;
        html += `<tr>
          <td>#${r.id}</td>
          <td>${escapeHtml(r.reporter_name || r.reporter_id)}</td>
          <td>${escapeHtml(r.target_name || r.target_id)}</td>
          <td style="max-width:250px">${escapeHtml(r.reason || '')}</td>
          <td><span class="tag ${st.cls}">${st.text}</span></td>
          <td>${formatTime(r.created_at)}</td>
        </tr>`;
      }
      html += '</tbody></table>';
      listEl.innerHTML = html;
    }
  } catch (e) {
    console.error('加载举报详情失败:', e);
  }
}

async function loadDmAdminSessions() {
  try {
    const data = await apiGet('data-manage', { action: 'admin_sessions' });
    if (!data) return;
    const listEl = document.getElementById('dmAdminList');
    if (!listEl) return;
    if (data.length === 0) {
      listEl.innerHTML = '<div class="empty-state">暂无管理员会话数据</div>';
      return;
    }
    let html = '<table class="data-table"><thead><tr>';
    html += '<th>用户ID</th><th>私信会话</th><th>群聊会话数</th><th>群列表</th>';
    html += '</tr></thead><tbody>';
    for (const s of data) {
      html += `<tr>
        <td class="mono">${s.user_id}</td>
        <td>${s.has_private ? '<span class="tag status-resolved">已激活</span>' : '<span class="tag status-pending">未激活</span>'}</td>
        <td>${s.group_count || 0}</td>
        <td class="mono" style="max-width:300px;font-size:0.75rem;">${escapeHtml((s.groups || []).join(', ') || '-')}</td>
      </tr>`;
    }
    html += '</tbody></table>';
    listEl.innerHTML = html;
  } catch (e) {
    console.error('加载管理员会话失败:', e);
  }
}

let dmEditContext = null;

function bindDmEditEvents() {
  const listEls = ['dmStatList', 'dmCheckinList'];
  listEls.forEach(listId => {
    const listEl = document.getElementById(listId);
    if (!listEl) return;
    listEl.querySelectorAll('.dm-edit-user').forEach(btn => {
      btn.addEventListener('click', () => {
        const type = btn.dataset.type;
        const user = btn.dataset.user;
        const group = btn.dataset.group;
        openDmEditModal(type, user, group);
      });
    });
    listEl.querySelectorAll('.dm-delete-user').forEach(btn => {
      btn.addEventListener('click', async () => {
        const type = btn.dataset.type;
        const user = btn.dataset.user;
        const group = btn.dataset.group;
        if (!confirm(`确认删除用户 ${user} 的数据？`)) return;
        const action = type === 'stat' ? 'delete_user_stat' : 'delete_user_checkin';
        try {
          await apiPost('data-manage', { action, group_id: group, user_id: user });
          if (type === 'stat') loadDmStatDetail(group);
          else loadDmCheckinDetail(group);
          loadDataOverview();
        } catch (err) {
          alert('删除失败：' + (err.message || err));
        }
      });
    });
  });
}

async function openDmEditModal(type, userId, groupId) {
  dmEditContext = { type, userId, groupId };
  const modal = document.getElementById('dmEditModal');
  const titleEl = document.getElementById('dmEditTitle');
  const fieldsEl = document.getElementById('dmEditFields');
  if (!modal || !fieldsEl) return;

  titleEl.textContent = type === 'stat' ? '编辑统计数据' : '编辑打卡数据';

  // 先渲染骨架（默认值），立刻打开 modal，避免点击后无响应
  let skeleton = '';
  if (type === 'stat') {
    skeleton += dmFieldHtml('user_name', '昵称', 'text', '');
    skeleton += dmFieldHtml('message_count', '消息数', 'number', 0);
    skeleton += dmFieldHtml('first_seen', '首次活跃时间戳', 'number', 0);
    skeleton += dmFieldHtml('last_seen', '最后活跃时间戳', 'number', 0);
  } else {
    skeleton += dmFieldHtml('user_name', '昵称', 'text', '');
    skeleton += dmFieldHtml('count', '累计次数', 'number', 0);
    skeleton += dmFieldHtml('streak', '连续天数', 'number', 0);
    skeleton += dmFieldHtml('coins', '金币', 'number', 0);
    skeleton += dmFieldHtml('last_date', '最后打卡日期', 'text', '');
  }
  fieldsEl.innerHTML = skeleton;
  modal.classList.add('show');

  // 异步拉取用户实际数据并回填
  try {
    const action = type === 'stat' ? 'get_user_stat' : 'get_user_checkin';
    const res = await apiGet('data-manage', { action, group_id: groupId || '', user_id: userId || '' });
    const data = res && res.data ? res.data : (res || null);
    if (!data) return;

    const setVal = (key, val) => {
      const input = fieldsEl.querySelector(`[data-field="${key}"]`);
      if (input) input.value = (val === null || val === undefined) ? '' : val;
    };

    if (type === 'stat') {
      setVal('user_name', data.user_name || '');
      setVal('message_count', data.message_count ?? 0);
      setVal('first_seen', data.first_seen ?? 0);
      setVal('last_seen', data.last_seen ?? 0);
    } else {
      setVal('user_name', data.user_name || '');
      setVal('count', data.count ?? 0);
      setVal('streak', data.streak ?? 0);
      setVal('coins', data.coins ?? 0);
      setVal('last_date', data.last_date || '');
    }
  } catch (e) {
    console.error('加载用户数据失败:', e);
  }
}

function dmFieldHtml(key, label, type, defVal) {
  return `<div class="form-group" style="padding:10px 0;border-bottom:1px solid var(--border);">
    <label class="form-label"><span>${label}</span></label>
    <input type="${type}" class="form-input" data-field="${key}" value="${defVal}" />
  </div>`;
}

async function saveDmEdit() {
  if (!dmEditContext) return;
  const { type, userId, groupId } = dmEditContext;
  const fields = {};
  document.querySelectorAll('#dmEditFields [data-field]').forEach(input => {
    const key = input.dataset.field;
    let val = input.value;
    if (input.type === 'number') {
      val = parseInt(val) || 0;
    }
    fields[key] = val;
  });
  const action = type === 'stat' ? 'edit_user_stat' : 'edit_user_checkin';
  try {
    await apiPost('data-manage', { action, group_id: groupId, user_id: userId, fields });
    closeDmEditModal();
    if (type === 'stat') loadDmStatDetail(groupId);
    else loadDmCheckinDetail(groupId);
    loadDataOverview();
  } catch (err) {
    alert('保存失败：' + (err.message || err));
  }
}

function closeDmEditModal() {
  dmEditContext = null;
  const modal = document.getElementById('dmEditModal');
  if (modal) modal.classList.remove('show');
}

async function dmResetData(action, groupId, customMsg) {
  let msg = customMsg || '';
  if (!msg) {
    if (groupId) {
      msg = `确认重置群 ${groupId} 的数据？此操作不可恢复。`;
    } else {
      msg = '确认重置数据？此操作不可恢复。';
    }
  }
  if (!confirm(msg)) return;
  try {
    const payload = { action };
    if (groupId) payload.group_id = groupId;
    await apiPost('data-manage', payload);
    alert('操作成功！');
    loadDataOverview();
    loadCurrentDmTab();
  } catch (e) {
    alert('操作失败：' + (e.message || e));
  }
}

function bindSleep() {
  const refreshBtn = document.getElementById('refreshSleepBtn');
  if (refreshBtn) {
    refreshBtn.addEventListener('click', () => {
      if (currentGroup) loadSleepData(currentGroup);
    });
  }

  const sessionsBody = document.getElementById('sleepSessionsBody');
  if (sessionsBody) {
    sessionsBody.addEventListener('click', async (e) => {
      const target = e.target;
      if (target.classList.contains('sleep-delete-btn')) {
        const id = target.dataset.id;
        if (!id || !confirm('确认删除该睡眠会话？')) return;
        try {
          await apiPost('sleep', { action: 'delete', id, group_id: currentGroup });
          alert('删除成功');
          loadSleepData(currentGroup);
        } catch (err) {
          alert('删除失败：' + (err.message || err));
        }
      }
    });
  }
}

async function loadSleepData(groupId) {
  if (!groupId) return;
  try {
    const data = await apiGet('sleep', { group_id: groupId });
    if (data) renderSleep(data);
  } catch (e) {
    console.error('加载睡眠数据失败:', e);
    const sessionsBody = document.getElementById('sleepSessionsBody');
    if (sessionsBody) {
      sessionsBody.innerHTML = `<tr><td colspan="7" class="empty-state">加载失败：${escapeHtml(e.message || e)}</td></tr>`;
    }
  }
}

function renderSleep(data) {
  const stats = data.stats || {};
  const rank = data.rank || [];
  const sessions = data.sessions || [];

  const el = id => document.getElementById(id);

  if (el('sleepTotalSessions')) el('sleepTotalSessions').textContent = stats.total_sessions || 0;
  if (el('sleepAvgHours')) el('sleepAvgHours').textContent = stats.avg_hours != null ? stats.avg_hours.toFixed(1) : '0';
  if (el('sleepActiveUsers')) el('sleepActiveUsers').textContent = stats.active_users || 0;
  if (el('sleepBestStreak')) el('sleepBestStreak').textContent = stats.best_streak || 0;

  const sessionsBody = el('sleepSessionsBody');
  if (sessionsBody) {
    if (!sessions.length) {
      sessionsBody.innerHTML = '<tr><td colspan="7" class="empty-state">暂无睡眠会话</td></tr>';
    } else {
      sessionsBody.innerHTML = sessions.map(s => {
        const sleepTime = s.sleep_time ? formatTime(s.sleep_time) : '-';
        const wakeTime = s.wake_time ? formatTime(s.wake_time) : '-';
        const duration = s.duration_hours != null ? s.duration_hours.toFixed(1) : '-';
        let statusText = '';
        let statusClass = '';
        if (s.status === 'open') {
          statusText = '进行中';
          statusClass = 'status-pending';
        } else if (s.status === 'closed') {
          statusText = '已完成';
          statusClass = 'status-resolved';
        } else if (s.status === 'abandoned') {
          statusText = '已废弃';
          statusClass = 'status-rejected';
        } else {
          statusText = s.status || '-';
        }
        return `
          <tr>
            <td class="mono">${s.id}</td>
            <td>${escapeHtml(s.user_name || s.user_id || '-')}</td>
            <td><span class="tag ${statusClass}">${statusText}</span></td>
            <td class="mono">${sleepTime}</td>
            <td class="mono">${wakeTime}</td>
            <td>${duration}</td>
            <td>
              <button class="btn btn-sm btn-danger sleep-delete-btn" data-id="${s.id}">删除</button>
            </td>
          </tr>
        `;
      }).join('');
    }
  }

  const rankBody = el('sleepRankBody');
  if (rankBody) {
    if (!rank.length) {
      rankBody.innerHTML = '<tr><td colspan="5" class="empty-state">暂无排行数据</td></tr>';
    } else {
      rankBody.innerHTML = rank.map((r, idx) => `
        <tr>
          <td>${idx + 1}</td>
          <td>${escapeHtml(r.user_name || r.user_id || '-')}</td>
          <td>${r.streak || 0}</td>
          <td>${r.total_sessions || 0}</td>
          <td>${r.avg_hours != null ? r.avg_hours.toFixed(1) : '-'}</td>
        </tr>
      `).join('');
    }
  }

  loadSleepConfig();
}

async function loadSleepConfig() {
  try {
    const config = await apiGet('config');
    if (!config) return;
    const c = config.sleep_config || {};

    const setVal = (id, val, type = 'text') => {
      const el = document.getElementById(id);
      if (!el) return;
      if (type === 'checkbox') el.checked = !!val;
      else if (type === 'number') el.value = val ?? '';
      else el.value = val ?? '';
    };

    setVal('sleepEnabled', c.enabled, 'checkbox');
    setVal('sleepReplyMode', c.reply_mode || 'static');
    setVal('sleepIgnoreCase', c.ignore_case, 'checkbox');
    setVal('sleepNormalizeWidth', c.normalize_width, 'checkbox');
    setVal('sleepDayBoundary', c.day_boundary_hour ?? 5, 'number');
    setVal('sleepMaxOpenHours', c.max_open_session_hours ?? 24, 'number');
    setVal('sleepDuplicateNight', c.duplicate_night_policy || 'ignore');
    setVal('sleepOrphanMorning', c.orphan_morning_policy || 'warn_only');
    setVal('sleepAutoFillHours', c.auto_fill_default_hours ?? 8, 'number');
    setVal('sleepGoodNightReply', c.good_night_reply || '');
    setVal('sleepGoodMorningReply', c.good_morning_reply || '');

    const morningEl = document.getElementById('sleepMorningPatterns');
    if (morningEl) {
      morningEl.value = Array.isArray(c.good_morning_patterns)
        ? c.good_morning_patterns.join('\n') : '';
    }
    const nightEl = document.getElementById('sleepNightPatterns');
    if (nightEl) {
      nightEl.value = Array.isArray(c.good_night_patterns)
        ? c.good_night_patterns.join('\n') : '';
    }
  } catch (e) {
    console.error('加载睡眠配置失败:', e);
  }
}

async function saveSleepConfig() {
  try {
    const updates = [];

    const getVal = (id, type = 'text') => {
      const el = document.getElementById(id);
      if (!el) return null;
      if (type === 'checkbox') return el.checked;
      if (type === 'number') return parseInt(el.value) || 0;
      return el.value || '';
    };

    updates.push({ key_path: 'sleep_config.enabled', value: getVal('sleepEnabled', 'checkbox') });
    updates.push({ key_path: 'sleep_config.reply_mode', value: getVal('sleepReplyMode') });
    updates.push({ key_path: 'sleep_config.ignore_case', value: getVal('sleepIgnoreCase', 'checkbox') });
    updates.push({ key_path: 'sleep_config.normalize_width', value: getVal('sleepNormalizeWidth', 'checkbox') });
    updates.push({ key_path: 'sleep_config.day_boundary_hour', value: getVal('sleepDayBoundary', 'number') });
    updates.push({ key_path: 'sleep_config.max_open_session_hours', value: getVal('sleepMaxOpenHours', 'number') });
    updates.push({ key_path: 'sleep_config.duplicate_night_policy', value: getVal('sleepDuplicateNight') });
    updates.push({ key_path: 'sleep_config.orphan_morning_policy', value: getVal('sleepOrphanMorning') });
    updates.push({ key_path: 'sleep_config.auto_fill_default_hours', value: getVal('sleepAutoFillHours', 'number') });
    updates.push({ key_path: 'sleep_config.good_night_reply', value: getVal('sleepGoodNightReply') });
    updates.push({ key_path: 'sleep_config.good_morning_reply', value: getVal('sleepGoodMorningReply') });

    const morningEl = document.getElementById('sleepMorningPatterns');
    if (morningEl) {
      const lines = morningEl.value.split('\n').map(l => l.trim()).filter(l => l);
      updates.push({ key_path: 'sleep_config.good_morning_patterns', value: lines });
    }
    const nightEl = document.getElementById('sleepNightPatterns');
    if (nightEl) {
      const lines = nightEl.value.split('\n').map(l => l.trim()).filter(l => l);
      updates.push({ key_path: 'sleep_config.good_night_patterns', value: lines });
    }

    await apiPost('config', { updates });
    alert('保存成功！');
  } catch (e) {
    console.error('保存睡眠配置失败:', e);
    alert('保存失败：' + (e.message || e));
  }
}

let sensitiveCache = null;

function bindSensitive() {
  const scopeSel = document.getElementById('sensitiveWordScope');
  if (scopeSel) {
    scopeSel.addEventListener('change', () => {
      renderSensitiveWords();
    });
  }
  const addBtn = document.getElementById('sensitiveAddWordBtn');
  if (addBtn) {
    addBtn.addEventListener('click', openSensitiveAddWordModal);
  }
  const closeBtn = document.getElementById('sensitiveAddWordCloseBtn');
  if (closeBtn) {
    closeBtn.addEventListener('click', closeSensitiveAddWordModal);
  }
  const cancelBtn = document.getElementById('sensitiveAddWordCancelBtn');
  if (cancelBtn) {
    cancelBtn.addEventListener('click', closeSensitiveAddWordModal);
  }
  const confirmBtn = document.getElementById('sensitiveAddWordConfirmBtn');
  if (confirmBtn) {
    confirmBtn.addEventListener('click', handleSensitiveAddWord);
  }
  const modal = document.getElementById('sensitiveAddWordModal');
  if (modal) {
    modal.addEventListener('click', (e) => {
      if (e.target === modal) closeSensitiveAddWordModal();
    });
  }
  const saveCfgBtn = document.getElementById('sensitiveSaveConfigBtn');
  if (saveCfgBtn) {
    saveCfgBtn.addEventListener('click', saveSensitiveGroupConfig);
  }
  const listEl = document.getElementById('sensitiveWordsList');
  if (listEl) {
    listEl.addEventListener('click', async (e) => {
      const target = e.target instanceof Element ? e.target.closest('[data-action]') : null;
      if (!target || !currentGroup) return;
      const action = target.dataset.action;
      const word = target.dataset.word;
      const scope = target.dataset.scope;
      if (action === 'remove' && word) {
        if (!confirm(`确认删除敏感词「${word}」？`)) return;
        try {
          await apiPost('sensitive', { action: 'remove_word', word, scope, group_id: currentGroup });
          loadSensitiveData(currentGroup);
        } catch (err) {
          alert('删除失败：' + (err.message || err));
        }
      }
    });
  }
  const addWlUserBtn = document.getElementById('sensitiveAddWhitelistUserBtn');
  if (addWlUserBtn) {
    addWlUserBtn.addEventListener('click', () => addSensitiveListItem('whitelist', 'user'));
  }
  const addWlGroupBtn = document.getElementById('sensitiveAddWhitelistGroupBtn');
  if (addWlGroupBtn) {
    addWlGroupBtn.addEventListener('click', () => addSensitiveListItem('whitelist', 'group'));
  }
  const addBlUserBtn = document.getElementById('sensitiveAddBlacklistUserBtn');
  if (addBlUserBtn) {
    addBlUserBtn.addEventListener('click', () => addSensitiveListItem('blacklist', 'user'));
  }
  const addBlGroupBtn = document.getElementById('sensitiveAddBlacklistGroupBtn');
  if (addBlGroupBtn) {
    addBlGroupBtn.addEventListener('click', () => addSensitiveListItem('blacklist', 'group'));
  }
  ['sensitiveWhitelistUsers', 'sensitiveWhitelistGroups', 'sensitiveBlacklistUsers', 'sensitiveBlacklistGroups'].forEach(id => {
    const el = document.getElementById(id);
    if (el) {
      el.addEventListener('click', async (e) => {
        const target = e.target instanceof Element ? e.target.closest('[data-action]') : null;
        if (!target) return;
        const action = target.dataset.action;
        const listType = target.dataset.list;
        const itemType = target.dataset.type;
        const id = target.dataset.id;
        if (action === 'remove' && id) {
          if (!confirm(`确认删除？`)) return;
          try {
            await apiPost('sensitive', { action: `remove_${listType}`, type: itemType, id });
            loadSensitiveData(currentGroup);
          } catch (err) {
            alert('删除失败：' + (err.message || err));
          }
        }
      });
    }
  });
}

async function loadSensitiveData(groupId) {
  if (!groupId) return;
  try {
    const data = await apiGet('sensitive', { group_id: groupId });
    sensitiveCache = data;
    renderSensitive(data);
  } catch (e) {
    console.error('加载敏感词数据失败', e);
  }
}

function renderSensitive(data) {
  const status = data.status || {};
  const words = data.words || {};
  const violations = data.violations || {};

  const enabledEl = document.getElementById('sensitiveEnabled');
  if (enabledEl) enabledEl.textContent = status.enabled ? '开启' : '关闭';
  const globalEl = document.getElementById('sensitiveGlobalWords');
  if (globalEl) globalEl.textContent = words.global ? words.global.length : 0;
  const groupEl = document.getElementById('sensitiveGroupWords');
  if (groupEl) groupEl.textContent = words.group ? words.group.length : 0;
  const violEl = document.getElementById('sensitiveViolations');
  if (violEl) violEl.textContent = violations.total_violations || 0;

  renderSensitiveWords();
  renderSensitiveConfig(data.config || {});
  renderSensitiveWhitelist(data.whitelist || {});
  renderSensitiveBlacklist(data.blacklist || {});
  renderSensitiveViolations(violations);
}

function renderSensitiveWords() {
  const scopeSel = document.getElementById('sensitiveWordScope');
  const listEl = document.getElementById('sensitiveWordsList');
  if (!scopeSel || !listEl || !sensitiveCache) return;

  const scope = scopeSel.value;
  const words = sensitiveCache.words || {};
  const wordList = scope === 'global' ? (words.global || []) : (words.group || []);

  if (wordList.length === 0) {
    listEl.innerHTML = '<div class="empty-state">暂无敏感词</div>';
    return;
  }

  listEl.innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th style="width: 60px;">序号</th>
          <th>敏感词</th>
          <th style="width: 100px;">操作</th>
        </tr>
      </thead>
      <tbody>
        ${wordList.map((w, i) => `
          <tr>
            <td>${i + 1}</td>
            <td>${escapeHtml(w)}</td>
            <td>
              <button class="btn btn-sm btn-danger" data-action="remove" data-word="${escapeHtml(w)}" data-scope="${scope}">删除</button>
            </td>
          </tr>
        `).join('')}
      </tbody>
    </table>
  `;
}

function renderSensitiveConfig(config) {
  const setVal = (id, val, type) => {
    const el = document.getElementById(id);
    if (!el) return;
    if (type === 'bool') {
      el.checked = !!val;
    } else {
      el.value = val;
    }
  };
  setVal('sensitiveCfgEnabled', config.enabled, 'bool');
  setVal('sensitiveCfgRecall', config.enable_recall, 'bool');
  setVal('sensitiveCfgWarn', config.enable_warn, 'bool');
  setVal('sensitiveCfgNotify', config.enable_notify, 'bool');
  setVal('sensitiveCfgMute', config.enable_mute, 'bool');
  setVal('sensitiveCfgMute1st', config.mute_seconds_1st, 'num');
  setVal('sensitiveCfgMute2nd', config.mute_seconds_2nd, 'num');
  setVal('sensitiveCfgMute3rd', config.mute_seconds_3rd, 'num');
  setVal('sensitiveCfgWhitelist', config.whitelist_enabled, 'bool');
  setVal('sensitiveCfgBlacklist', config.blacklist_enabled, 'bool');
}

function renderSensitiveWhitelist(whitelist) {
  const renderTags = (containerId, items, listType, itemType) => {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!items || items.length === 0) {
      el.innerHTML = '<span class="muted">暂无</span>';
      return;
    }
    el.innerHTML = items.map(item => `
      <span class="tag tag-green">
        ${escapeHtml(item)}
        <button class="tag-close" data-action="remove" data-list="${listType}" data-type="${itemType}" data-id="${escapeHtml(item)}">&times;</button>
      </span>
    `).join('');
  };
  renderTags('sensitiveWhitelistUsers', whitelist.users || [], 'whitelist', 'user');
  renderTags('sensitiveWhitelistGroups', whitelist.groups || [], 'whitelist', 'group');
}

function renderSensitiveBlacklist(blacklist) {
  const renderTags = (containerId, items, listType, itemType) => {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!items || items.length === 0) {
      el.innerHTML = '<span class="muted">暂无</span>';
      return;
    }
    el.innerHTML = items.map(item => `
      <span class="tag tag-red">
        ${escapeHtml(item)}
        <button class="tag-close" data-action="remove" data-list="${listType}" data-type="${itemType}" data-id="${escapeHtml(item)}">&times;</button>
      </span>
    `).join('');
  };
  renderTags('sensitiveBlacklistUsers', blacklist.users || [], 'blacklist', 'user');
  renderTags('sensitiveBlacklistGroups', blacklist.groups || [], 'blacklist', 'group');
}

function renderSensitiveViolations(violations) {
  const tbody = document.getElementById('sensitiveViolationsBody');
  if (!tbody) return;
  const users = violations.users || [];
  if (users.length === 0) {
    tbody.innerHTML = '<tr><td colspan="4" class="loading">暂无违规记录</td></tr>';
    return;
  }
  tbody.innerHTML = users.map((u, idx) => `
    <tr>
      <td><span class="rank rank-${Math.min(idx + 1, 4)}">${idx + 1}</span></td>
      <td class="mono">${escapeHtml(u.user_id)}</td>
      <td><span class="badge badge-red">${u.count || 0} 次</span></td>
      <td class="muted">${formatTime(u.last_time)}</td>
    </tr>
  `).join('');
}

function openSensitiveAddWordModal() {
  const modal = document.getElementById('sensitiveAddWordModal');
  if (modal) modal.classList.add('show');
  const input = document.getElementById('sensitiveAddWordInput');
  if (input) {
    input.value = '';
    input.focus();
  }
}

function closeSensitiveAddWordModal() {
  const modal = document.getElementById('sensitiveAddWordModal');
  if (modal) modal.classList.remove('show');
}

async function handleSensitiveAddWord() {
  const input = document.getElementById('sensitiveAddWordInput');
  const scopeSel = document.getElementById('sensitiveWordScope');
  if (!input || !scopeSel || !currentGroup) return;

  const text = input.value.trim();
  if (!text) {
    alert('请输入敏感词');
    return;
  }
  const scope = scopeSel.value;
  const words = text.split('\n').map(w => w.trim()).filter(w => w);
  if (words.length === 0) {
    alert('请输入至少一个敏感词');
    return;
  }

  let successCount = 0;
  let failCount = 0;
  for (const word of words) {
    try {
      await apiPost('sensitive', { action: 'add_word', word, scope, group_id: currentGroup });
      successCount++;
    } catch (e) {
      failCount++;
    }
  }

  closeSensitiveAddWordModal();
  loadSensitiveData(currentGroup);
  if (failCount > 0) {
    alert(`成功添加 ${successCount} 个，失败 ${failCount} 个`);
  } else {
    alert(`成功添加 ${successCount} 个敏感词`);
  }
}

async function saveSensitiveGroupConfig() {
  if (!currentGroup) return;
  const getVal = (id, type) => {
    const el = document.getElementById(id);
    if (!el) return undefined;
    if (type === 'bool') return el.checked;
    return type === 'num' ? parseInt(el.value) || 0 : el.value;
  };
  const config = {
    enabled: getVal('sensitiveCfgEnabled', 'bool'),
    enable_recall: getVal('sensitiveCfgRecall', 'bool'),
    enable_warn: getVal('sensitiveCfgWarn', 'bool'),
    enable_notify: getVal('sensitiveCfgNotify', 'bool'),
    enable_mute: getVal('sensitiveCfgMute', 'bool'),
    mute_seconds_1st: getVal('sensitiveCfgMute1st', 'num'),
    mute_seconds_2nd: getVal('sensitiveCfgMute2nd', 'num'),
    mute_seconds_3rd: getVal('sensitiveCfgMute3rd', 'num'),
    whitelist_enabled: getVal('sensitiveCfgWhitelist', 'bool'),
    blacklist_enabled: getVal('sensitiveCfgBlacklist', 'bool'),
  };
  try {
    await apiPost('sensitive', { action: 'set_config', config, group_id: currentGroup });
    alert('保存成功');
    loadSensitiveData(currentGroup);
  } catch (e) {
    alert('保存失败：' + (e.message || e));
  }
}

async function addSensitiveListItem(listType, itemType) {
  const inputId = listType === 'whitelist'
    ? `sensitiveWhitelist${itemType === 'user' ? 'User' : 'Group'}Input`
    : `sensitiveBlacklist${itemType === 'user' ? 'User' : 'Group'}Input`;
  const input = document.getElementById(inputId);
  if (!input) return;
  const value = input.value.trim();
  if (!value) {
    alert('请输入ID');
    return;
  }
  try {
    await apiPost('sensitive', { action: `add_${listType}`, type: itemType, id: value });
    input.value = '';
    loadSensitiveData(currentGroup);
  } catch (e) {
    alert('添加失败：' + (e.message || e));
  }
}

let _chartsUIBound = false;
let _chartsState = { type: 'checkin_trend', days: 30, data: null, hoverIndex: -1 };

function bindChartsUI() {
  if (_chartsUIBound) return;
  _chartsUIBound = true;

  document.querySelectorAll('.trend-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      const type = tab.dataset.chart;
      if (!type) return;
      _chartsState.type = type;
      document.querySelectorAll('.trend-tab').forEach(t => t.classList.toggle('active', t === tab));
      loadCharts();
    });
  });

  document.querySelectorAll('.range-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const days = parseInt(btn.dataset.days, 10) || 7;
      _chartsState.days = days;
      document.querySelectorAll('.range-btn').forEach(b => b.classList.toggle('active', b === btn));
      loadCharts();
    });
  });

  const canvas = document.getElementById('trendCanvas');
  if (canvas) {
    const moveHandler = (e) => {
      const data = _chartsState.data;
      if (!data || !data.series || !data.series.length) return;
      const rect = canvas.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;
      const info = renderLineChart('trendCanvas', data, {
        hoverX: x,
        hoverY: y,
        groupLabels: data.dates || [],
      });
      _chartsState.hoverIndex = info ? info.index : -1;
      showChartTooltip(canvas, data, info, rect);
    };
    const leaveHandler = () => {
      const data = _chartsState.data;
      if (data) {
        renderLineChart('trendCanvas', data, { hoverX: -1, hoverY: -1 });
      }
      hideChartTooltip();
      _chartsState.hoverIndex = -1;
    };
    canvas.addEventListener('mousemove', moveHandler);
    canvas.addEventListener('mouseleave', leaveHandler);
    window.addEventListener('resize', () => {
      if (_chartsState.data) {
        renderLineChart('trendCanvas', _chartsState.data, { hoverX: -1, hoverY: -1 });
      }
    });
  }
}

function showChartTooltip(canvas, data, info, rect) {
  const tooltip = document.getElementById('chartTooltip');
  if (!tooltip || !info) return;
  const dateLabel = data.dates && data.dates[info.index] ? data.dates[info.index] : '';
  const lines = data.series.map(s => {
    const val = s.data[info.index];
    return `<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${s.color};margin-right:6px;"></span>${s.name}: ${val ?? 0}`;
  }).join('<br>');
  tooltip.innerHTML = `<div style="font-weight:600;margin-bottom:4px;">${dateLabel}</div>${lines}`;
  tooltip.style.left = `${info.x}px`;
  tooltip.style.top = `${info.y}px`;
  tooltip.style.display = 'block';
}

function hideChartTooltip() {
  const tooltip = document.getElementById('chartTooltip');
  if (tooltip) tooltip.style.display = 'none';
}

async function loadCharts() {
  const canvas = document.getElementById('trendCanvas');
  const titleEl = document.getElementById('chartTitle');
  const legendEl = document.getElementById('chartLegend');
  if (!canvas) return;

  const titles = {
    checkin_trend: '打卡趋势',
    user_growth: '用户增长',
    feature_usage: '功能使用',
  };
  if (titleEl) titleEl.textContent = titles[_chartsState.type] || '数据趋势';

  try {
    const params = {
      type: _chartsState.type,
      days: String(_chartsState.days),
    };
    if (currentGroup) params.group_id = currentGroup;
    const data = await apiGet('data-charts', params);
    if (!data || !data.series || !data.series.length) {
      _chartsState.data = null;
      const ctx = canvas.getContext('2d');
      const dpr = window.devicePixelRatio || 1;
      const w = canvas.clientWidth, h = canvas.clientHeight;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.scale(dpr, dpr);
      ctx.clearRect(0, 0, w, h);
      ctx.fillStyle = 'var(--text-muted)';
      ctx.font = '14px system-ui,-apple-system,sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('暂无数据', w / 2, h / 2);
      if (legendEl) legendEl.innerHTML = '';
      return;
    }

    const palette = ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#ec4899'];
    data.series = data.series.map((s, idx) => ({ ...s, color: palette[idx % palette.length] }));
    _chartsState.data = data;

    if (legendEl) {
      legendEl.innerHTML = data.series.map(s => `
        <span class="legend-item">
          <span class="legend-line" style="background:${s.color};"></span>
          ${s.name}
        </span>
      `).join('');
    }

    renderLineChart('trendCanvas', data, { hoverX: -1, hoverY: -1 });
  } catch (e) {
    console.error('加载图表数据失败:', e);
  }
}

function renderLineChart(canvasId, data, options = {}) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || !data || !data.series || !data.series.length) return null;

  const dpr = window.devicePixelRatio || 1;
  const cssWidth = canvas.clientWidth || 600;
  const cssHeight = canvas.clientHeight || 320;

  if (canvas.width !== cssWidth * dpr || canvas.height !== cssHeight * dpr) {
    canvas.width = cssWidth * dpr;
    canvas.height = cssHeight * dpr;
  }

  const ctx = canvas.getContext('2d');
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, cssWidth, cssHeight);

  const padding = { top: 20, right: 16, bottom: 36, left: 44 };
  const plotW = cssWidth - padding.left - padding.right;
  const plotH = cssHeight - padding.top - padding.bottom;

  const allValues = [];
  data.series.forEach(s => {
    (s.data || []).forEach(v => { if (v != null) allValues.push(v); });
  });
  const maxVal = allValues.length ? Math.max(...allValues) : 0;
  const niceMax = maxVal === 0 ? 10 : Math.ceil(maxVal * 1.15);

  const pointCount = (data.series[0] && data.series[0].data && data.series[0].data.length) || 0;
  if (pointCount === 0) return null;

  const xStep = pointCount > 1 ? plotW / (pointCount - 1) : 0;
  const getX = i => padding.left + (pointCount > 1 ? i * xStep : plotW / 2);
  const getY = v => padding.top + plotH - (v / niceMax) * plotH;

  ctx.strokeStyle = getCss('--border', '#e5e7eb');
  ctx.lineWidth = 1;
  ctx.font = '11px system-ui,-apple-system,sans-serif';
  ctx.fillStyle = getCss('--text-muted', '#64748b');
  ctx.textAlign = 'right';
  ctx.textBaseline = 'middle';

  const gridLines = 4;
  for (let i = 0; i <= gridLines; i++) {
    const y = padding.top + (plotH * i) / gridLines;
    ctx.beginPath();
    ctx.moveTo(padding.left, y);
    ctx.lineTo(padding.left + plotW, y);
    ctx.stroke();
    const val = Math.round(niceMax - (niceMax * i) / gridLines);
    ctx.fillText(String(val), padding.left - 6, y);
  }

  const dateLabels = data.dates || [];
  const maxLabelCount = Math.min(pointCount, 8);
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  for (let i = 0; i < pointCount; i++) {
    const step = pointCount > maxLabelCount ? Math.ceil(pointCount / maxLabelCount) : 1;
    if (i % step !== 0 && i !== pointCount - 1) continue;
    const label = dateLabels[i] ? dateLabels[i].slice(5) : '';
    ctx.fillText(label, getX(i), padding.top + plotH + 6);
  }

  data.series.forEach(series => {
    const pts = [];
    for (let i = 0; i < pointCount; i++) {
      const v = series.data[i];
      if (v == null) continue;
      pts.push({ x: getX(i), y: getY(v), v, i });
    }
    if (pts.length < 2) {
      pts.forEach(p => {
        ctx.beginPath();
        ctx.arc(p.x, p.y, 3, 0, Math.PI * 2);
        ctx.fillStyle = series.color;
        ctx.fill();
      });
      return;
    }

    ctx.beginPath();
    ctx.moveTo(pts[0].x, pts[0].y);
    for (let i = 1; i < pts.length; i++) {
      ctx.lineTo(pts[i].x, pts[i].y);
    }
    ctx.strokeStyle = series.color;
    ctx.lineWidth = 2;
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(pts[0].x, padding.top + plotH);
    pts.forEach(p => ctx.lineTo(p.x, p.y));
    ctx.lineTo(pts[pts.length - 1].x, padding.top + plotH);
    ctx.closePath();
    const gradient = ctx.createLinearGradient(0, padding.top, 0, padding.top + plotH);
    gradient.addColorStop(0, hexToRgba(series.color, 0.25));
    gradient.addColorStop(1, hexToRgba(series.color, 0.02));
    ctx.fillStyle = gradient;
    ctx.fill();

    pts.forEach(p => {
      ctx.beginPath();
      ctx.arc(p.x, p.y, 3, 0, Math.PI * 2);
      ctx.fillStyle = series.color;
      ctx.fill();
    });
  });

  const { hoverX, hoverY } = options;
  if (hoverX != null && hoverX >= padding.left && hoverX <= padding.left + plotW && pointCount > 0) {
    const relX = hoverX - padding.left;
    const idx = Math.max(0, Math.min(pointCount - 1, Math.round(relX / (xStep || 1))));
    const x = getX(idx);
    ctx.save();
    ctx.strokeStyle = getCss('--text-muted', '#64748b');
    ctx.setLineDash([4, 4]);
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x, padding.top);
    ctx.lineTo(x, padding.top + plotH);
    ctx.stroke();
    ctx.restore();

    const yValues = data.series.map(s => s.data[idx]).filter(v => v != null);
    const yValue = yValues.length ? yValues.reduce((a, b) => a + b, 0) / yValues.length : padding.top;
    ctx.setLineDash([]);
    return {
      index: idx,
      x: x,
      y: getY(yValue || 0),
    };
  }

  return null;
}

function getCss(name, fallback) {
  try {
    const val = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return val || fallback;
  } catch (e) {
    return fallback;
  }
}

function hexToRgba(hex, alpha) {
  if (!hex || !hex.startsWith('#')) return `rgba(59,130,246,${alpha})`;
  let h = hex.slice(1);
  if (h.length === 3) h = h.split('').map(c => c + c).join('');
  const r = parseInt(h.slice(0, 2), 16);
  const g = parseInt(h.slice(2, 4), 16);
  const b = parseInt(h.slice(4, 6), 16);
  return `rgba(${r},${g},${b},${alpha})`;
}

init().catch(e => console.error('初始化失败:', e));
