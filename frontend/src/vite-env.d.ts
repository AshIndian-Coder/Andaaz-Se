/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL of the real recipe API. When unset, the app runs on the typed mock API (demo mode). */
  readonly VITE_API_BASE?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}