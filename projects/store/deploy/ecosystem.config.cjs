module.exports = {
  apps: [
    {
      name: 'store-hanzserver',
      script: '/opt/store/store',
      cwd: '/opt/store',
      instances: 1,
      autorestart: true,
      watch: false,
      max_memory_restart: '200M',
      env: {
        APP_ENV: 'production',
        APP_NAME: 'store.adnanpay.com',
        HTTP_HOST: '127.0.0.1',
        HTTP_PORT: '7575',
        PUBLIC_URL: 'https://store.adnanpay.com',
        DB_PATH: '/opt/store/data/store.db',
        UPLOAD_DIR: '/opt/store/data/files',
        JWT_SECRET: 'adnanpay-super-secret-production-jwt-key-2026-secure',
        COOKIE_SECURE: 'true',
        GOPAY_MOCK: 'true'
      }
    }
  ]
};
