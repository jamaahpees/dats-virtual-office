import { describe, expect, it } from 'vitest';
import { appHighlights } from '../src/appMeta';

describe('scaffold sanity', () => {
  it('keeps the repo boundary in the scaffold copy', () => {
    expect(appHighlights).toContain('Repository boundary locked to web/');
  });
});
