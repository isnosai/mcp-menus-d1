// Relee en d1.com.co el precio de los productos del catálogo y escribe {id: precio} por la salida.
// Uso: node scripts/leer_d1.js > precios.json   (necesita Playwright con Chromium)
const {chromium} = require('playwright'), path = require('path');
const {productos} = require(path.join(__dirname, '../src/menus_d1/data/catalogo_d1.json'));
(async () => {
  const b = await chromium.launch(), c = await b.newContext({locale: 'es-CO'}), cola = productos.filter(p => p.url), out = {};
  await c.route('**/*', r => ['image', 'font', 'media'].includes(r.request().resourceType()) ? r.abort() : r.continue());
  const leer = async () => {
    for (let p; (p = cola.shift());) {
      const g = await c.newPage();
      try {
        await g.goto(p.url, {timeout: 20000, waitUntil: 'domcontentloaded'});
        const leido = await g.waitForFunction(() => {
          for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
            try { const j = JSON.parse(s.textContent); if (j['@type'] === 'Product') return {o: j.offers, n: j.name}; } catch {}
          }
        }, null, {timeout: 9000}).then(h => h.jsonValue());
        const o = leido.o || {}, v = Math.round(+(o.lowPrice || o.price || 0));
        if (v > 0) out[p.id] = v; else console.error('sin precio', p.id, p.nombre);
      } catch (e) { console.error('no leído', p.id, p.nombre, e.message.split('\n')[0]); }
      await g.close();
      await new Promise(r => setTimeout(r, 1500));
    }
  };
  await leer(); // de a una página, con pausa: no hay afán
  await b.close();
  console.log(JSON.stringify(out, null, 1));
})();
