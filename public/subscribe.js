const mount = document.querySelector('[data-beacons-email-form]');
const moduleUrl = new URL('https://beacons.ai/embeds/emailForm.js');
moduleUrl.searchParams.set('v', Math.floor(Date.now() / 120000));
moduleUrl.searchParams.set('b', 'michaelmwu');
moduleUrl.searchParams.set('f', mount.id);

const embed = document.createElement('script');
embed.type = 'module';
embed.async = true;
embed.src = moduleUrl.href;
document.head.appendChild(embed);

const section = document.querySelector('#subscribe');
const fallback = section.querySelector('.subscribe');
const observer = new MutationObserver(hideHostedLink);
function hideHostedLink() {
  if (mount.querySelector('input') || mount.textContent.trim()) {
    fallback.hidden = true;
    observer.disconnect();
  }
}
observer.observe(mount, { childList: true, subtree: true, characterData: true });
hideHostedLink();

const dialog = document.querySelector('#subscribe-dialog');
const opener = document.querySelector('.top');
const placeholder = document.createComment('Inline signup form');
section.before(placeholder);
opener.addEventListener('click', event => {
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  dialog.append(section);
  dialog.showModal();
});
dialog.querySelector('button').addEventListener('click', () => dialog.close());
dialog.addEventListener('click', event => {
  if (event.target !== dialog) return;
  const box = dialog.getBoundingClientRect();
  if (event.clientX < box.left || event.clientX > box.right ||
      event.clientY < box.top || event.clientY > box.bottom) dialog.close();
});
dialog.addEventListener('close', () => {
  placeholder.after(section);
  opener.focus({preventScroll:true});
});
