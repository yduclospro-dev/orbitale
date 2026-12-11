// Vérification séance 4 : robustesse HTTP (ETag, If-Match, Idempotency-Key, conflits).
import { randomUUID } from 'node:crypto';
import { title, section, check, expect, expectStatus, expectProblem, req, summary, organizerToken, newClient, createEvent, createOrder } from './lib.mjs';

title('Séance 4 — Robustesse HTTP');
const orga = await organizerToken();
const client = await newClient();
const ev = await createEvent({ capacity: 3 }, orga);
let etag;

section('Concurrence optimiste');
await check('GET /v1/events/{id} renvoie un en-tête ETag', async () => {
  const r = await req('GET', `/v1/events/${ev.id}`, { token: orga });
  expectStatus(r, 200);
  etag = r.headers.get('etag');
  expect(etag, 'en-tête ETag absent');
});

await check('If-None-Match avec l\'ETag courant → 304 sans corps', async () => {
  const r = await req('GET', `/v1/events/${ev.id}`, { token: orga, headers: { 'If-None-Match': etag } });
  expectStatus(r, 304);
});

await check('PATCH sans If-Match → 428 Precondition Required', async () => {
  const r = await req('PATCH', `/v1/events/${ev.id}`, { body: { venue: 'Bercy' }, token: orga });
  expectProblem(r, 428);
});

let newEtag;
await check('PATCH avec le bon If-Match → 200 et nouvel ETag', async () => {
  const r = await req('PATCH', `/v1/events/${ev.id}`, { body: { venue: 'Bercy' }, token: orga, headers: { 'If-Match': etag } });
  expectStatus(r, 200);
  newEtag = r.headers.get('etag');
  expect(newEtag && newEtag !== etag, 'l\'ETag doit changer après modification');
});

await check('PATCH avec un If-Match périmé → 412 Precondition Failed', async () => {
  const r = await req('PATCH', `/v1/events/${ev.id}`, { body: { venue: 'Olympia' }, token: orga, headers: { 'If-Match': etag } });
  expectProblem(r, 412);
});

section('Idempotence de la création de commande');
const key = randomUUID();
let first;
await check('Premier POST avec Idempotency-Key → 201 + Location', async () => {
  first = await createOrder(ev.id, client, 1, { 'Idempotency-Key': key });
  expectStatus(first, 201);
  expect(first.headers.get('location')?.endsWith(`/v1/orders/${first.json.id}`), 'Location attendu : /v1/orders/{id}');
});

await check('Même requête, même clé → même commande, pas de doublon', async () => {
  const r = await createOrder(ev.id, client, 1, { 'Idempotency-Key': key });
  expectStatus(r, 201);
  expect(r.json.id === first.json.id, `id différent (${r.json.id} ≠ ${first.json.id}) : la commande a été créée deux fois`);
  const g = await req('GET', `/v1/events/${ev.id}`, { token: orga });
  expect(g.json.remaining === 2, `remaining = 2 attendu, reçu ${g.json.remaining}`);
});

await check('Même clé, corps différent → 422', async () => {
  const r = await createOrder(ev.id, client, 2, { 'Idempotency-Key': key });
  expectProblem(r, 422);
});

section('Conflits métier');
await check('Commande au-delà de la capacité → 409 sold-out', async () => {
  const r = await createOrder(ev.id, client, 3);
  expectProblem(r, 409);
});

await check('Supprimer un événement qui a des ventes → 409', async () => {
  const r = await req('DELETE', `/v1/events/${ev.id}`, { token: orga });
  expectProblem(r, 409);
});

await check('Annuler la commande (PATCH status = cancelled) libère les places', async () => {
  const r = await req('PATCH', `/v1/orders/${first.json.id}`, { body: { status: 'cancelled' }, token: client.token });
  expectStatus(r, 200);
  expect(r.json.status === 'cancelled', 'status = cancelled attendu');
  const g = await req('GET', `/v1/events/${ev.id}`, { token: orga });
  expect(g.json.remaining === 3, `remaining = 3 attendu, reçu ${g.json.remaining}`);
});

summary();
