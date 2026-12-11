// Vérification séance 3 : CRUD en couches et validation des entrées.
import { title, section, check, expect, expectStatus, expectProblem, req, summary, eventPayload, organizerToken, newClient, createEvent, createOrder } from './lib.mjs';

title('Séance 3 — CRUD et validation');
const orga = await organizerToken();
const client = await newClient();
let ev;
let order;

section('Événements');
await check('POST /v1/events crée un événement (201 + Location + corps)', async () => {
  const r = await req('POST', '/v1/events', { body: eventPayload(), token: orga });
  expectStatus(r, 201);
  expect(r.headers.get('location')?.endsWith(`/v1/events/${r.json?.id}`), 'en-tête Location attendu : /v1/events/{id}');
  expect(r.json.id && r.json.title && r.json.startsAt, 'le corps doit contenir id, title, startsAt');
  ev = r.json;
});

await check('GET /v1/events/{id} renvoie l\'événement créé', async () => {
  const r = await req('GET', `/v1/events/${ev.id}`, { token: orga });
  expectStatus(r, 200);
  expect(r.json.id === ev.id, 'identifiant différent');
  expect(r.json.capacity === 100 && r.json.price === 2500, 'capacity et price doivent être conservés');
});

await check('GET /v1/events renvoie une collection { data: [...] }', async () => {
  const r = await req('GET', '/v1/events', { token: orga });
  expectStatus(r, 200);
  expect(Array.isArray(r.json?.data), 'le corps doit être un objet avec un tableau « data »');
});

await check('PATCH /v1/events/{id} modifie partiellement', async () => {
  const g = await req('GET', `/v1/events/${ev.id}`, { token: orga });
  const headers = g.headers.get('etag') ? { 'If-Match': g.headers.get('etag') } : {};
  const r = await req('PATCH', `/v1/events/${ev.id}`, { body: { venue: 'Olympia, Paris' }, token: orga, headers });
  expectStatus(r, 200);
  expect(r.json.venue === 'Olympia, Paris', 'venue non modifié');
  expect(r.json.title === ev.title, 'les champs non envoyés doivent être conservés');
});

await check('GET sur un identifiant inexistant → 404 problem+json', async () => {
  const r = await req('GET', '/v1/events/00000000-0000-4000-8000-000000000000', { token: orga });
  expectProblem(r, 404);
});

section('Validation des entrées');
await check('Champ obligatoire manquant → 422 avec la liste des erreurs', async () => {
  const { title: _omis, ...sansTitre } = eventPayload();
  const r = await req('POST', '/v1/events', { body: sansTitre, token: orga });
  expectProblem(r, 422);
  expect(Array.isArray(r.json.errors) && r.json.errors.some((e) => String(e.field).includes('title')), 'errors doit signaler le champ « title »');
});

await check('Type incorrect (capacity = "cent") → 422', async () => {
  const r = await req('POST', '/v1/events', { body: eventPayload({ capacity: 'cent' }), token: orga });
  expectProblem(r, 422);
});

await check('Valeur hors bornes (capacity = 0) → 422', async () => {
  const r = await req('POST', '/v1/events', { body: eventPayload({ capacity: 0 }), token: orga });
  expectProblem(r, 422);
});

await check('Date invalide (startsAt = "demain") → 422', async () => {
  const r = await req('POST', '/v1/events', { body: eventPayload({ startsAt: 'demain' }), token: orga });
  expectProblem(r, 422);
});

await check('Champ inconnu (soldOut: true) → 422', async () => {
  const r = await req('POST', '/v1/events', { body: { ...eventPayload(), soldOut: true }, token: orga });
  expectProblem(r, 422);
});

await check('JSON mal formé → 400 problem+json', async () => {
  const r = await req('POST', '/v1/events', { raw: '{"title": "oups",', headers: { 'Content-Type': 'application/json' }, token: orga });
  expectProblem(r, 400);
});

section('Commandes et billets');
await check('POST /v1/orders crée la commande et ses billets', async () => {
  const r = await createOrder(ev.id, client, 2);
  expectStatus(r, 201);
  expect(r.json.quantity === 2 && r.json.total === 5000, 'quantity = 2 et total = 5000 attendus (2 × 2500)');
  expect(Array.isArray(r.json.tickets) && r.json.tickets.length === 2, 'deux billets attendus dans « tickets »');
  order = r.json;
});

await check('GET /v1/orders/{id}/tickets liste les billets', async () => {
  const r = await req('GET', `/v1/orders/${order.id}/tickets`, { token: client.token });
  expectStatus(r, 200);
  expect(r.json.data?.length === 2, 'deux billets attendus');
});

await check('GET /v1/tickets/{id} renvoie un billet avec son code', async () => {
  const r = await req('GET', `/v1/tickets/${order.tickets[0].id}`, { token: client.token });
  expectStatus(r, 200);
  expect(typeof r.json.code === 'string' && r.json.status === 'valid', 'code et status = valid attendus');
});

await check('Quantité invalide (0) → 422', async () => {
  const r = await createOrder(ev.id, client, 0);
  expectProblem(r, 422);
});

await check('Événement inconnu → 422', async () => {
  const r = await createOrder('00000000-0000-4000-8000-000000000000', client, 1);
  expectProblem(r, 422);
});

section('Suppression');
await check('DELETE d\'un événement sans vente → 204 puis 404', async () => {
  const e2 = await createEvent({}, orga);
  const d = await req('DELETE', `/v1/events/${e2.id}`, { token: orga });
  expectStatus(d, 204);
  const g = await req('GET', `/v1/events/${e2.id}`, { token: orga });
  expectStatus(g, 404);
});

summary();
