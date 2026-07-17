import { useRouter } from "vue-router";

import { apiFetch, setToken } from "@/api/client";

export function useLogout() {
  const router = useRouter();
  async function logout() {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      /* сеть — всё равно сбрасываем токен локально */
    }
    setToken(null);
    await router.push({ name: "login" });
  }
  return { logout };
}
