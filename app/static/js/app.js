// Naver News Viewer - Frontend Logic

const API = {
    articles: '/api/articles',
    search: '/api/search',
    crawlTrigger: '/api/crawl/trigger',
    crawlStatus: '/api/crawl/status',
};

// State
let state = {
    page: 1,
    total: 0,
    category: '',
    searchQuery: '',
    isSearchMode: false,
};

// DOM elements
const $ = (sel) => document.querySelector(sel);
const searchInput = $('#searchInput');
const searchBtn = $('#searchBtn');
const clearBtn = $('#clearBtn');
const categoryFilter = $('#categoryFilter');
const crawlBtn = $('#crawlBtn');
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
            mode: 'fulltext',
        });
        url = `${API.search}?${params}`;
    } else {
        const params = new URLSearchParams({
            page: state.page,
            sort: 'newest',
        });
        if (state.category) params.set('category', state.category);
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

    // Thumbnail
    const thumbWrap = $('#articleThumbnail');
    if (article.thumbnail_path) {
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

    // Images
    const gallery = $('#articleImages');
    if (article.images && article.images.length > 1) {
        gallery.innerHTML = article.images
            .filter(img => img.local_path)
            .map(img => `<img src="${img.local_path}" alt="${img.caption || ''}" loading="lazy">`)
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
    }
    if (state.category) {
        parts.push(`category=${encodeURIComponent(state.category)}`);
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
    if (params.has('category')) {
        state.category = params.get('category');
        categoryFilter.value = state.category;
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
        crawlBtn.textContent = '크롤링 실행';
    }
}

async function pollCrawlStatus() {
    const check = async () => {
        try {
            const resp = await fetch(API.crawlStatus);
            const data = await resp.json();
            if (!data.running) {
                crawlBtn.disabled = false;
                crawlBtn.textContent = '크롤링 실행';
                if (data.last_result) {
                    const r = data.last_result;
                    showToast(`크롤링 완료: ${r.stored_count || 0}건 저장, ${r.error_count || 0}건 오류`);
                }
                // Refresh articles
                fetchArticles();
                return;
            }
            setTimeout(check, 5000);
        } catch {
            crawlBtn.disabled = false;
            crawlBtn.textContent = '크롤링 실행';
        }
    };
    setTimeout(check, 5000);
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

searchInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') doSearch();
    if (e.key === 'Escape') {
        searchInput.blur();
        if (state.isSearchMode) clearSearch();
    }
});

categoryFilter.addEventListener('change', () => {
    state.category = categoryFilter.value;
    state.page = 1;
    if (state.isSearchMode) clearSearch();
    else fetchArticles();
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
loadFromHash();
fetchArticles();
