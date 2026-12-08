import { afterEach, describe, expect, it, vi } from 'vitest';
import { api, distanceLabel, levelLabel, post } from './api';

afterEach(() => vi.unstubAllGlobals());

describe('libellés ParkAI', () => {
  it('distingue mètres, kilomètres et niveau négatif', () => {
    expect(distanceLabel(80)).toBe('80 m');
    expect(distanceLabel(1250)).toBe('1,3 km');
    expect(levelLabel(-2)).toBe('Niveau −2');
  });
});

describe('API ParkAI', () => {
  it('remonte une confirmation caduque avec le message du serveur', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ detail: 'Place indisponible.' }), { status: 409 })));
    await expect(post('/routes/confirm', { space_id: 'A01' })).rejects.toThrow('Place indisponible.');
  });

  it('envoie une requête locale sans cache et traite la réponse JSON', async () => {
    const fetch = vi.fn(async () => new Response(JSON.stringify({ status: 'ok' })));
    vi.stubGlobal('fetch', fetch);
    await expect(api('/health')).resolves.toEqual({ status: 'ok' });
    expect(fetch).toHaveBeenCalledWith('/api/v1/health', { cache: 'no-store' });
  });
});
