import { mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';
import { expect, test, type Page } from '@playwright/test';

const captures = resolve('../../docs/captures');

async function save(page: Page, name: string) {
  if (test.info().project.name !== 'chromium-mobile') return;
  await mkdir(captures, { recursive: true });
  await page.screenshot({ path: resolve(captures, name + '.png'), animations: 'disabled' });
}

async function noOverflow(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
}

test.beforeEach(async ({ request }) => {
  const reset = await request.post('/api/v1/demo/playback', { data: { action: 'scenario' } });
  expect(reset.ok()).toBe(true);
});

test.afterEach(async ({ request }) => {
  await request.post('/api/v1/demo/playback', { data: { action: 'scenario' } });
});

test('parcours 390 px, guidage, reconnexion SSE et alternative', async ({ page, context, request }) => {
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Trouvez votre place.' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Voir les places' })).toBeVisible();
  const pin = page.getByRole('button', { name: /Bercy Village, .* places libres/ });
  await expect(pin).toBeInViewport();
  expect((await page.locator('.map-base').boundingBox())!.height).toBeGreaterThan(250);
  await noOverflow(page);
  await save(page, '01-accueil');
  await page.getByRole('link', { name: 'Mon véhicule', exact: true }).click();
  await page.getByRole('combobox', { name: 'Marque', exact: true }).selectOption('Peugeot');
  await page.getByRole('combobox', { name: 'Modèle', exact: true }).selectOption('208');
  await page.getByRole('combobox', { name: 'Génération / année' }).selectOption({ label: '208 5 doors (2023)' });
  await page.getByRole('combobox', { name: 'Variante', exact: true }).selectOption('peugeot-208');
  await expect(page.getByRole('heading', { name: 'Peugeot 208' })).toBeVisible();
  await save(page, '04-vehicule');
  await page.getByRole('button', { name: 'Enregistrer le véhicule' }).click();
  await page.getByRole('link', { name: 'Voir les places' }).click();
  await expect(page.getByRole('heading', { name: 'Bercy Village' })).toBeVisible();
  await expect(page.getByText('Gabarit compatible', { exact: true })).toBeVisible();
  await save(page, '02-parking');
  await page.getByRole('link', { name: 'Trouver une place' }).click();
  await page.getByRole('button', { name: 'Place A01, Libre' }).click();
  await page.getByRole('button', { name: 'Choisir cette place' }).click();
  await expect(page.getByRole('region', { name: 'Guidage actif' })).toBeVisible();
  await noOverflow(page);
  await save(page, '03-plan');
  await context.setOffline(true);
  await page.evaluate(() => window.dispatchEvent(new Event('offline')));
  await expect(page.getByText('Reconnexion à ParkAI en cours…')).toBeVisible();
  const changed = await request.post('/api/v1/demo/playback', { data: { action: 'case', case: 'occupied' } });
  expect(changed.ok()).toBe(true);
  await context.setOffline(false);
  await page.evaluate(() => window.dispatchEvent(new Event('online')));
  await expect(page.getByRole('heading', { name: 'Le guidage a été interrompu' })).toBeVisible({ timeout: 12_000 });
  const alternative = page.getByRole('button', { name: /Confirmer l’alternative/ });
  await expect(alternative).toBeEnabled();
  await save(page, '05-alternative');
  await alternative.click();
  await expect(page.getByRole('region', { name: 'Guidage actif' })).toBeVisible();
  expect(errors).toEqual([]);
});

test('largeurs 360 et 430 et localisation refusée', async ({ page }) => {
  await page.addInitScript(() => Object.defineProperty(navigator, 'geolocation', { configurable: true, value: {
    getCurrentPosition: (_success: unknown, failure: () => void) => failure(),
  } }));
  for (const width of [360, 430]) {
    await page.setViewportSize({ width, height: 844 });
    await page.goto('/');
    await expect(page.getByRole('link', { name: 'Voir les places' })).toBeVisible();
    await noOverflow(page);
    await page.getByRole('button', { name: 'Autour de moi' }).click();
    await expect(page.getByText(/Position indisponible/)).toBeVisible();
    await page.getByRole('button', { name: 'Ouvrir la zone de démo' }).click();
    await page.getByRole('searchbox').fill('Jardins');
    await expect(page.getByRole('heading', { name: 'Les Jardins de Bercy' })).toBeVisible();
  }
});

test('profil manuel et refus d’un accès trop bas', async ({ page }) => {
  await page.goto('/vehicule');
  await page.getByRole('button', { name: 'Saisie manuelle' }).click();
  await page.getByLabel('Longueur (mm)').fill('4100');
  await page.getByLabel('Largeur (mm)').fill('1780');
  await page.getByLabel('Hauteur (mm)').fill('2200');
  await page.getByRole('button', { name: 'Enregistrer le véhicule' }).click();
  await page.getByRole('link', { name: 'Voir les places' }).click();
  await expect(page.getByText('Hauteur requise 2300 mm, limite 2100 mm.')).toBeVisible();
  await page.getByRole('link', { name: 'Trouver une place' }).click();
  await expect(page.getByText('Aucune place libre compatible depuis cette entrée.')).toBeVisible();
});

test('horloge expérimentale et suivi des deux parkings', async ({ page, request }) => {
  test.skip(process.env.PARKAI_TEST_VISION !== '1', 'Requiert le worker et le modèle entraîné.');
  const start = await request.post('/api/v1/demo/playback', { data: { action: 'experiment' } });
  expect(start.ok()).toBe(true);
  await page.goto('/demo');
  const clock = page.locator('[aria-label="Horloge de la simulation"]');
  await expect(clock.locator('time')).toHaveText(/09:00:\d{2}/);
  await expect(page.getByAltText('Image annotée de la source A')).toBeVisible({ timeout: 15_000 });
  await page.getByRole('button', { name: 'B · Vue oblique' }).click();
  await expect(page.getByAltText('Image annotée de la source B')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Ouvrir le plan synchronisé' })).toHaveAttribute('href', '/parkings/cour/plan');
  await page.getByRole('link', { name: 'Ouvrir le plan synchronisé' }).click();
  await expect(page.getByRole('heading', { name: 'Plan du parking' })).toBeVisible();
  await expect(clock.locator('time')).toHaveText(/09:00:\d{2}/);
  await noOverflow(page);
});

test('lecture réelle A et B, aperçu, pause, saut, boucle et panne', async ({ page, request }) => {
  test.skip(process.env.PARKAI_TEST_VISION !== '1', 'Requiert le worker et le modèle entraîné.');
  await page.goto('/demo');
  await page.getByRole('button', { name: 'A · Vue aérienne' }).click();
  await expect(page.getByAltText('Image annotée de la source A')).toBeVisible({ timeout: 15_000 });
  await expect.poll(async () => {
    const state = await (await request.get('/api/v1/demo/preview')).json();
    return state.snapshot.states.A01.probability;
  }).not.toBeNull();
  await page.getByRole('button', { name: 'Pause', exact: true }).click();
  await expect(page.getByText('Lecture en pause')).toBeVisible();
  const frozen = await (await request.get('/api/v1/demo/preview')).json();
  expect(frozen.image).toBeTruthy();
  expect(frozen.snapshot.source).toBe('A');
  await save(page, '06-diagnostic');
  await page.getByRole('button', { name: 'B · Vue oblique' }).click();
  await expect(page.getByAltText('Image annotée de la source B')).toBeVisible();
  await expect.poll(async () => {
    const state = await (await request.get('/api/v1/demo/preview')).json();
    return state.snapshot.states.B06.probability;
  }).not.toBeNull();
  const before = await (await request.get('/api/v1/demo/preview')).json();
  await page.getByLabel('Vitesse').selectOption('4');
  const seek = await request.post('/api/v1/demo/playback', { data: { action: 'seek', time_s: 13 } });
  expect(seek.ok()).toBe(true);
  await expect(page.getByText(/Boucle 1/)).toBeVisible();
  const after = await (await request.get('/api/v1/demo/preview')).json();
  expect(after.snapshot.run_id).not.toBe(before.snapshot.run_id);
  await page.getByRole('button', { name: 'Simuler une panne' }).click();
  await expect(page.getByText('Panne simulée').first()).toBeVisible();
  const failed = await (await request.get('/api/v1/demo/preview')).json();
  expect(failed.snapshot.counts.free).toBe(0);
  expect(failed.image).toBeNull();
});
