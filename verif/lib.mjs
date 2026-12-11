// Bibliothèque des scripts de vérification Orbitale.
// Aucune dépendance : Node.js 20+ suffit (fetch natif). Fonctionne quel que soit le langage de ton API.
//   API_URL=http://localhost:8000 node verif_s03.mjs

import { randomUUID } from 'node:crypto';

export const API = (process.env.API_URL ?? 'http://localhost:3000').replace(/\/$/, '');

// Comptes de démonstration créés au démarrage de l'API à partir de la séance 8
export const SEED = {
  admin: { email: process.env.SEED_ADMIN_EMAIL ?? 'admin@orbitale.test', password: process.env.SEED_ADMIN_PASSWORD ?? 'Orbitale-Admin-2027!' },
  organizer: { email: process.env.SEED_ORGA_EMAIL ?? 'orga@orbitale.test', password: process.env.SEED_ORGA_PASSWORD ?? 'Orbitale-Orga-2027!' },
  gateApiKey: process.env.SEED_GATE_API_KEY ?? 'borne-dev-0123456789abcdef',
};

let passed = 0;
let failed = 0;

export function title(t) {
  console.log(`\n=== ${t} ===\nAPI testée : ${API}`);
}
export function section(t) {
  console.log(`\n${t}`);
}

export async function check(name, fn) {
  try {
    await fn();
    passed++;
    console.log(`  ✔ ${name}`);
  } catch (err) {
    failed++;
    // Une TypeError signale presque toujours qu'une étape précédente a échoué (ressource non créée)
    const message = err instanceof TypeError ? 'non testable : une vérification précédente a échoué (ressource non créée)' : err.message;
    console.log(`  ✘ ${name}\n      → ${message}`);
  }
}

export function expect(cond, message) {
  if (!cond) throw new Error(message);
}

export function expectStatus(res, ...codes) {
  if (!codes.includes(res.status)) {
    const extrait = res.text ? ` — corps : ${res.text.slice(0, 160)}` : '';
    throw new Error(`statut ${res.status} reçu, attendu ${codes.join(' ou ')}${extrait}`);
  }
}

export function expectProblem(res, status) {
  expectStatus(res, status);
  const ct = res.headers.get('content-type') ?? '';
  expect(ct.includes('application/problem+json'), `Content-Type attendu application/problem+json, reçu « ${ct} »`);
  expect(res.json && res.json.status === status && res.json.title, 'le corps doit contenir au moins « title » et « status » (RFC 9457)');
}

export async function req(method, path, { body, token, headers = {}, raw } = {}) {
  const h = { ...headers };
  if (body !== undefined && raw === undefined) h['Content-Type'] ??= 'application/json';
  if (token) h.Authorization = `Bearer ${token}`;
  let res;
  try {
    res = await fetch(API + path, { method, headers: h, body: raw ?? (body !== undefined ? JSON.stringify(body) : undefined), redirect: 'manual' });
  } catch (err) {
    throw new Error(`impossible de joindre ${API}${path} (${err.cause?.code ?? err.message}) — ton API est-elle démarrée ?`);
  }
  const text = await res.text();
  let json;
  try {
    json = text ? JSON.parse(text) : undefined;
  } catch {
    json = undefined;
  }
  return { status: res.status, headers: res.headers, json, text };
}

export function summary() {
  console.log(`\nRésultat : ${passed} réussi(s), ${failed} échec(s)`);
  process.exitCode = failed ? 1 : 0;
}

export const unique = () => randomUUID().slice(0, 8);
export const futureDate = (days = 30, hour = 20) => {
  const d = new Date(Date.now() + days * 86_400_000);
  d.setUTCHours(hour, 0, 0, 0);
  return d.toISOString();
};

export const eventPayload = (over = {}) => ({
  title: `Concert test ${unique()}`,
  venue: 'Le Zénith, Paris',
  startsAt: futureDate(),
  capacity: 100,
  price: 2500,
  status: 'published',
  ...over,
});

// --- Authentification (à partir de S7) ----------------------------------------
// Les scripts des séances 3 à 5 fonctionnent avec ou sans authentification :
// si /v1/auth/login n'existe pas encore, les requêtes partent sans jeton.

let authCache;
export async function authEnabled() {
  if (authCache === undefined) {
    const r = await req('POST', '/v1/auth/login', { body: { email: 'sonde@orbitale.test', password: 'sonde-sonde-sonde' } });
    authCache = r.status !== 404;
  }
  return authCache;
}

export async function login(email, password) {
  let r = await req('POST', '/v1/auth/login', { body: { email, password } });
  if (r.status === 429) {
    // Limitation de débit atteinte (scripts relancés plusieurs fois) : on attend puis on réessaie une fois
    const wait = Math.min(Number(r.headers.get('retry-after') ?? 15), 60);
    console.log(`  … limitation de débit sur la connexion, nouvelle tentative dans ${wait} s`);
    await new Promise((ok) => setTimeout(ok, wait * 1000));
    r = await req('POST', '/v1/auth/login', { body: { email, password } });
  }
  expectStatus(r, 200);
  expect(r.json?.accessToken, 'la réponse de connexion doit contenir accessToken');
  return r.json;
}

const tokenCache = {};
export async function organizerToken() {
  if (!(await authEnabled())) return undefined;
  tokenCache.organizer ??= (await login(SEED.organizer.email, SEED.organizer.password)).accessToken;
  return tokenCache.organizer;
}
export async function adminToken() {
  tokenCache.admin ??= (await login(SEED.admin.email, SEED.admin.password)).accessToken;
  return tokenCache.admin;
}

export async function newClient() {
  if (!(await authEnabled())) return { token: undefined, email: `client-${unique()}@orbitale.test` };
  const email = `client-${unique()}@orbitale.test`;
  const password = `Mot-de-passe-${unique()}!`;
  const r = await req('POST', '/v1/auth/register', { body: { email, password, displayName: 'Client test' } });
  expectStatus(r, 201);
  const tokens = await login(email, password);
  return { token: tokens.accessToken, refreshToken: tokens.refreshToken, email, password, id: r.json?.id };
}

export async function createEvent(over = {}, token) {
  const r = await req('POST', '/v1/events', { body: eventPayload(over), token: token ?? (await organizerToken()) });
  expectStatus(r, 201);
  return r.json;
}

export async function createOrder(eventId, client, quantity = 2, headers = {}) {
  const body = { eventId, quantity };
  if (!client.token) body.buyerEmail = client.email;
  return req('POST', '/v1/orders', { body, token: client.token, headers });
}
