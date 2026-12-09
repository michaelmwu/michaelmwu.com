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
