import { useEffect, useRef, useState } from 'react';

interface TurnstileRenderOptions {
  sitekey: string;
  theme?: 'auto' | 'light' | 'dark';
  size?: 'normal' | 'compact' | 'flexible';
  appearance?: 'always' | 'execute' | 'interaction-only';
  callback?: (token: string) => void;
  'error-callback'?: (errorCode?: string) => void;
  'expired-callback'?: () => void;
}

interface TurnstileApi {
  ready(callback: () => void): void;
  render(container: HTMLElement | string, options: TurnstileRenderOptions): string;
  reset(widgetId: string): void;
  remove(widgetId: string): void;
}

declare global {
  interface Window {
    turnstile?: TurnstileApi;
    __preskalTurnstileLoader?: Promise<TurnstileApi>;
  }
}

export interface TurnstileWidgetProps {
  siteKey: string;
  enabled: boolean;
  refreshSeed: number;
  onTokenChange: (token: string | null) => void;
}

const turnstileScriptUrl = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';

function loadTurnstileApi(): Promise<TurnstileApi> {
  if (typeof window === 'undefined' || typeof document === 'undefined') {
    return Promise.reject(new Error('Turnstile hanya bisa dijalankan di browser.'));
  }

  if (window.turnstile) {
    return Promise.resolve(window.turnstile);
  }

  if (window.__preskalTurnstileLoader) {
    return window.__preskalTurnstileLoader;
  }

  window.__preskalTurnstileLoader = new Promise<TurnstileApi>((resolve, reject) => {
    const existingScript = document.querySelector<HTMLScriptElement>('script[data-preskal-turnstile="true"]');

    const finalize = () => {
      if (window.turnstile) {
        resolve(window.turnstile);
        return;
      }

      reject(new Error('Turnstile API tidak tersedia setelah script dimuat.'));
    };

    if (existingScript) {
      existingScript.addEventListener('load', finalize, { once: true });
      existingScript.addEventListener('error', () => reject(new Error('Gagal memuat script Turnstile.')), {
        once: true,
      });
      return;
    }

    const script = document.createElement('script');
    script.src = turnstileScriptUrl;
    script.async = true;
    script.defer = true;
    script.dataset.preskalTurnstile = 'true';
    script.addEventListener('load', finalize, { once: true });
    script.addEventListener('error', () => reject(new Error('Gagal memuat script Turnstile.')), {
      once: true,
    });
    document.head.appendChild(script);
  });

  return window.__preskalTurnstileLoader;
}

export function TurnstileWidget({ siteKey, enabled, refreshSeed, onTokenChange }: TurnstileWidgetProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const widgetIdRef = useRef<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string>('Memuat verifikasi Turnstile…');

  useEffect(() => {
    onTokenChange(null);

    if (!enabled) {
      setStatusMessage('Verifikasi Turnstile akan muncul setelah ambang pengamanan tercapai.');
      return;
    }

    let isCancelled = false;

    const cleanupWidget = () => {
      if (window.turnstile && widgetIdRef.current) {
        window.turnstile.remove(widgetIdRef.current);
      }

      widgetIdRef.current = null;
      if (containerRef.current) {
        containerRef.current.innerHTML = '';
      }
    };

    cleanupWidget();
    setStatusMessage('Memuat verifikasi Turnstile…');

    loadTurnstileApi()
      .then((api) => {
        if (isCancelled || !containerRef.current) {
          return;
        }

        api.ready(() => {
          if (isCancelled || !containerRef.current) {
            return;
          }

          widgetIdRef.current = api.render(containerRef.current, {
            sitekey: siteKey,
            theme: 'light',
            size: 'flexible',
            appearance: 'interaction-only',
            callback: (token) => {
              setStatusMessage('Verifikasi keamanan siap dikirim.');
              onTokenChange(token);
            },
            'expired-callback': () => {
              setStatusMessage('Token Turnstile kedaluwarsa. Selesaikan verifikasi lagi.');
              onTokenChange(null);
              if (widgetIdRef.current) {
                api.reset(widgetIdRef.current);
              }
            },
            'error-callback': () => {
              setStatusMessage('Turnstile gagal dimuat. Muat ulang halaman atau hubungi operator.');
              onTokenChange(null);
            },
          });
        });
      })
      .catch(() => {
        if (isCancelled) {
          return;
        }

        setStatusMessage('Turnstile gagal dimuat. Muat ulang halaman atau hubungi operator.');
        onTokenChange(null);
      });

    return () => {
      isCancelled = true;
      onTokenChange(null);
      cleanupWidget();
    };
  }, [enabled, onTokenChange, refreshSeed, siteKey]);

  if (!enabled) {
    return null;
  }

  return (
    <div className="stack" aria-live="polite">
      <div ref={containerRef} />
      <p className="field-hint">{statusMessage}</p>
    </div>
  );
}
