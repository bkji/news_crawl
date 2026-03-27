// Naver News Viewer - Frontend Logic

const API = {
    articles: '/api/articles',
    articleDates: '/api/articles/dates',
    search: '/api/search',
    crawlTrigger: '/api/crawl/trigger',
    crawlStatus: '/api/crawl/status',
    summarize: '/api/crawl/summarize',
    embed: '/api/crawl/embed',
    clearCache: '/api/crawl/clear-cache',
};

// State
let state = {
    page: 1,
    total: 0,
    category: '',
    dateFilter: '',
    searchQuery: '',
    searchMode: 'fulltext',
    isSearchMode: false,
};

// DOM elements
const $ = (sel) => document.querySelector(sel);
const searchInput = $('#searchInput');
const searchModeSelect = $('#searchMode');
const searchBtn = $('#searchBtn');
const clearBtn = $('#clearBtn');
const dateFilter = $('#dateFilter');
const categoryFilter = $('#categoryFilter');
const crawlBtn = $('#crawlBtn');
const summarizeBtn = $('#summarizeBtn');
const embedBtn = $('#embedBtn');
const taskTarget = $('#taskTarget');
const clearCacheBtn = $('#clearCacheBtn');
const prevBtn = $('#prevBtn');
const nextBtn = $('#nextBtn');
const currentPageEl = $('#currentPage');
const totalPagesEl = $('#totalPages');
const loadingEl = $('#loading');
const emptyEl = $('#empty');
const articleEl = $('#articleContent');
const toast = $('#crawlToast');

// --- Fetch & Render ---

async function fetchArticles() {
    showLoading();

    let url;
    if (state.isSearchMode && state.searchQuery) {
        const params = new URLSearchParams({
            q: state.searchQuery,
            page: state.page,
            mode: state.searchMode,
        });
        url = `${API.search}?${params}`;
    } else {
        const params = new URLSearchParams({
            page: state.page,
            sort: 'newest',
        });
        if (state.category) params.set('category', state.category);
        if (state.dateFilter) params.set('date', state.dateFilter);
        url = `${API.articles}?${params}`;
    }

    try {
        const resp = await fetch(url);
        const data = await resp.json();

        if (state.isSearchMode) {
            // Search response
            state.total = data.total;
            if (data.articles && data.articles.length > 0) {
                renderArticle(data.articles[0]);
            } else {
                showEmpty();
            }
        } else {
            // Article list response
            state.total = data.total;
            if (data.article) {
                renderArticle(data.article);
            } else {
                showEmpty();
            }
        }

        updateNav();
        updateHash();
    } catch (err) {
        console.error('Fetch error:', err);
        showEmpty();
    }
}

function renderArticle(article) {
    loadingEl.style.display = 'none';
    emptyEl.style.display = 'none';
    articleEl.style.display = 'block';

    $('#articleTitle').textContent = article.title;
    $('#articleSource').textContent = article.source || '';
    $('#articleAuthor').textContent = article.author || '';
    $('#articleDate').textContent = formatDate(article.published_at);
    $('#articleLink').href = article.naver_url;

    // Category badge
    const badge = $('#articleCategory');
    badge.textContent = article.category || '';
    badge.setAttribute('data-cat', article.category || '');

    // Status badges
    const sumBadge = $('#statusSummary');
    sumBadge.textContent = article.summary ? '요약O' : '요약X';
    sumBadge.className = `status-badge ${article.summary ? 'done' : 'pending'}`;

    const embBadge = $('#statusEmbed');
    embBadge.textContent = article.is_embedded ? '임베딩O' : '임베딩X';
    embBadge.className = `status-badge ${article.is_embedded ? 'done' : 'pending'}`;

    // Thumbnail: DB 이미지 우선, fallback으로 local_path
    const thumbWrap = $('#articleThumbnail');
    const firstImg = article.images && article.images.length > 0 ? article.images[0] : null;
    if (firstImg && (firstImg.has_image_data || firstImg.local_path)) {
        const thumbSrc = firstImg.has_image_data ? `/api/images/${firstImg.id}` : firstImg.local_path;
        thumbWrap.innerHTML = `<img src="${thumbSrc}" alt="thumbnail" loading="lazy">`;
    } else if (article.thumbnail_path) {
        thumbWrap.innerHTML = `<img src="${article.thumbnail_path}" alt="thumbnail" loading="lazy">`;
    } else {
        thumbWrap.innerHTML = '';
    }

    // Body (plain text)
    $('#articleBody').textContent = article.content || '';

    // Summary
    const summaryBox = $('#articleSummary');
    if (article.summary) {
        summaryBox.style.display = 'block';
        $('#summaryText').textContent = article.summary;
    } else {
        summaryBox.style.display = 'none';
    }

    // Images: DB 이미지 우선, fallback으로 local_path
    const gallery = $('#articleImages');
    if (article.images && article.images.length > 1) {
        gallery.innerHTML = article.images
            .filter(img => img.has_image_data || img.local_path)
            .map(img => {
                const src = img.has_image_data ? `/api/images/${img.id}` : img.local_path;
                return `<img src="${src}" alt="${img.caption || ''}" loading="lazy">`;
            })
            .join('');
    } else {
        gallery.innerHTML = '';
    }
}

function showLoading() {
    loadingEl.style.display = 'flex';
    emptyEl.style.display = 'none';
    articleEl.style.display = 'none';
}

function showEmpty() {
    loadingEl.style.display = 'none';
    emptyEl.style.display = 'flex';
    articleEl.style.display = 'none';
    updateNav();
}

function updateNav() {
    currentPageEl.textContent = state.total > 0 ? state.page : 0;
    totalPagesEl.textContent = state.total;
    prevBtn.disabled = state.page <= 1;
    nextBtn.disabled = state.page >= state.total;
}

function formatDate(isoStr) {
    if (!isoStr) return '';
    const d = new Date(isoStr);
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    const h = String(d.getHours()).padStart(2, '0');
    const min = String(d.getMinutes()).padStart(2, '0');
    return `${y}.${m}.${day} ${h}:${min}`;
}

// --- Navigation ---

function goPage(page) {
    if (page < 1 || page > state.total) return;
    state.page = page;
    fetchArticles();
}

function goPrev() { goPage(state.page - 1); }
function goNext() { goPage(state.page + 1); }

// --- Search ---

function doSearch() {
    const q = searchInput.value.trim();
    if (!q) return;
    state.searchQuery = q;
    state.searchMode = searchModeSelect.value;
    state.isSearchMode = true;
    state.page = 1;
    clearBtn.style.display = 'inline-block';
    fetchArticles();
}

function clearSearch() {
    searchInput.value = '';
    state.searchQuery = '';
    state.isSearchMode = false;
    state.page = 1;
    clearBtn.style.display = 'none';
    fetchArticles();
}

// --- Hash State ---

function updateHash() {
    const parts = [];
    if (state.isSearchMode && state.searchQuery) {
        parts.push(`search=${encodeURIComponent(state.searchQuery)}`);
        parts.push(`mode=${state.searchMode}`);
    }
    if (state.category) {
        parts.push(`category=${encodeURIComponent(state.category)}`);
    }
    if (state.dateFilter) {
        parts.push(`date=${state.dateFilter}`);
    }
    parts.push(`page=${state.page}`);
    window.location.hash = parts.join('&');
}

function loadFromHash() {
    const hash = window.location.hash.slice(1);
    if (!hash) return;
    const params = new URLSearchParams(hash);

    if (params.has('search')) {
        state.searchQuery = params.get('search');
        state.isSearchMode = true;
        searchInput.value = state.searchQuery;
        clearBtn.style.display = 'inline-block';
    }
    if (params.has('mode')) {
        state.searchMode = params.get('mode');
        searchModeSelect.value = state.searchMode;
    }
    if (params.has('category')) {
        state.category = params.get('category');
        categoryFilter.value = state.category;
    }
    if (params.has('date')) {
        state.dateFilter = params.get('date');
        dateFilter.value = state.dateFilter;
    }
    if (params.has('page')) {
        state.page = parseInt(params.get('page')) || 1;
    }
}

// --- Crawl ---

async function triggerCrawl() {
    crawlBtn.disabled = true;
    crawlBtn.textContent = '크롤링 중...';
    showToast('크롤링을 시작합니다...');

    try {
        const resp = await fetch(API.crawlTrigger, { method: 'POST' });
        const data = await resp.json();
        showToast(data.message);
        pollCrawlStatus();
    } catch (err) {
        showToast('크롤링 요청 실패');
        crawlBtn.disabled = false;
        crawlBtn.textContent = '크롤링';
    }
}

async function triggerTask(apiUrl, btn, label) {
    const target = taskTarget.value;
    btn.disabled = true;
    btn.textContent = `${label} 중...`;
    showToast(`${label} (${target === 'all' ? '전체' : '실패분'}) 시작...`);

    try {
        const resp = await fetch(`${apiUrl}?target=${target}`, { method: 'POST' });
        const data = await resp.json();
        showToast(data.message);
        pollTaskStatus(btn, label);
    } catch (err) {
        showToast(`${label} 요청 실패`);
        btn.disabled = false;
        btn.textContent = label;
    }
}

async function pollCrawlStatus() {
    const check = async () => {
        try {
            const resp = await fetch(API.crawlStatus);
            const data = await resp.json();
            if (!data.running) {
                crawlBtn.disabled = false;
                crawlBtn.textContent = '크롤링';
                if (data.last_result) {
                    const r = data.last_result;
                    showToast(`크롤링 완료: ${r.stored_count || 0}건 저장, ${r.error_count || 0}건 오류`);
                }
                fetchArticles();
                return;
            }
            setTimeout(check, 5000);
        } catch {
            crawlBtn.disabled = false;
            crawlBtn.textContent = '크롤링';
        }
    };
    setTimeout(check, 5000);
}

async function pollTaskStatus(btn, label) {
    const check = async () => {
        try {
            const resp = await fetch(API.crawlStatus);
            const data = await resp.json();
            const ts = data.task_status;
            if (!ts || !ts.running) {
                btn.disabled = false;
                btn.textContent = label;
                if (ts && ts.last_result) {
                    const r = ts.last_result;
                    showToast(`${label} 완료: ${r.success}건 성공, ${r.errors}건 실패`);
                }
                fetchArticles();
                return;
            }
            setTimeout(check, 3000);
        } catch {
            btn.disabled = false;
            btn.textContent = label;
        }
    };
    setTimeout(check, 3000);
}

function showToast(msg) {
    toast.textContent = msg;
    toast.style.display = 'block';
    setTimeout(() => { toast.style.display = 'none'; }, 4000);
}

// --- Event Listeners ---

prevBtn.addEventListener('click', goPrev);
nextBtn.addEventListener('click', goNext);
searchBtn.addEventListener('click', doSearch);
clearBtn.addEventListener('click', clearSearch);
crawlBtn.addEventListener('click', triggerCrawl);
summarizeBtn.addEventListener('click', () => triggerTask(API.summarize, summarizeBtn, 'AI 요약'));
embedBtn.addEventListener('click', () => triggerTask(API.embed, embedBtn, '임베딩'));
searchModeSelect.addEventListener('change', () => {
    state.searchMode = searchModeSelect.value;
    if (state.isSearchMode) doSearch();
});

searchInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') doSearch();
    if (e.key === 'Escape') {
        searchInput.blur();
        if (state.isSearchMode) clearSearch();
    }
});

dateFilter.addEventListener('change', () => {
    state.dateFilter = dateFilter.value;
    state.page = 1;
    if (state.isSearchMode) clearSearch();
    else fetchArticles();
});

categoryFilter.addEventListener('change', () => {
    state.category = categoryFilter.value;
    state.page = 1;
    if (state.isSearchMode) clearSearch();
    else fetchArticles();
});

clearCacheBtn.addEventListener('click', async () => {
    if (!confirm('파일시스템 이미지 캐시를 삭제하시겠습니까?\n(DB에 저장된 이미지는 유지됩니다)')) return;
    clearCacheBtn.disabled = true;
    try {
        const resp = await fetch(API.clearCache, { method: 'POST' });
        const data = await resp.json();
        showToast(data.message);
    } catch (err) {
        showToast('캐시 삭제 실패');
    }
    clearCacheBtn.disabled = false;
});

// Keyboard navigation
document.addEventListener('keydown', (e) => {
    // Skip if typing in input
    if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;

    switch (e.key) {
        case 'ArrowLeft':
        case 'a':
        case 'A':
            e.preventDefault();
            goPrev();
            break;
        case 'ArrowRight':
        case 'd':
        case 'D':
            e.preventDefault();
            goNext();
            break;
        case '/':
            e.preventDefault();
            searchInput.focus();
            break;
        case 'Escape':
            searchInput.blur();
            break;
    }
});

// Ctrl+K for search
document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault();
        searchInput.focus();
    }
});

// Hash change
window.addEventListener('hashchange', () => {
    loadFromHash();
    fetchArticles();
});

// --- Init ---

async function loadDates() {
    try {
        const resp = await fetch(API.articleDates);
        const data = await resp.json();
        for (const d of data.dates) {
            const opt = document.createElement('option');
            opt.value = d;
            opt.textContent = d;
            dateFilter.appendChild(opt);
        }
        // hash에서 날짜가 설정되었으면 복원
        if (state.dateFilter) dateFilter.value = state.dateFilter;
    } catch (err) {
        console.error('Failed to load dates:', err);
    }
}

loadFromHash();
loadDates();
fetchArticles();
