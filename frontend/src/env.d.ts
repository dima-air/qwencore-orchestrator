/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Корень API при отдельном хосте/порте (без прокси /api), напр. http://127.0.0.1:8000 */
  readonly VITE_API_BASE_URL?: string;
}

declare const __SLMS_UI_VERSION__: string;

declare module "*.vue" {
  import type { DefineComponent } from "vue";
  const component: DefineComponent<object, object, unknown>;
  export default component;
}
