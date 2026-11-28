// E-Hentai online search, detail preview, and download manager composable
(function() {
const { ref, reactive, computed } = Vue;

function useEHentai({ openComic, refreshBookshelves, showSettingsModal, t }) {
  const ehQuery = ref('');
  const ehResults = ref([]);
  const ehTotalText = ref('');
  const ehNextGid = ref(null);
  const ehPrevGid = ref(null);
  const ehSearching = ref(false);
  const ehError = ref('');
  const ehHasSearched = ref(false);
  const ehExcludedCats = ref(new Set());
  const ehMinRating = ref(0);
  const ehSelectedTags = ref([]); // [{ namespace, key, excluded }]
  const ehSearchNamespace = ref('');
  const ehTagSuggestions = ref([]);
  const ehSuggestLoading = ref(false);
  const ehShowSuggestions = ref(false);

  const ehNamespaceOptions = [
    { value: '', labelKey: 'ehNsAll' },
    { value: 'artist', labelKey: 'ehNsArtist' },
    { value: 'group', labelKey: 'ehNsGroup' },
    { value: 'parody', labelKey: 'ehNsParody' },
    { value: 'character', labelKey: 'ehNsCharacter' },
    { value: 'female', labelKey: 'ehNsFemale' },
    { value: 'male', labelKey: 'ehNsMale' },
    { value: 'language', labelKey: 'ehNsLanguage' },
    { value: 'uploader', labelKey: 'ehNsUploader' },
    { value: 'other', labelKey: 'ehNsOther' }
  ];

  let suggestTimer = null;
  let blurSuggestTimer = null;

  const ehSelectedGallery = ref(null);
  const ehDetailLoading = ref(false);
  const ehShowDetailModal = ref(false);
  const ehShowDownloadsModal = ref(false);

  const ehDownloads = ref([]);
  const ehConfig = reactive({
    proxy_url: '',
    download_dir: '',
    bookshelf_name: 'E-Hentai',
    download_format: 'folder',
    concurrency: 2,
    effective_download_dir: ''
  });
  const ehTestingProxy = ref(false);
  const ehProxyTestResult = ref(null);
  const ehSavingConfig = ref(false);
  const ehConfigMsg = ref('');

  let pollTimer = null;
  let lastCompletedIds = new Set();

  const ehCategoryList = [
    { key: 'doujinshi', label: 'Doujinshi' },
    { key: 'manga', label: 'Manga' },
    { key: 'artistcg', label: 'Artist CG' },
    { key: 'gamecg', label: 'Game CG' },
    { key: 'western', label: 'Western' },
    { key: 'non-h', label: 'Non-H' },
    { key: 'imageset', label: 'Image Set' },
    { key: 'cosplay', label: 'Cosplay' },
    { key: 'asianporn', label: 'Asian Porn' },
    { key: 'misc', label: 'Misc' }
  ];

  const ehDownloadMap = computed(() => {
    const map = {};
    for (const task of ehDownloads.value) {
      map[task.gid] = task;
    }
    return map;
  });

  const ehActiveDownloadCount = computed(() => {
    return ehDownloads.value.filter(t => t.status === 'queued' || t.status === 'downloading').length;
  });

  const loadEHConfig = async () => {
    try {
      const cfg = await window.API.getEHConfig();
      if (cfg && typeof cfg === 'object') {
        ehConfig.proxy_url = cfg.proxy_url || '';
        ehConfig.download_dir = cfg.download_dir || '';
        ehConfig.bookshelf_name = cfg.bookshelf_name || 'E-Hentai';
        ehConfig.download_format = cfg.download_format || 'folder';
        ehConfig.concurrency = cfg.concurrency || 2;
        ehConfig.effective_download_dir = cfg.effective_download_dir || '';
      }
    } catch (e) {
      console.warn('Failed to load E-Hentai config:', e);
    }
  };

  const handleSaveEHConfig = async () => {
    ehSavingConfig.value = true;
    ehConfigMsg.value = '';
    try {
      const res = await window.API.saveEHConfig({
        proxy_url: ehConfig.proxy_url,
        download_dir: ehConfig.download_dir,
        bookshelf_name: ehConfig.bookshelf_name,
        download_format: ehConfig.download_format,
        concurrency: Number(ehConfig.concurrency) || 2
      });
      if (res && res.config) {
        ehConfig.effective_download_dir = res.config.effective_download_dir || ehConfig.effective_download_dir;
      }
      ehConfigMsg.value = t('ehConfigSaved');
      setTimeout(() => { ehConfigMsg.value = ''; }, 3000);
    } catch (e) {
      ehConfigMsg.value = (e && e.message) || '保存失败';
    } finally {
      ehSavingConfig.value = false;
    }
  };

  const handleTestEHProxy = async () => {
    ehTestingProxy.value = true;
    ehProxyTestResult.value = null;
    try {
      await window.API.saveEHConfig({ proxy_url: ehConfig.proxy_url });
      const res = await window.API.testEHProxy();
      ehProxyTestResult.value = res;
    } catch (e) {
      ehProxyTestResult.value = { ok: false, message: (e && e.message) || '连接失败' };
    } finally {
      ehTestingProxy.value = false;
    }
  };

  const toggleEHCategory = (catKey) => {
    const next = new Set(ehExcludedCats.value);
    if (next.has(catKey)) {
      next.delete(catKey);
    } else {
      next.add(catKey);
    }
    ehExcludedCats.value = next;
  };

  const syncResultsWithDownloads = () => {
    const map = ehDownloadMap.value;
    ehResults.value = ehResults.value.map(item => {
      const dl = map[item.gid];
      if (!dl) return item;
      return {
        ...item,
        download_status: dl.status,
        downloaded_pages: dl.downloaded_pages,
        local_comic_id: dl.local_comic_id || item.local_comic_id
      };
    });
    if (ehSelectedGallery.value && map[ehSelectedGallery.value.gid]) {
      const dl = map[ehSelectedGallery.value.gid];
      ehSelectedGallery.value = {
        ...ehSelectedGallery.value,
        download_status: dl.status,
        downloaded_pages: dl.downloaded_pages,
        local_comic_id: dl.local_comic_id || ehSelectedGallery.value.local_comic_id
      };
    }
  };

  const startPollingIfNeeded = () => {
    if (ehActiveDownloadCount.value > 0) {
      if (!pollTimer) {
        pollTimer = setInterval(() => {
          refreshEHDownloads();
        }, 1500);
      }
    } else if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  };

  const stopPolling = () => {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  };

  const refreshEHDownloads = async () => {
    try {
      const data = await window.API.getEHDownloads();
      const tasks = data.tasks || [];
      const currentCompletedIds = new Set(
        tasks.filter(x => x.status === 'completed' && x.local_comic_id).map(x => x.gid)
      );

      let newlyCompleted = false;
      for (const gid of currentCompletedIds) {
        if (!lastCompletedIds.has(gid)) {
          newlyCompleted = true;
          break;
        }
      }
      if (lastCompletedIds.size === 0 && tasks.length > 0 && currentCompletedIds.size > 0) {
        newlyCompleted = false;
      }
      lastCompletedIds = currentCompletedIds;

      ehDownloads.value = tasks;
      syncResultsWithDownloads();
      startPollingIfNeeded();

      if (newlyCompleted && typeof refreshBookshelves === 'function') {
        refreshBookshelves();
      }
    } catch (e) {
      console.warn('Failed to refresh E-Hentai downloads:', e);
    }
  };

  const searchEHentai = async (opts = {}) => {
    ehSearching.value = true;
    ehError.value = '';
    ehHasSearched.value = true;
    ehShowSuggestions.value = false;
    try {
      const excluded = Array.from(ehExcludedCats.value).join(',');
      const res = await window.API.searchEHentai({
        q: ehQuery.value.trim(),
        excluded_cats: excluded,
        next_gid: opts.nextGid || '',
        prev_gid: opts.prevGid || '',
        min_rating: ehMinRating.value || 0,
        tags: ehSelectedTags.value
      });
      ehResults.value = res.galleries || [];
      ehNextGid.value = res.next_gid || null;
      ehPrevGid.value = res.prev_gid || null;
      ehTotalText.value = res.total_text || '';
    } catch (e) {
      ehError.value = (e && e.message) || t('ehSearchFailed');
    } finally {
      ehSearching.value = false;
    }
  };

  const onEHQueryInput = () => {
    if (suggestTimer) clearTimeout(suggestTimer);
    const q = ehQuery.value.trim();
    const minLen = ehSearchNamespace.value ? 1 : 2;
    if (q.length < minLen) {
      ehTagSuggestions.value = [];
      ehShowSuggestions.value = false;
      ehSuggestLoading.value = false;
      return;
    }

    ehShowSuggestions.value = true;
    ehSuggestLoading.value = true;
    suggestTimer = setTimeout(async () => {
      try {
        const res = await window.API.suggestEHTags(q, ehSearchNamespace.value);
        if (ehQuery.value.trim() === q) {
          ehTagSuggestions.value = (res && res.suggestions) || [];
        }
      } catch (e) {
        ehTagSuggestions.value = [];
      } finally {
        ehSuggestLoading.value = false;
      }
    }, 280);
  };

  const hideEHSuggestionsDelayed = () => {
    if (blurSuggestTimer) clearTimeout(blurSuggestTimer);
    blurSuggestTimer = setTimeout(() => {
      ehShowSuggestions.value = false;
    }, 180);
  };

  const isEHTagSelected = (namespace, key) => {
    const ns = (namespace || '').toLowerCase();
    const k = (key || '').toLowerCase();
    return ehSelectedTags.value.some(t => (t.namespace || '').toLowerCase() === ns && (t.key || '').toLowerCase() === k);
  };

  const addEHTag = (namespace, key, { searchNow = false, replace = false, closeDetail = false } = {}) => {
    const cleanKey = (key || '').trim();
    if (!cleanKey) return;
    const cleanNs = (namespace || '').trim().toLowerCase();

    if (replace) {
      ehSelectedTags.value = [{ namespace: cleanNs, key: cleanKey, excluded: false }];
      ehQuery.value = '';
    } else if (!isEHTagSelected(cleanNs, cleanKey)) {
      ehSelectedTags.value = [...ehSelectedTags.value, { namespace: cleanNs, key: cleanKey, excluded: false }];
    }

    ehShowSuggestions.value = false;
    if (closeDetail) {
      ehShowDetailModal.value = false;
    }
    if (searchNow) {
      searchEHentai();
    }
  };

  const searchByEHTag = (namespace, key) => {
    addEHTag(namespace, key, { searchNow: true, replace: true, closeDetail: true });
  };

  const toggleAppendEHTag = (namespace, key) => {
    const cleanKey = (key || '').trim();
    if (!cleanKey) return;
    const cleanNs = (namespace || '').trim().toLowerCase();
    const idx = ehSelectedTags.value.findIndex(
      t => (t.namespace || '').toLowerCase() === cleanNs && (t.key || '').toLowerCase() === cleanKey
    );
    if (idx >= 0) {
      ehSelectedTags.value = ehSelectedTags.value.filter((_, i) => i !== idx);
    } else {
      ehSelectedTags.value = [...ehSelectedTags.value, { namespace: cleanNs, key: cleanKey, excluded: false }];
    }
  };

  const toggleEHTagExcluded = (index) => {
    const target = ehSelectedTags.value[index];
    if (!target) return;
    const next = [...ehSelectedTags.value];
    next[index] = { ...target, excluded: !target.excluded };
    ehSelectedTags.value = next;
  };

  const removeEHTag = (index) => {
    ehSelectedTags.value = ehSelectedTags.value.filter((_, i) => i !== index);
  };

  const clearEHTags = () => {
    ehSelectedTags.value = [];
  };

  const handleEHAddCurrentAsTag = ({ searchNow = false } = {}) => {
    const q = ehQuery.value.trim();
    if (!q || !ehSearchNamespace.value) return;
    addEHTag(ehSearchNamespace.value, q, { searchNow });
    ehQuery.value = '';
    ehTagSuggestions.value = [];
  };

  const handleEHSearchSubmit = () => {
    if (ehSearchNamespace.value && ehQuery.value.trim()) {
      handleEHAddCurrentAsTag({ searchNow: true });
      return;
    }
    searchEHentai();
  };

  const selectEHSuggestion = (sug) => {
    if (blurSuggestTimer) clearTimeout(blurSuggestTimer);
    if (!sug || !sug.key) return;
    addEHTag(sug.namespace || '', sug.key, { searchNow: true });
    ehQuery.value = '';
    ehTagSuggestions.value = [];
    ehShowSuggestions.value = false;
  };

  const openEHGalleryDetail = async (gallery) => {
    ehSelectedGallery.value = { ...gallery };
    ehShowDetailModal.value = true;
    ehDetailLoading.value = true;
    try {
      const detail = await window.API.getEHGalleryDetail(gallery.gid, gallery.token);
      ehSelectedGallery.value = { ...gallery, ...detail };
    } catch (e) {
      ehError.value = (e && e.message) || '加载详情失败';
    } finally {
      ehDetailLoading.value = false;
    }
  };

  const handleStartDownload = async (gallery) => {
    if (!gallery) return;
    const dl = ehDownloadMap.value[gallery.gid];
    if (dl && dl.status === 'completed' && dl.local_comic_id) {
      handleOpenDownloaded(dl);
      return;
    }
    if (dl && (dl.status === 'queued' || dl.status === 'downloading')) {
      ehShowDownloadsModal.value = true;
      return;
    }

    try {
      await window.API.startEHDownload({
        gid: gallery.gid,
        token: gallery.token,
        title: gallery.title,
        cover_url: gallery.cover_url || '',
        category: gallery.category || '',
        download_format: ehConfig.download_format
      });
      await refreshEHDownloads();
    } catch (e) {
      alert((e && e.message) || '发起下载失败');
    }
  };

  const handlePauseEHDownload = async (gid) => {
    try {
      await window.API.pauseEHDownload(gid);
      await refreshEHDownloads();
    } catch (e) {
      alert(e.message);
    }
  };

  const handleResumeEHDownload = async (gid) => {
    try {
      await window.API.resumeEHDownload(gid);
      await refreshEHDownloads();
    } catch (e) {
      alert(e.message);
    }
  };

  const handleRetryEHDownload = async (gid) => {
    try {
      await window.API.retryEHDownload(gid);
      await refreshEHDownloads();
    } catch (e) {
      alert(e.message);
    }
  };

  const handleDeleteEHDownload = async (gid, deleteFiles = false) => {
    try {
      await window.API.deleteEHDownload(gid, deleteFiles);
      await refreshEHDownloads();
    } catch (e) {
      alert(e.message);
    }
  };

  const handleOpenDownloaded = (item) => {
    const comicId = item?.local_comic_id;
    if (!comicId) return;
    ehShowDetailModal.value = false;
    ehShowDownloadsModal.value = false;
    openComic({ id: comicId, title: item.title, name: item.title });
  };

  const openEHSettings = () => {
    if (showSettingsModal) {
      showSettingsModal.value = true;
    }
  };

  return {
    ehQuery,
    ehResults,
    ehTotalText,
    ehNextGid,
    ehPrevGid,
    ehSearching,
    ehError,
    ehHasSearched,
    ehExcludedCats,
    ehMinRating,
    ehCategoryList,
    ehSelectedTags,
    ehSearchNamespace,
    ehNamespaceOptions,
    ehTagSuggestions,
    ehSuggestLoading,
    ehShowSuggestions,
    onEHQueryInput,
    hideEHSuggestionsDelayed,
    isEHTagSelected,
    addEHTag,
    searchByEHTag,
    toggleAppendEHTag,
    toggleEHTagExcluded,
    removeEHTag,
    clearEHTags,
    handleEHAddCurrentAsTag,
    handleEHSearchSubmit,
    selectEHSuggestion,
    ehSelectedGallery,
    ehDetailLoading,
    ehShowDetailModal,
    ehShowDownloadsModal,
    ehDownloads,
    ehDownloadMap,
    ehActiveDownloadCount,
    ehConfig,
    ehTestingProxy,
    ehProxyTestResult,
    ehSavingConfig,
    ehConfigMsg,
    loadEHConfig,
    handleSaveEHConfig,
    handleTestEHProxy,
    toggleEHCategory,
    refreshEHDownloads,
    searchEHentai,
    openEHGalleryDetail,
    handleStartDownload,
    handlePauseEHDownload,
    handleResumeEHDownload,
    handleRetryEHDownload,
    handleDeleteEHDownload,
    handleOpenDownloaded,
    openEHSettings,
    stopPolling
  };
}

window.useEHentai = useEHentai;
})();
