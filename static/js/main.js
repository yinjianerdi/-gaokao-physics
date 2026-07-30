/* ============================================
   高中物理好题分享网站 — 主JavaScript
   ============================================ */

// ==================== 主题切换 ====================
function initTheme() {
  const saved = localStorage.getItem('theme') || 'light';
  document.documentElement.setAttribute('data-theme', saved);
  updateThemeIcon(saved);
}

function toggleTheme() {
  const current = document.documentElement.getAttribute('data-theme');
  const next = current === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  localStorage.setItem('theme', next);
  updateThemeIcon(next);
}

function updateThemeIcon(theme) {
  const icons = document.querySelectorAll('.theme-toggle .material-icons');
  icons.forEach(icon => {
    icon.textContent = theme === 'dark' ? 'light_mode' : 'dark_mode';
  });
}

// ==================== 导航菜单切换 ====================
function initNav() {
  const toggle = document.getElementById('navToggle');
  const menu = document.getElementById('navMenu');
  if (toggle && menu) {
    toggle.addEventListener('click', () => {
      menu.classList.toggle('open');
    });
    document.addEventListener('click', (e) => {
      if (!toggle.contains(e.target) && !menu.contains(e.target)) {
        menu.classList.remove('open');
      }
    });
  }
}

// 用户菜单已由 base.html 内联 onclick 处理

// ==================== 回到顶部 ====================
function initBackToTop() {
  const btn = document.getElementById('backToTop');
  if (!btn) return;
  window.addEventListener('scroll', () => {
    btn.classList.toggle('visible', window.scrollY > 400);
  });
  btn.addEventListener('click', () => {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });
}

// ==================== Flash消息自动关闭 ====================
function initFlash() {
  document.querySelectorAll('.flash-message').forEach(el => {
    setTimeout(() => {
      el.style.opacity = '0';
      el.style.transform = 'translateX(100%)';
      setTimeout(() => el.remove(), 300);
    }, 4000);
  });
}

// ==================== 答案折叠 ====================
function initAnswerToggle() {
  document.querySelectorAll('.answer-toggle').forEach(toggle => {
    toggle.addEventListener('click', () => {
      const body = toggle.nextElementSibling;
      const arrow = toggle.querySelector('.arrow');
      if (body.style.display === 'none' || !body.style.display) {
        body.style.display = 'block';
        if (arrow) arrow.textContent = 'expand_less';
      } else {
        body.style.display = 'none';
        if (arrow) arrow.textContent = 'expand_more';
      }
    });
  });
}

// ==================== 一键复制题干 ====================
function copyQuestionText() {
  const content = document.querySelector('.content-text');
  if (!content) return;
  const text = content.textContent;
  navigator.clipboard.writeText(text).then(() => {
    const btn = document.querySelector('.copy-btn');
    if (btn) {
      const orig = btn.innerHTML;
      btn.innerHTML = '<span class="material-icons">check</span> 已复制';
      setTimeout(() => btn.innerHTML = orig, 2000);
    }
  }).catch(() => {
    // fallback
    const ta = document.createElement('textarea');
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    document.body.removeChild(ta);
  });
}

// ==================== 收藏功能 ====================
function toggleFavorite(questionId, btn) {
  fetch('/api/favorite/' + questionId + '/toggle', { method: 'POST' })
    .then(r => r.json())
    .then(data => {
      if (data.success) {
        btn.classList.toggle('favorited');
        const icon = btn.querySelector('.material-icons');
        icon.textContent = data.favorited ? 'favorite' : 'favorite_border';
      } else if (data.redirect) {
        window.location.href = data.redirect;
      }
    })
    .catch(() => {});
}

// ==================== 搜索功能 ====================
function initSearch() {
  const input = document.getElementById('searchInput');
  const results = document.getElementById('searchResults');
  if (!input || !results) return;

  let timer = null;
  input.addEventListener('input', () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (q.length < 1) {
      results.classList.remove('show');
      results.innerHTML = '';
      return;
    }
    timer = setTimeout(() => {
      fetch('/api/search?q=' + encodeURIComponent(q))
        .then(r => r.json())
        .then(data => {
          if (data.results && data.results.length > 0) {
            results.innerHTML = data.results.map(item =>
              `<a href="/question/${item.id}" class="search-result-item">
                <span class="search-result-title">${item.title}</span>
                <span class="search-result-meta">${item.category_name}</span>
              </a>`
            ).join('');
            results.classList.add('show');
          } else {
            results.innerHTML = '<div class="search-result-item" style="justify-content:center;color:var(--text-muted)">未找到相关题目</div>';
            results.classList.add('show');
          }
        });
    }, 300);
  });

  document.addEventListener('click', (e) => {
    if (!input.contains(e.target) && !results.contains(e.target)) {
      results.classList.remove('show');
    }
  });
}

// ==================== 初始化KaTeX渲染 ====================
function renderMath() {
  if (typeof katex !== 'undefined') {
    document.querySelectorAll('.content-text, .answer-text, .solution-text, .option-item, .qli-preview')
      .forEach(el => {
        renderMathInElement(el, {
          delimiters: [
            { left: '$$', right: '$$', display: true },
            { left: '$', right: '$', display: false },
            { left: '\\(', right: '\\)', display: false },
            { left: '\\[', right: '\\]', display: true }
          ],
          throwOnError: false
        });
      });
  }
}

// ==================== DOM Ready ====================
document.addEventListener('DOMContentLoaded', () => {
  initTheme();
  initNav();
  initBackToTop();
  initFlash();
  initAnswerToggle();
  initSearch();
  renderMath();
});

// 对于动态加载的内容，重新渲染公式
document.addEventListener('click', () => {
  setTimeout(renderMath, 100);
});
