/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Absolute URL of the API when it is not behind a same-origin /api rewrite. */
  readonly VITE_API_BASE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
