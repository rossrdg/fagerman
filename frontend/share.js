// Бутоните „Сподели във Facebook“ (всички връзки с data-fb-share).
// Телефон/таблет: системното меню за споделяне — оттам се отваря приложението на Facebook.
// Компютър: страницата на Facebook в малко прозорче.
// Ако нещо от това не е възможно, връзката просто се отваря в браузъра.
(function () {
  function isMobile() {
    return /Android|iPhone|iPad|iPod/i.test(navigator.userAgent) ||
      (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1); // iPad се представя за Mac
  }

  // Адресът на статията е вътре в sharer връзката (?u=...).
  function articleUrl(link) {
    return new URL(link.href).searchParams.get('u');
  }

  document.addEventListener('click', function (e) {
    const link = e.target.closest('[data-fb-share]');
    if (!link || e.ctrlKey || e.metaKey || e.shiftKey) return;

    if (isMobile()) {
      if (!navigator.share) return; // напр. вграденият браузър на Facebook: обикновена връзка
      e.preventDefault();
      navigator.share({ url: articleUrl(link) }).catch(function (err) {
        // AbortError = човекът е затворил менюто; InvalidStateError = менюто вече е отворено.
        if (err.name !== 'AbortError' && err.name !== 'InvalidStateError') location.href = link.href;
      });
      return;
    }

    const popup = window.open('', '_blank', 'width=640,height=560');
    if (!popup) return; // блокирано прозорче: връзката се отваря в нов таб
    e.preventDefault();
    popup.opener = null;
    popup.location.href = link.href;
    popup.focus();
  });
})();
