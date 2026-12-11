// Vérification séance 5 : pagination, filtres, négociation de contenu, versioning.
import { title, section, check, expect, expectStatus, expectProblem, req, summary, organizerToken, createEvent, unique, futureDate } from './lib.mjs';

title('Séance 5 — Collections et versioning');
const orga = await organizerToken();
const tag = `Pagination${unique()}`;
const created = [];
for (let i = 0; i < 5; i++) created.push(await createEvent({ title: `${tag} n°${i}`, startsAt: futureDate(40 + i) }, orga));

section('Pagination par curseur');
let collected = [];
await check('limit=2 renvoie 2 éléments et un nextCursor', async () => {
  const r = await req('GET', `/v1/events?limit=2&q=${tag}`, { token: orga });
  expectStatus(r, 200);
  expect(r.json.data.length === 2, `2 éléments attendus, reçu ${r.json.data.length}`);
  expect(r.json.page?.nextCursor, 'page.nextCursor attendu');
  expect(/rel="next"/.test(r.headers.get('link') ?? ''), 'en-tête Link rel="next" attendu');
  collected = r.json.data;
  let cursor = r.json.page.nextCursor;
  while (cursor) {
    const n = await req('GET', `/v1/events?limit=2&q=${tag}&cursor=${encodeURIComponent(cursor)}`, { token: orga });
    expectStatus(n, 200);
    collected.push(...n.json.data);
    cursor = n.json.page.nextCursor;
  }
});

await check('En suivant les curseurs : 5 éléments, sans doublon, triés par date', async () => {
  const ids = collected.map((e) => e.id);
  expect(ids.length === 5 && new Set(ids).size === 5, `5 éléments distincts attendus, reçu ${ids.length}`);
  const dates = collected.map((e) => e.startsAt);
  expect(dates.every((d, i) => i === 0 || dates[i - 1] <= d), 'tri croissant sur startsAt attendu');
});

await check('sort=-startsAt inverse l\'ordre', async () => {
  const r = await req('GET', `/v1/events?limit=5&q=${tag}&sort=-startsAt`, { token: orga });
  expectStatus(r, 200);
  expect(r.json.data[0].id === created[4].id, 'le plus tardif doit venir en premier');
});

await check('limit=1000 est refusé (422) : la taille de page est bornée', async () => {
  const r = await req('GET', '/v1/events?limit=1000', { token: orga });
  expectProblem(r, 422);
});

await check('Curseur invalide → 422', async () => {
  const r = await req('GET', '/v1/events?cursor=pas-un-curseur', { token: orga });
  expectProblem(r, 422);
});

await check('Filtre from/to sur la date', async () => {
  const from = encodeURIComponent(futureDate(41, 0));
  const to = encodeURIComponent(futureDate(42, 23));
  const r = await req('GET', `/v1/events?q=${tag}&from=${from}&to=${to}`, { token: orga });
  expectStatus(r, 200);
  expect(r.json.data.length === 2, `2 événements attendus entre J+41 et J+42, reçu ${r.json.data.length}`);
});

section('Négociation de contenu');
await check('Accept: application/xml → XML', async () => {
  const r = await req('GET', `/v1/events/${created[0].id}`, { token: orga, headers: { Accept: 'application/xml' } });
  expectStatus(r, 200);
  expect((r.headers.get('content-type') ?? '').includes('xml') && r.text.includes('<event>'), 'réponse XML attendue');
});

await check('Accept: image/png → 406', async () => {
  const r = await req('GET', `/v1/events/${created[0].id}`, { token: orga, headers: { Accept: 'image/png' } });
  expectStatus(r, 406);
});

section('Versioning');
await check('/v2/events/{id} expose name et price { amount, currency }', async () => {
  const r = await req('GET', `/v2/events/${created[0].id}`, { token: orga });
  expectStatus(r, 200);
  expect(r.json.name === created[0].title, 'name attendu (renommage de title)');
  expect(r.json.price?.amount === 2500 && r.json.price?.currency === 'EUR', 'price = { amount: 2500, currency: "EUR" } attendu');
  expect(!('title' in r.json), 'la v2 ne doit plus exposer title');
});

await check('POST /v2/events accepte le nouveau format', async () => {
  const r = await req('POST', '/v2/events', {
    token: orga,
    body: { name: `V2 ${unique()}`, venue: 'La Cigale', startsAt: futureDate(60), capacity: 50, price: { amount: 1800, currency: 'EUR' }, status: 'published' },
  });
  expectStatus(r, 201);
  const v1 = await req('GET', `/v1/events/${r.json.id}`, { token: orga });
  expect(v1.json.title === r.json.name && v1.json.price === 1800, 'la même ressource doit rester lisible en v1');
});

await check('La v1 annonce sa dépréciation (Deprecation, Sunset, Link successor-version)', async () => {
  const r = await req('GET', '/v1/events?limit=1', { token: orga });
  expect(r.headers.get('deprecation'), 'en-tête Deprecation absent');
  expect(r.headers.get('sunset'), 'en-tête Sunset absent');
  expect(/successor-version/.test(r.headers.get('link') ?? ''), 'Link rel="successor-version" absent');
});

await check('La v2 n\'est pas dépréciée', async () => {
  const r = await req('GET', '/v2/events?limit=1', { token: orga });
  expect(!r.headers.get('deprecation'), 'la v2 ne doit pas porter Deprecation');
});

summary();
