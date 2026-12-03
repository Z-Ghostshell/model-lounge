/// <reference types="vite/client" />

interface Window {
  __CONFIG__: {
    API_BASE_URL: string;
    DATA_CONCIERGE_URL?: string;
    MIGRATION_ENABLED?: boolean;
  };
}
