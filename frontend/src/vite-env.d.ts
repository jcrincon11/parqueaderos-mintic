/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** URL pública del backend (Render), p. ej. https://parqueaderos-api.onrender.com */
  readonly VITE_API_URL?: string
}
interface ImportMeta {
  readonly env: ImportMetaEnv
}
