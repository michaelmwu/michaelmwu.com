function trackLink(event) {
  const link = event.target.closest?.('a[data-link-id]');
  if (link && (event.type === 'click' || event.button === 1)) {
    window.zaraz?.track?.('outbound_click', {
      link_id: link.dataset.linkId,
      link_label: link.dataset.linkLabel || link.getAttribute('aria-label') || link.textContent.trim(),
      page_path: location.pathname
    });
  }
}
document.addEventListener('click', trackLink);
document.addEventListener('auxclick', trackLink);
