import { describe, expect, it } from 'vitest';
import { appHighlights, appName, appSubtitle } from './appMeta';

describe('appMeta', () => {
  it('exposes scaffold identity and guidance', () => {
    expect(appName).toBe('PresKal Web');
    expect(appSubtitle).toContain('Vite');
    expect(appHighlights).toHaveLength(3);
    expect(appHighlights[2]).toContain('Env-driven runtime config');
  });
});
